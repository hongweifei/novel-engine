"""章节报告：把场景来源、动作、道具、时间、评审与修复汇总成一份可定位的文件。"""

from __future__ import annotations

from collections import Counter
from typing import Any


def action_counts(actions: list[dict[str, Any]]) -> dict[str, int]:
    return dict(Counter(str(item.get("action_id", "")) for item in actions))


def build_chapter_report(
    chapter: Any,
    scenes: list[dict[str, Any]],
    actions: list[dict[str, Any]],
    props: list[dict[str, Any]],
    outline: dict[str, Any] | None,
) -> dict[str, Any]:
    return {
        "chapter": int(getattr(chapter, "number", 0) or 0),
        "words": int(getattr(chapter, "word_count", 0) or 0),
        "outline": outline,
        "scenes": scenes,
        "actions": action_counts(actions),
        "props": props,
    }


def enrich_report(
    report: dict[str, Any],
    review: Any,
    repairs: list[dict[str, Any]],
    failures: list[dict[str, Any]],
    budget: dict[str, Any],
    render_stats: dict[str, Any],
) -> dict[str, Any]:
    report["review"] = review.to_dict() if review is not None else {}
    report["repairs"] = repairs
    report["repair_failures"] = failures
    report["budget"] = budget
    report["dialogue_budget"] = (budget.get("usage") or {}).get("dialogue")
    report["render"] = render_stats
    report["ship_ready"] = bool(getattr(review, "ship_ready", False))
    report["meets_floor"] = dict(getattr(review, "meets_floor", {}) or {})
    return report
