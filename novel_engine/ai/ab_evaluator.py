"""模板渲染与大模型渲染的启发式对比。参数来自 tuning。"""

from __future__ import annotations

from typing import Any

from novel_engine.ai.evaluator import HeuristicEvaluator
from novel_engine.config.repository import ConfigBundle
from novel_engine.core.models import Chapter
from novel_engine.core.text import count_words
from novel_engine.tuning.schemas import TuningConfig


class ABEvaluator:
    def __init__(
        self,
        bundle: ConfigBundle,
        evaluator: HeuristicEvaluator | None = None,
        tuning: TuningConfig | None = None,
    ) -> None:
        self._bundle = bundle
        self._tuning = tuning or TuningConfig()
        self._evaluator = evaluator or HeuristicEvaluator(bundle, self._tuning)

    def compare(
        self,
        variants: dict[str, str],
        actions: list[dict[str, Any]],
        facts: dict[str, Any] | None = None,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        results: dict[str, Any] = {}
        scene_facts = facts or {}
        for name, text in variants.items():
            if not text:
                continue
            chapter = Chapter(
                number=1,
                title=name,
                text=text,
                word_count=count_words(text),
                phase="",
                arc="",
                intensity=float((context or {}).get("intensity", 0) or 0),
                actions=actions,
            )
            evaluation = self._evaluator.evaluate(chapter, context or {}).to_dict()
            evaluation["fact_coverage"] = _fact_coverage(text, scene_facts, actions)
            evaluation["paragraphs"] = len([item for item in text.split("\n\n") if item.strip()])
            evaluation["words"] = chapter.word_count
            results[name] = evaluation
        return {
            "method": "heuristic",
            "note": "基于启发式评分与场景事实覆盖的对比，不构成文学质量结论。",
            "variants": results,
            "winner": self._winner(results),
        }

    def _winner(self, results: dict[str, Any]) -> str | None:
        if "template" not in results or "llm" not in results:
            return None
        template_score = self._composite_score(results["template"])
        llm_score = self._composite_score(results["llm"])
        if llm_score > template_score:
            return "llm"
        return "template"

    def _composite_score(self, variant: dict[str, Any]) -> float:
        weights = self._tuning.objective
        scores = variant.get("scores", {})
        composite = (
            float(scores.get("tension", {}).get("value", 0) or 0) * weights.tension
            + float(scores.get("coherence", {}).get("value", 0) or 0) * weights.coherence
            + float(scores.get("variety", {}).get("value", 0) or 0) * weights.variety
            + float(scores.get("motivation", {}).get("value", 0) or 0) * weights.motivation
        )
        coverage = float(variant.get("fact_coverage", 0) or 0)
        return composite * (1 - weights.fact_weight) + coverage * weights.fact_weight


def _fact_coverage(text: str, facts: dict[str, Any], actions: list[dict[str, Any]]) -> int:
    required: list[str] = []
    location = str(facts.get("location", "") or "")
    if location:
        required.append(location)
    required.extend(str(item) for item in facts.get("participants", []) or [] if item)
    for action in actions:
        target = str((action.get("params", {}) or {}).get("target", "") or "")
        if target:
            required.append(target)
    unique = list(dict.fromkeys(required))
    if not unique:
        return 100
    hits = sum(1 for item in unique if item in text)
    return round(hits / len(unique) * 100)
