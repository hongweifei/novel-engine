"""反馈校准：用真实平台数据对照三个视角的分数，输出偏差。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from novel_engine.market.feedback import JsonlFeedbackSource


@dataclass
class CalibrationReport:
    samples: int = 0
    editorial_samples: int = 0
    reader_samples: int = 0
    market_bias: float = 0.0
    reader_bias: float = 0.0
    editorial_bias: float = 0.0
    perspective_gap: float = 0.0
    baseline: str = "none"
    suggestions: list[str] = field(default_factory=list)
    adjustments: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "samples": self.samples,
            "editorial_samples": self.editorial_samples,
            "reader_samples": self.reader_samples,
            "market_bias": round(self.market_bias, 2),
            "reader_bias": round(self.reader_bias, 2),
            "editorial_bias": round(self.editorial_bias, 2),
            "perspective_gap": round(self.perspective_gap, 2),
            "baseline": self.baseline,
            "suggestions": self.suggestions,
            "adjustments": self.adjustments,
        }


class FeedbackCalibrator:
    def __init__(self, path: Path) -> None:
        self._source = JsonlFeedbackSource(Path(path))

    def report(self, critiques: list[dict[str, Any]]) -> CalibrationReport:
        market_biases: list[float] = []
        reader_biases: list[float] = []
        editorial_biases: list[float] = []
        for record in critiques:
            chapter = int(record.get("chapter_number", 0) or 0)
            if chapter <= 0:
                continue
            feedback = self._source.get(chapter)
            if feedback is None:
                continue
            review = record.get("review") or {}
            perspectives = review.get("perspectives") or {}
            market = perspectives.get("market") or {}
            readers = perspectives.get("readers") or {}
            editorial = perspectives.get("editorial") or {}
            market_score = (market.get("metrics") or {}).get("retention")
            if isinstance(market_score, (int, float)):
                market_biases.append(feedback.retention - float(market_score))
            reader_rate = (readers.get("metrics") or {}).get("retention_rate")
            if feedback.reader_score is not None and isinstance(readers.get("score"), (int, float)):
                reader_biases.append(feedback.reader_score - float(readers["score"]))
            elif isinstance(reader_rate, (int, float)):
                reader_biases.append(feedback.retention - float(reader_rate) * 100)
            editorial_score = editorial.get("score")
            if feedback.editorial_score is not None and isinstance(editorial_score, (int, float)):
                editorial_biases.append(feedback.editorial_score - float(editorial_score))
            elif isinstance(editorial_score, (int, float)):
                editorial_biases.append(feedback.market_fit - float(editorial_score))
        perspective_gap = 0.0
        if not market_biases and critiques:
            perspectives = (critiques[-1].get("review") or {}).get("perspectives") or {}
            scores = [
                float((perspectives.get(key) or {}).get("score", 0) or 0)
                for key in ("market", "editorial", "readers")
                if key in perspectives
            ]
            if scores:
                perspective_gap = max(scores) - min(scores)
        market_bias = _mean(market_biases)
        reader_bias = _mean(reader_biases)
        editorial_bias = _mean(editorial_biases)
        suggestions: list[str] = []
        adjustments: list[dict[str, Any]] = []
        if market_bias > 8:
            suggestions.append("市场结构分低估真实追读：提高 objective.retention 或放宽钩子与释放阈值")
            adjustments.append(
                {"field": "objective.retention", "delta": 0.02, "compensate": "objective.variety"}
            )
        elif market_bias < -8:
            suggestions.append("市场结构分高估真实追读：降低 objective.retention 或收紧钩子与释放阈值")
            adjustments.append(
                {"field": "objective.retention", "delta": -0.02, "compensate": "objective.variety"}
            )
        if reader_bias > 8:
            suggestions.append("虚拟读者偏严：放宽读者画像的容忍度或调整评分标准")
            adjustments.append(
                {"field": "readers.calibration", "delta": min(5.0, round(reader_bias * 0.1, 2))}
            )
        elif reader_bias < -8:
            suggestions.append("虚拟读者偏宽：收紧读者画像的容忍度或调整评分标准")
            adjustments.append(
                {"field": "readers.calibration", "delta": max(-5.0, round(reader_bias * 0.1, 2))}
            )
        if not market_biases and perspective_gap > 30:
            suggestions.append(
                "三个视角分歧过大且没有真实反馈：优先检查市场指标是否过宽，或编辑 persona 与读者画像是否失衡"
            )
        if editorial_bias > 8:
            suggestions.append("编辑总分低于真实类型符合：提高 editorial.weight 或调整编辑人设")
            adjustments.append({"field": "editorial.weight", "delta": 0.05})
        elif editorial_bias < -8:
            suggestions.append("编辑总分高于真实类型符合：降低 editorial.weight 或调整编辑人设")
            adjustments.append({"field": "editorial.weight", "delta": -0.05})
        return CalibrationReport(
            samples=len(market_biases),
            editorial_samples=len(editorial_biases),
            reader_samples=len(reader_biases),
            market_bias=market_bias,
            reader_bias=reader_bias,
            editorial_bias=editorial_bias,
            perspective_gap=perspective_gap,
            baseline="feedback" if market_biases else "none",
            suggestions=suggestions,
            adjustments=adjustments,
        )


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def apply_adjustments(tuning: Any, adjustments: list[dict[str, Any]]) -> Any:
    for item in adjustments:
        field = str(item.get("field", ""))
        delta = float(item.get("delta", 0) or 0)
        if "." not in field or delta == 0:
            continue
        section, name = field.split(".", 1)
        target = getattr(tuning, section, None)
        if target is None or not hasattr(target, name):
            continue
        setattr(target, name, round(float(getattr(target, name)) + delta, 4))
        compensate = str(item.get("compensate", "") or "")
        if "." in compensate:
            comp_section, comp_name = compensate.split(".", 1)
            comp_target = getattr(tuning, comp_section, None)
            if comp_target is not None and hasattr(comp_target, comp_name):
                setattr(comp_target, comp_name, round(float(getattr(comp_target, comp_name)) - delta, 4))
    from novel_engine.tuning.schemas import TuningConfig

    return TuningConfig.model_validate(tuning.model_dump())
