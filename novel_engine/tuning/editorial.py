"""编辑视角：按编辑人设评审章节，输出总分、结论、问题与建议。"""

from __future__ import annotations

import json
from typing import Any

import httpx

from novel_engine.config.schemas import LLMConfig
from novel_engine.core.models import Chapter
from novel_engine.expression.llm_renderer import request_text, require_structured
from novel_engine.tuning.schemas import EditorialTuning

VERDICTS = {"continue", "revise", "drop"}


class EditorialReviewer:
    def __init__(
        self,
        config: LLMConfig,
        tuning: EditorialTuning,
        client: httpx.Client | None = None,
    ) -> None:
        require_structured(config)
        self._model = config.get_model(tuning.model or None)
        self._tuning = tuning
        self._client = client or httpx.Client(timeout=tuning.timeout)

    @property
    def model_name(self) -> str:
        return self._model.model

    def review(self, chapter: Chapter) -> dict[str, Any]:
        prompt = (
            f"你的身份：{self._tuning.persona}\n\n"
            f"{self._tuning.rubric}\n\n"
            f"章节字数：{chapter.word_count}\n"
            f"章节正文：\n{chapter.text}\n"
        )
        try:
            text = request_text(
                self._client,
                self._model,
                prompt,
                max_tokens=self._tuning.max_tokens,
                temperature=self._tuning.temperature,
                thinking=self._tuning.thinking,
            )
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        payload = _parse_json(text)
        if payload is None:
            return {"ok": False, "error": "评审响应不是合法 JSON"}
        score = payload.get("score")
        if not isinstance(score, (int, float)):
            return {"ok": False, "error": "评审响应缺少总分"}
        verdict = str(payload.get("verdict", "") or "")
        if verdict not in VERDICTS:
            verdict = "revise"
        return {
            "ok": True,
            "score": max(0.0, min(100.0, float(score))),
            "verdict": verdict,
            "issues": _issues(payload.get("issues")),
            "suggestions": _strings(payload.get("suggestions")),
            "comment": str(payload.get("comment", "")),
        }


def _strings(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()][:8]


def _issues(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    result: list[dict[str, Any]] = []
    for item in value[:8]:
        if isinstance(item, dict):
            text = str(item.get("text", "")).strip()
            scene_id = str(item.get("scene_id", "")).strip()
            quote = str(item.get("quote", "")).strip()
            issue_type = str(item.get("issue_type", "")).strip()
            repair_action = str(item.get("repair_action", "")).strip()
            try:
                confidence = float(item.get("confidence", 0) or 0)
            except (TypeError, ValueError):
                confidence = 0.0
        else:
            text = str(item).strip()
            scene_id = ""
            quote = ""
            issue_type = ""
            repair_action = ""
            confidence = 0.0
        if text:
            result.append(
                {
                    "scene_id": scene_id,
                    "text": text,
                    "quote": quote,
                    "issue_type": issue_type,
                    "repair_action": repair_action,
                    "confidence": confidence,
                }
            )
    return result


def _scene_sections(chapter: Chapter) -> str:
    if not chapter.scenes:
        return chapter.text
    return "\n\n".join(f"[{item.get('scene_id', '')}] {item.get('text', '')}" for item in chapter.scenes)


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
