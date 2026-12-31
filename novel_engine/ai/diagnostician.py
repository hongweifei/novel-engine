"""场景级诊断：规则信号与可选大模型复核，输出可执行建议。"""

from __future__ import annotations

import json
import re
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

import httpx

from novel_engine.config.schemas import LLMConfig
from novel_engine.core.models import ActionResult, Scene
from novel_engine.core.text import count_words, repetition_ratio
from novel_engine.expression.llm_renderer import request_text, require_structured
from novel_engine.tuning.schemas import TuningConfig

PROBLEM_TYPES = {
    "repetition",
    "dialogue_dominant",
    "action_repeat",
    "short_scene",
    "location_mixed",
    "prop_mismatch",
    "hook_weak",
    "pacing_slow",
}
SUGGESTIONS = {"rewrite_scene", "replace_action", "adjust_tuning", "next_chapter_guidance"}
REPAIR_SUGGESTION = "rewrite_scene"
_DIALOGUE = re.compile("[“”]")


@dataclass
class SceneProblem:
    type: str
    evidence: str
    severity: int
    suggestion: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "evidence": self.evidence,
            "severity": self.severity,
            "suggestion": self.suggestion,
        }


@dataclass
class SceneDiagnosis:
    scene_id: str
    chapter: int
    problems: list[SceneProblem] = field(default_factory=list)
    source: str = "rules"
    repaired: bool = False
    before: int = 0
    after: int = 0
    applied: str = ""

    @property
    def total_severity(self) -> int:
        return max((problem.severity for problem in self.problems), default=0)

    def should_repair(self, min_severity: int, budget: int) -> bool:
        if budget <= 0:
            return False
        return any(
            problem.severity >= min_severity and problem.suggestion == REPAIR_SUGGESTION for problem in self.problems
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "scene_id": self.scene_id,
            "chapter": self.chapter,
            "source": self.source,
            "problems": [problem.to_dict() for problem in self.problems],
            "repaired": self.repaired,
            "before": self.before,
            "after": self.after,
            "applied": self.applied,
        }


class RuleSceneDiagnostician:
    def __init__(self, tuning: TuningConfig) -> None:
        self._tuning = tuning

    def diagnose(
        self,
        scene: Scene,
        actions: list[ActionResult],
        text: str,
        close: list[str],
    ) -> list[SceneProblem]:
        problems: list[SceneProblem] = []
        ratio = repetition_ratio(text)
        threshold = self._tuning.evaluation.phrase_repetition_threshold
        if ratio > threshold:
            problems.append(
                SceneProblem(
                    type="repetition",
                    evidence=_first_repeat(text),
                    severity=min(90, int(ratio * 400)),
                    suggestion=REPAIR_SUGGESTION,
                )
            )
        paragraphs = [item for item in re.split(r"\n\s*\n", text) if item.strip()]
        dialogue = sum(1 for item in paragraphs if _DIALOGUE.search(item))
        dialogue_ratio = dialogue / max(1, len(paragraphs))
        if dialogue_ratio > self._tuning.evaluation.dialogue_slow_threshold:
            evidence = next((item for item in paragraphs if _DIALOGUE.search(item)), "")
            problems.append(
                SceneProblem(
                    type="dialogue_dominant",
                    evidence=evidence[:80],
                    severity=min(85, int(dialogue_ratio * 120)),
                    suggestion=REPAIR_SUGGESTION,
                )
            )
        counts = Counter(action.action_id for action in actions if action.action_id)
        if counts:
            action_id, count = counts.most_common(1)[0]
            if count >= 3 and count / max(1, len(actions)) > 0.4:
                problems.append(
                    SceneProblem(
                        type="action_repeat",
                        evidence=f"{action_id} 在本场出现 {count} 次",
                        severity=60,
                        suggestion=REPAIR_SUGGESTION,
                    )
                )
        if count_words(text) < 90:
            problems.append(
                SceneProblem(
                    type="short_scene",
                    evidence=text[:60],
                    severity=55,
                    suggestion=REPAIR_SUGGESTION,
                )
            )
        return problems


class LLMSceneDiagnostician:
    def __init__(
        self,
        config: LLMConfig,
        tuning: TuningConfig,
        client: httpx.Client | None = None,
        budget: Any = None,
    ) -> None:
        require_structured(config)
        self._model = config.get_model(tuning.diagnosis.model or None)
        self._tuning = tuning
        self._client = client or httpx.Client(timeout=tuning.editorial.timeout)
        self._calls: dict[int, int] = {}
        self._budget = budget

    def diagnose(
        self,
        scene: Scene,
        actions: list[ActionResult],
        text: str,
        close: list[str],
    ) -> list[SceneProblem]:
        budget = self._tuning.diagnosis.llm_budget
        calls = self._calls.get(scene.chapter, 0)
        if calls >= budget:
            return []
        self._calls[scene.chapter] = calls + 1
        prompt = self._prompt(scene, actions, text, close)
        if self._budget is not None:
            try:
                self._budget.reserve("diagnosis")
            except Exception:
                return []
        started = time.perf_counter()
        try:
            content = request_text(self._client, self._model, prompt)
        except Exception as exc:
            if self._budget is not None:
                self._budget.record(
                    "diagnosis",
                    model=self._model.model,
                    ok=False,
                    latency_ms=round((time.perf_counter() - started) * 1000),
                    error=str(exc),
                )
            return []
        if self._budget is not None:
            self._budget.record(
                "diagnosis",
                model=self._model.model,
                ok=True,
                latency_ms=round((time.perf_counter() - started) * 1000),
            )
        payload = _parse_json(content)
        if payload is None:
            return []
        problems: list[SceneProblem] = []
        for item in payload.get("problems", []) or []:
            if not isinstance(item, dict):
                continue
            problem_type = str(item.get("type", ""))
            if problem_type not in PROBLEM_TYPES:
                continue
            suggestion = str(item.get("suggestion", "") or REPAIR_SUGGESTION)
            if suggestion not in SUGGESTIONS:
                suggestion = REPAIR_SUGGESTION
            severity = max(0, min(100, int(item.get("severity", 0) or 0)))
            problems.append(
                SceneProblem(
                    type=problem_type,
                    evidence=str(item.get("evidence", ""))[: self._tuning.diagnosis.max_evidence],
                    severity=severity,
                    suggestion=suggestion,
                )
            )
        return problems

    def _prompt(
        self,
        scene: Scene,
        actions: list[ActionResult],
        text: str,
        close: list[str],
    ) -> str:
        action_lines = "\n".join(f"- {action.action_id}（{action.category}）" for action in actions)
        return (
            "你是小说编辑。只诊断，不改写。按场景找出具体问题，每条问题必须给出原文证据句。\n"
            "问题类型只能是：repetition、dialogue_dominant、action_repeat、short_scene、"
            "location_mixed、prop_mismatch、hook_weak、pacing_slow。\n"
            "建议只能是：rewrite_scene、replace_action、adjust_tuning、next_chapter_guidance。\n"
            f"地点：{scene.location}\n"
            f"场景目标：{scene.goal}\n"
            f"阻碍：{scene.obstacle}\n"
            f"在场人物：{'、'.join(scene.participants) or '无'}\n"
            f"动作：\n{action_lines}\n"
            f"收束：{'；'.join(close) or '无'}\n"
            f"正文：\n{text}\n\n"
            '只输出 JSON：{"problems":[{"type":"...","evidence":"原文句子","severity":0,"suggestion":"..."}]}\n'
        )


class SceneDiagnostician:
    def __init__(
        self,
        tuning: TuningConfig,
        llm: LLMSceneDiagnostician | None = None,
    ) -> None:
        self._rules = RuleSceneDiagnostician(tuning)
        self._llm = llm

    def diagnose(
        self,
        scene: Scene,
        actions: list[ActionResult],
        text: str,
        close: list[str],
    ) -> SceneDiagnosis:
        problems = self._rules.diagnose(scene, actions, text, close)
        source = "rules"
        if self._llm is not None:
            extra = self._llm.diagnose(scene, actions, text, close)
            if extra:
                problems = _merge(problems, extra)
                source = "rules+llm"
        return SceneDiagnosis(
            scene_id=scene.scene_id,
            chapter=scene.chapter,
            problems=problems,
            source=source,
            before=max((problem.severity for problem in problems), default=0),
        )


def _merge(first: list[SceneProblem], second: list[SceneProblem]) -> list[SceneProblem]:
    merged: dict[tuple[str, str], SceneProblem] = {}
    for problem in [*first, *second]:
        key = (problem.type, problem.evidence)
        current = merged.get(key)
        if current is None or problem.severity > current.severity:
            merged[key] = problem
    return list(merged.values())


def _first_repeat(text: str) -> str:
    compact = "".join(text.split())
    seen: set[str] = set()
    for index in range(max(0, len(compact) - 7)):
        shingle = compact[index : index + 8]
        if shingle in seen:
            start = max(0, index - 12)
            return compact[start : index + 20]
        seen.add(shingle)
    return text[:80]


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
