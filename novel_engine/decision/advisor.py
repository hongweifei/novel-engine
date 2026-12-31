"""决策顾问：大模型与 System One 决策模型双后端，shadow 与 cascade 两种模式。"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from novel_engine.config.env import read_key
from novel_engine.config.schemas import LLMConfig
from novel_engine.expression.llm_renderer import request_text, require_structured
from novel_engine.tuning.log import TuningLogger
from novel_engine.tuning.schemas import DecisionTuning


@dataclass
class Decision:
    choice: str = ""
    probability: float = 0.0
    confidence: float = 0.0
    probabilities: dict[str, float] = field(default_factory=dict)
    latency_ms: int = 0
    source: str = ""
    error: str | None = None


@dataclass
class DecisionEvaluation:
    decision: Decision | None
    use: bool
    primary: Decision | None = None
    secondary: Decision | None = None
    agreement: bool | None = None


class DecisionCache:
    def __init__(self, directory: str) -> None:
        self._directory = Path(directory)

    def get(self, key: str) -> dict[str, Any] | None:
        path = self._directory / f"{key}.json"
        if not path.exists():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None

    def set(self, key: str, payload: dict[str, Any]) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        (self._directory / f"{key}.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


class JevDecisionModel:
    source = "jev"

    def __init__(self, tuning: DecisionTuning, client: httpx.Client | None = None) -> None:
        self._tuning = tuning
        self._client = client or httpx.Client(timeout=tuning.timeout)
        self._cache = DecisionCache(tuning.cache_dir) if tuning.cache else None

    @property
    def model_name(self) -> str:
        return self._tuning.model

    def choose(self, state: Any, options: dict[str, str], instructions: str) -> Decision:
        key = self._cache_key(state, options, instructions)
        if self._cache:
            cached = self._cache.get(key)
            if cached:
                return Decision(
                    choice=str(cached.get("choice", "")),
                    probability=float(cached.get("probability", 0) or 0),
                    confidence=float(cached.get("confidence", 0) or 0),
                    probabilities=cached.get("probabilities", {}),
                    source=self.source,
                )
        started = time.perf_counter()
        api_key = read_key(self._tuning.api_key_env)
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        response = self._client.post(
            _systemone_url(self._tuning.endpoint),
            headers=headers,
            json={
                "model": self._tuning.model,
                "state": state,
                "questions": {
                    "action": {
                        "type": "choice",
                        "instructions": instructions,
                        "criteria": options,
                    }
                },
            },
        )
        response.raise_for_status()
        latency_ms = round((time.perf_counter() - started) * 1000)
        payload = response.json()
        answer = payload["answers"]["action"]
        choice = str(answer.get("choice", ""))
        probabilities = {str(key): float(value) for key, value in (answer.get("probabilities") or {}).items()}
        decision = Decision(
            choice=choice,
            probability=float(probabilities.get(choice, 0) or 0),
            confidence=float(answer.get("confidence", 0) or 0),
            probabilities=probabilities,
            latency_ms=latency_ms,
            source=self.source,
        )
        if self._cache:
            self._cache.set(
                key,
                {
                    "choice": decision.choice,
                    "probability": decision.probability,
                    "confidence": decision.confidence,
                    "probabilities": decision.probabilities,
                },
            )
        return decision

    def _cache_key(self, state: Any, options: dict[str, str], instructions: str) -> str:
        raw = json.dumps(
            {
                "endpoint": self._tuning.endpoint,
                "model": self._tuning.model,
                "state": state,
                "options": options,
                "instructions": instructions,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        return hashlib.sha1(raw.encode("utf-8")).hexdigest()


class LLMDecisionModel:
    source = "llm"

    def __init__(
        self,
        tuning: DecisionTuning,
        llm_config: LLMConfig,
        client: httpx.Client | None = None,
    ) -> None:
        self._tuning = tuning
        self._model = llm_config.get_model()
        self._client = client or httpx.Client(timeout=tuning.timeout)

    @property
    def model_name(self) -> str:
        return self._model.model

    def choose(self, state: Any, options: dict[str, str], instructions: str) -> Decision:
        prompt = (
            "你是小说的动作决策器。根据状态从候选动作中选一个。\n"
            f"状态：{json.dumps(state, ensure_ascii=False)}\n"
            f"候选：{json.dumps(options, ensure_ascii=False)}\n"
            f"决策要求：{instructions}\n"
            '只输出 JSON：{"choice":"<候选 id>","confidence":0.0}\n'
        )
        started = time.perf_counter()
        try:
            content = request_text(
                self._client,
                self._model,
                prompt,
                thinking=self._tuning.thinking,
            )
        except Exception as exc:
            return Decision(error=str(exc), source=self.source)
        latency_ms = round((time.perf_counter() - started) * 1000)
        payload = _parse_json(content)
        if payload is None:
            return Decision(error="决策模型返回不是 JSON", source=self.source, latency_ms=latency_ms)
        choice = str(payload.get("choice", ""))
        if choice not in options:
            return Decision(
                error=f"决策模型返回了候选之外的选项：{choice}",
                source=self.source,
                latency_ms=latency_ms,
            )
        confidence = max(0.0, min(1.0, float(payload.get("confidence", 0.5) or 0)))
        return Decision(
            choice=choice,
            probability=confidence,
            confidence=confidence,
            probabilities={choice: confidence},
            latency_ms=latency_ms,
            source=self.source,
        )


class DecisionAdvisor:
    def __init__(
        self,
        tuning: DecisionTuning,
        logger: TuningLogger,
        jev_model: JevDecisionModel | None = None,
        llm_model: LLMDecisionModel | None = None,
        llm_config: LLMConfig | None = None,
        budget: Any = None,
        client_factory: Any = None,
    ) -> None:
        self._tuning = tuning
        self._logger = logger
        self._budget = budget
        self._client_factory = client_factory
        if llm_config is not None:
            require_structured(llm_config)
        self._jev = jev_model
        self._llm = llm_model
        self._calls: dict[int, int] = {}
        if tuning.mode == "off":
            return
        sources = self._sources()
        if "jev" in sources and self._jev is None:
            client = (
                self._client_factory.get(self._tuning.endpoint, self._tuning.timeout)
                if self._client_factory is not None
                else None
            )
            self._jev = JevDecisionModel(tuning, client=client)
        if "llm" in sources and self._llm is None:
            if llm_config is None:
                raise ValueError("大模型决策需要大模型配置")
            model = llm_config.get_model()
            client = (
                self._client_factory.get(model.base_url, model.timeout) if self._client_factory is not None else None
            )
            self._llm = LLMDecisionModel(tuning, llm_config, client=client)

    def _sources(self) -> set[str]:
        if self._tuning.mode == "shadow":
            return {"llm", "jev"}
        sources = {self._tuning.primary}
        if self._tuning.fallback != "bandit":
            sources.add(self._tuning.fallback)
        return sources

    @property
    def enabled(self) -> bool:
        return self._tuning.mode != "off"

    def evaluate(
        self,
        state: Any,
        options: dict[str, str],
        instructions: str,
        context: dict[str, Any] | None = None,
    ) -> DecisionEvaluation:
        if not self.enabled or not options:
            return DecisionEvaluation(None, False)
        chapter = int((context or {}).get("chapter", 0) or 0)
        if self._tuning.mode == "shadow":
            first = self._call("llm", state, options, instructions, chapter)
            second = self._call("jev", state, options, instructions, chapter)
            agreement = _agree(first, second)
            self._log(context, options, first, second, None, False, agreement)
            return DecisionEvaluation(None, False, first, second, agreement)
        primary = self._call(self._tuning.primary, state, options, instructions, chapter)
        if _accept(primary, self._tuning.threshold):
            decision = primary
            secondary = None
        elif self._tuning.fallback == "bandit":
            decision = None
            secondary = None
        else:
            secondary = self._call(self._tuning.fallback, state, options, instructions, chapter)
            decision = secondary if _accept(secondary, self._tuning.threshold) else None
        use = decision is not None
        agreement = _agree(primary, secondary)
        self._log(context, options, primary, secondary, decision, use, agreement)
        return DecisionEvaluation(decision, use, primary, secondary, agreement)

    def _call(
        self,
        source: str,
        state: Any,
        options: dict[str, str],
        instructions: str,
        chapter: int,
    ) -> Decision | None:
        if source == "llm":
            if self._llm is None:
                return None
            calls = self._calls.get(chapter, 0)
            if calls >= self._tuning.llm_budget:
                return None
            self._calls[chapter] = calls + 1
            if self._budget is not None:
                try:
                    self._budget.reserve("decision")
                except Exception:
                    return None
            try:
                decision = self._llm.choose(state, options, instructions)
            except Exception as exc:
                decision = Decision(error=str(exc), source="llm")
            if self._budget is not None:
                self._budget.record(
                    "decision",
                    model=self._llm.model_name,
                    ok=decision.error is None,
                    latency_ms=decision.latency_ms,
                    error=decision.error or "",
                )
            return decision
        if source == "jev":
            if self._jev is None:
                return None
            if self._budget is not None:
                try:
                    self._budget.reserve("decision")
                except Exception:
                    return None
            try:
                decision = self._jev.choose(state, options, instructions)
            except Exception as exc:
                decision = Decision(error=str(exc), source="jev")
            if self._budget is not None:
                self._budget.record(
                    "decision",
                    model=self._jev.model_name,
                    ok=decision.error is None,
                    latency_ms=decision.latency_ms,
                    error=decision.error or "",
                )
            return decision
        return None

    def _log(
        self,
        context: dict[str, Any] | None,
        options: dict[str, str],
        primary: Decision | None,
        secondary: Decision | None,
        decision: Decision | None,
        use: bool,
        agreement: bool | None,
    ) -> None:
        if self._tuning.mode == "shadow" and not self._tuning.log_shadow:
            return
        self._logger.record(
            {
                "type": "decision",
                **(context or {}),
                "options": list(options),
                "primary": _decision_dict(primary),
                "secondary": _decision_dict(secondary),
                "choice": decision.choice if decision else "",
                "probability": decision.probability if decision else 0.0,
                "confidence": decision.confidence if decision else 0.0,
                "used": use,
                "agreement": agreement,
            }
        )


def _accept(decision: Decision | None, threshold: float) -> bool:
    if decision is None or decision.error:
        return False
    if decision.source == "llm":
        return True
    return decision.probability >= threshold


def _agree(first: Decision | None, second: Decision | None) -> bool | None:
    if first is None or second is None or first.error or second.error:
        return None
    return first.choice == second.choice


def _decision_dict(decision: Decision | None) -> dict[str, Any] | None:
    if decision is None:
        return None
    return {
        "source": decision.source,
        "choice": decision.choice,
        "probability": decision.probability,
        "confidence": decision.confidence,
        "latency_ms": decision.latency_ms,
        "error": decision.error,
    }


def _parse_json(text: str) -> dict[str, Any] | None:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.strip("`")
        if stripped.startswith("json"):
            stripped = stripped[4:]
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(stripped[start : end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _systemone_url(endpoint: str) -> str:
    endpoint = endpoint.rstrip("/")
    if endpoint.endswith("/systemone"):
        return endpoint
    if endpoint.endswith("/v1"):
        return f"{endpoint}/systemone"
    return f"{endpoint}/v1/systemone"
