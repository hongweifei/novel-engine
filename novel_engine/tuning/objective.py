"""质量目标：把信号、市场评估、编辑总分与重复惩罚合成一个标量。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from novel_engine.ai.evaluator import HeuristicEvaluator
from novel_engine.core.models import Chapter, EvaluationResult
from novel_engine.market.evaluator import MarketEvaluator
from novel_engine.review.models import ReviewReport
from novel_engine.tuning.schemas import TuningConfig


@dataclass
class ObjectiveResult:
    composite: float
    components: dict[str, float]
    evaluation: EvaluationResult
    editorial: dict[str, Any] | None = None
    metrics: dict[str, float] = field(default_factory=dict)


class QualityObjective:
    def __init__(
        self,
        tuning: TuningConfig,
        evaluator: HeuristicEvaluator,
        market: MarketEvaluator,
        editorial: Any = None,
    ) -> None:
        self._tuning = tuning
        self._evaluator = evaluator
        self._market = market
        self._editorial = editorial

    def evaluate(
        self,
        chapter: Chapter,
        context: dict[str, Any],
        review: ReviewReport | None = None,
    ) -> ObjectiveResult:
        evaluation = self._evaluator.evaluate(chapter, context)
        editorial_result: dict[str, Any] | None = None
        if review is not None:
            market = review.perspectives["market"].raw
            editorial_review = review.perspectives.get("editorial")
            editorial_result = editorial_review.raw if editorial_review is not None else None
        else:
            market = self._market.evaluate(chapter, str(context.get("protagonist", "")))
            if self._tuning.editorial.enabled and self._editorial is not None:
                editorial_result = self._editorial.review(chapter)
        for key, value in market.scores.items():
            evaluation.scores[key] = value
        evaluation.metrics.update(market.metrics)
        for violation in market.violations:
            evaluation.risk_signals.append({"signal": violation, "severity": 60})
        scores = {key: float(item.get("value", 0) or 0) for key, item in evaluation.scores.items()}
        weights = self._tuning.objective
        composite = (
            scores.get("tension", 0) * weights.tension
            + scores.get("coherence", 0) * weights.coherence
            + scores.get("variety", 0) * weights.variety
            + scores.get("motivation", 0) * weights.motivation
            + scores.get("retention", 0) * weights.retention
            + scores.get("market_fit", 0) * weights.market_fit
        )
        if editorial_result and editorial_result.get("ok"):
            editorial_score = editorial_result.get("score")
            if isinstance(editorial_score, (int, float)):
                weight = self._tuning.editorial.weight
                composite = composite * (1 - weight) + float(editorial_score) * weight
        metrics = dict(evaluation.metrics)
        composite -= weights.repetition_penalty * float(metrics.get("repeated_shingle_ratio", 0) or 0) * 100
        composite = max(0.0, min(100.0, composite))
        return ObjectiveResult(
            composite=round(composite, 2),
            components=scores,
            evaluation=evaluation,
            editorial=editorial_result,
            metrics=metrics,
        )
