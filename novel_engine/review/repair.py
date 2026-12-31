"""修复规划：把评审问题映射到可执行动作，并生成下一章反馈。"""

from __future__ import annotations

import difflib
import time
from dataclasses import dataclass
from typing import Any

from novel_engine.core.text import count_words
from novel_engine.expression.llm_renderer import request_text, require_structured
from novel_engine.review.models import ReviewReport
from novel_engine.tuning.schemas import TuningConfig

NOTE_TYPES = {
    "editorial": "editorial_note",
    "readers": "reader_note",
}


@dataclass
class RepairAction:
    kind: str
    scene_id: str = ""
    evidence: str = ""
    severity: int = 0
    quote: str = ""
    issue_type: str = ""


class RepairPlanner:
    def __init__(self, tuning: TuningConfig) -> None:
        self._tuning = tuning

    def plan(self, report: ReviewReport) -> list[RepairAction]:
        actions: list[RepairAction] = []
        seen: set[tuple[str, str]] = set()
        for issue in report.issues:
            suggestion = issue.repair_action or issue.suggestion
            if suggestion == "rewrite_scene" and issue.scene_id:
                key = ("rewrite_scene", issue.scene_id)
            elif suggestion == "rewrite_chapter" and self._tuning.review.chapter_repair:
                key = ("rewrite_chapter", issue.scene_id or issue.type)
            else:
                continue
            if key in seen:
                continue
            seen.add(key)
            actions.append(
                RepairAction(
                    kind=key[0],
                    scene_id=issue.scene_id,
                    evidence=issue.evidence,
                    severity=issue.severity,
                    quote=issue.quote,
                    issue_type=issue.issue_type,
                )
            )
        return actions[: self._tuning.review.max_guidance]


def review_guidance(report: ReviewReport, tuning: TuningConfig, include_readers: bool = False) -> list[dict]:
    notes: list[dict] = []
    seen: set[str] = set()
    for perspective in ("editorial", "readers"):
        review = report.perspectives.get(perspective)
        if review is None:
            continue
        if perspective == "readers" and not include_readers:
            continue
        text = review.comment.strip()
        if not text or text in seen:
            continue
        seen.add(text)
        notes.append({"type": NOTE_TYPES[perspective], "text": text[:240]})
    return notes[: tuning.review.max_guidance]


class ChapterRepairer:
    def __init__(
        self,
        config: Any,
        tuning: TuningConfig,
        budget: Any,
        client: Any,
    ) -> None:
        require_structured(config)
        self._model = config.get_model(tuning.editorial.model or None)
        self._tuning = tuning
        self._budget = budget
        self._client = client

    def execute(self, chapter: Any, actions: list[RepairAction]) -> tuple[list[dict], list[dict]]:
        applied: list[dict] = []
        failed: list[dict] = []
        for action in actions:
            method = ""
            if action.kind == "rewrite_scene" and action.scene_id:
                ok, method = self._rewrite_scene(chapter, action)
            elif action.kind == "rewrite_chapter":
                ok, method = self._rewrite_chapter(chapter, action)
            else:
                continue
            record = {
                "kind": action.kind,
                "scene_id": action.scene_id,
                "evidence": action.evidence,
                "severity": action.severity,
                "method": method,
            }
            if ok:
                applied.append(record)
            else:
                failed.append({**record, "error": "场景文本未匹配或模型返回空"})
        return applied, failed

    def _rewrite_scene(self, chapter: Any, action: RepairAction) -> tuple[bool, str]:
        scene = next(
            (item for item in chapter.scenes if item.get("scene_id") == action.scene_id),
            None,
        )
        if not isinstance(scene, dict):
            return False, ""
        old = str(scene.get("text", ""))
        if not old:
            return False, ""
        prompt = (
            "你是小说编辑。只重写这一个场景，保留事实、人物、地点与结果，修复评审问题。\n"
            f"地点：{scene.get('location', '')}\n"
            f"问题：{action.evidence}\n"
            f"场景正文：\n{old}\n\n"
            "输出完整场景正文，不要解释、不要标题。"
        )
        text = self._request_text(prompt)
        if not text:
            text = self._request_text(prompt)
        if not text:
            return False, ""
        scene["text"] = text
        method = self._replace_scene(chapter, scene, old, text)
        if method is None:
            if self._tuning.review.chapter_repair:
                ok, _ = self._rewrite_chapter(chapter, action)
                if ok:
                    return True, "chapter_fallback"
            return False, ""
        chapter.word_count = count_words(chapter.text)
        return True, method

    def _replace_scene(self, chapter: Any, scene: dict, old: str, text: str) -> str | None:
        start = scene.get("start")
        end = scene.get("end")
        if (
            isinstance(start, int)
            and isinstance(end, int)
            and 0 <= start < end <= len(chapter.text)
            and chapter.text[start:end] == old
        ):
            chapter.text = chapter.text[:start] + text + chapter.text[end:]
            return "span"
        if old in chapter.text:
            chapter.text = chapter.text.replace(old, text, 1)
            return "exact"
        if not old:
            return None
        matcher = difflib.SequenceMatcher(None, chapter.text, old)
        blocks = matcher.get_matching_blocks()
        if len(blocks) >= 2:
            start = blocks[0].a
            last = blocks[-2]
            end = last.a + last.size
            if end - start >= min(16, len(old)):
                chapter.text = chapter.text[:start] + text + chapter.text[end:]
                return "fuzzy"
        return None

    def _rewrite_chapter(self, chapter: Any, action: RepairAction) -> tuple[bool, str]:
        prompt = (
            "你是小说编辑。按评审意见重写这一章，保留事实、人物、地点与结果，只改结构与表达。\n"
            f"评审问题：{action.evidence}\n"
            f"正文：\n{chapter.text}\n\n"
            "输出完整正文，不要解释、不要标题。"
        )
        text = self._request_text(prompt)
        if not text:
            return False, ""
        chapter.text = text
        chapter.word_count = count_words(chapter.text)
        chapter.scenes = []
        return True, "chapter"

    def _request_text(self, prompt: str) -> str | None:
        if self._budget is not None:
            try:
                self._budget.reserve("render")
            except Exception:
                return None
        started = time.perf_counter()
        try:
            text = request_text(self._client, self._model, prompt)
        except Exception as exc:
            if self._budget is not None:
                self._budget.record(
                    "render",
                    model=self._model.model,
                    ok=False,
                    latency_ms=round((time.perf_counter() - started) * 1000),
                    error=str(exc),
                )
            return None
        if self._budget is not None:
            self._budget.record(
                "render",
                model=self._model.model,
                ok=True,
                latency_ms=round((time.perf_counter() - started) * 1000),
            )
        return text or None
