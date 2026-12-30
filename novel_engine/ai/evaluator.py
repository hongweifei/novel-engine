"""质量评估器：参数来自 tuning，公式可配置，输出结构化指标。"""

from __future__ import annotations

import re
from collections import Counter
from itertools import pairwise
from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.models import Chapter, EvaluationResult
from novel_engine.tuning.schemas import TuningConfig


class EvaluationPolicy:
    def __init__(self, interval: int = 1) -> None:
        self.interval = interval

    def should_run(self, chapter: Chapter, history: list[dict[str, Any]]) -> bool:
        if chapter.number % self.interval == 0:
            return True
        if not history:
            return True
        recent = history[-3:]
        return not all(not item.get("risk_signals") for item in recent)


class HeuristicEvaluator:
    name = "本地规则评估器"

    def __init__(self, bundle: ConfigBundle, tuning: TuningConfig | None = None) -> None:
        self._bundle = bundle
        self._tuning = tuning or TuningConfig()

    def evaluate(self, chapter: Chapter, context: dict[str, Any]) -> EvaluationResult:
        tuning = self._tuning.evaluation
        text = chapter.text
        paragraphs = [item for item in re.split(r"\n\s*\n", text) if item.strip()]
        sentences = [item for item in re.split(r"(?<=[。！？])", text) if item.strip()]
        lengths = [len(item) for item in sentences]
        dialogue_ratio = sum(1 for item in paragraphs if "“" in item or "”" in item) / max(1, len(paragraphs))
        repeated_openings = 0
        for left, right in pairwise(paragraphs):
            if "".join(left.split())[:8] == "".join(right.split())[:8]:
                repeated_openings += 1

        action_ids = [str(action.get("action_id", "")) for action in chapter.actions]
        action_counts = Counter(item for item in action_ids if item)
        top_action, top_count = action_counts.most_common(1)[0] if action_counts else ("", 0)
        repeated_ratio = top_count / max(1, len(action_ids))
        unique_ratio = len(action_counts) / max(1, len(action_ids))
        categories = Counter(str(action.get("category", "")) for action in chapter.actions)
        top_category, top_category_count = categories.most_common(1)[0] if categories else ("", 0)
        category_ratio = top_category_count / max(1, len(chapter.actions))

        template_ids = [str((action.get("metadata") or {}).get("template_id", "")) for action in chapter.actions]
        used_templates = [item for item in template_ids if item]
        template_counts = Counter(used_templates)
        top_template, top_template_count = template_counts.most_common(1)[0] if template_counts else ("", 0)
        template_reuse = top_template_count / max(1, len(used_templates))

        compact = "".join(text.split())
        shingles = [compact[index : index + 8] for index in range(max(0, len(compact) - 7))]
        repeated_shingle_ratio = 1.0 - len(set(shingles)) / max(1, len(shingles))

        variance = _variance(lengths)
        cliffhanger = 1.0 if text.rstrip().endswith(("？", "?", "……")) else 0.0

        tension = _clamp(
            tuning.tension_base
            + float(chapter.intensity or 0) * tuning.tension_intensity
            + repeated_ratio * tuning.tension_action
            + dialogue_ratio * tuning.tension_dialogue
            + cliffhanger * tuning.tension_cliffhanger
        )
        coherence = _clamp(
            tuning.coherence_base
            - repeated_shingle_ratio * tuning.coherence_repetition
            - repeated_openings * tuning.coherence_opening
            - max(0.0, repeated_ratio - tuning.coherence_repeat_threshold) * tuning.coherence_repeat_ratio
        )
        variety = _clamp(
            tuning.variety_base
            + unique_ratio * tuning.variety_unique
            + len(categories) * tuning.variety_category
            + min(tuning.variety_variance, variance / tuning.variety_variance_divisor)
            - template_reuse * tuning.variety_template_reuse
        )
        motivation = _clamp(
            tuning.motivation_base
            + float(context.get("dominant_urgency", 50) or 50) / tuning.motivation_urgency_divisor
        )

        scores = {
            "tension": {"value": tension, "trend": "stable"},
            "coherence": {"value": coherence, "trend": "stable"},
            "variety": {"value": variety, "trend": "stable"},
            "motivation": {"value": motivation, "trend": "stable"},
        }
        metrics = {
            "unique_ratio": round(unique_ratio, 4),
            "template_reuse": round(template_reuse, 4),
            "repeated_shingle_ratio": round(repeated_shingle_ratio, 4),
            "action_ratio": round(repeated_ratio, 4),
            "category_ratio": round(category_ratio, 4),
            "dialogue_ratio": round(dialogue_ratio, 4),
            "variance": round(variance, 2),
        }

        risks: list[dict[str, Any]] = []
        if repeated_ratio > tuning.action_overused_threshold:
            risks.append(
                {
                    "signal": "action_overused",
                    "action_id": top_action,
                    "severity": min(90, int(repeated_ratio * 200)),
                }
            )
        if category_ratio > tuning.category_overused_threshold:
            risks.append(
                {
                    "signal": "category_overused",
                    "category": top_category,
                    "severity": min(90, int(category_ratio * 160)),
                }
            )
        if repeated_shingle_ratio > tuning.phrase_repetition_threshold:
            risks.append(
                {
                    "signal": "phrase_repetition",
                    "ratio": round(repeated_shingle_ratio, 2),
                    "severity": min(90, int(repeated_shingle_ratio * 400)),
                }
            )
        if template_reuse > tuning.template_reuse_threshold:
            risks.append(
                {
                    "signal": "template_reuse",
                    "template_id": top_template,
                    "severity": min(90, int(template_reuse * 250)),
                }
            )
        if motivation < 55:
            risks.append({"signal": "goal_drift", "goal_id": context.get("dominant_goal", ""), "severity": 60})

        adjustments: list[dict[str, Any]] = []
        if repeated_ratio > tuning.action_overused_threshold:
            adjustments.append({"match": f"action_id={top_action}", "multiply": tuning.action_adjust_factor})
        if category_ratio > tuning.category_overused_threshold:
            adjustments.append({"match": f"category={top_category}", "multiply": tuning.category_adjust_factor})
        if dialogue_ratio > tuning.dialogue_slow_threshold:
            adjustments.append({"match": "action_tag=dialogue", "multiply": tuning.dialogue_adjust_factor})

        guidance: list[dict[str, Any]] = []
        if (
            repeated_shingle_ratio > tuning.phrase_repetition_threshold
            or template_reuse > tuning.template_reuse_threshold
        ):
            guidance.append(
                {
                    "type": "reduce_repetition",
                    "recent_window": tuning.repetition_recent_window,
                    "reason": "近期短语或模板重复使用过多",
                }
            )
        if variety < 60:
            guidance.append(
                {
                    "type": "increase_description_density",
                    "multiplier": tuning.description_boost,
                    "reason": "动作与句式多样性不足",
                }
            )
        if dialogue_ratio > tuning.dialogue_slow_threshold:
            guidance.append(
                {
                    "type": "slow_down_dialogue",
                    "insert_narration_probability": 0.35,
                    "reason": "对话节奏过快",
                }
            )
        target = float(chapter.intensity or 0) / 100.0
        gap = tension / 100.0 - target
        if gap < -tuning.tension_gap:
            guidance.append(
                {
                    "type": "increase_description_density",
                    "multiplier": tuning.description_boost,
                    "reason": "张力低于目标曲线",
                }
            )
        elif gap > tuning.tension_gap:
            guidance.append(
                {
                    "type": "slow_down_dialogue",
                    "insert_narration_probability": 0.35,
                    "reason": "张力高于目标曲线",
                }
            )

        comment = (
            f"本章共 {len(paragraphs)} 段、{chapter.word_count} 字，动作 {len(chapter.actions)} 次，"
            f"唯一动作 {len(action_counts)} 个，模板重复使用 {template_reuse:.0%}，"
            f"重复八字串 {repeated_shingle_ratio:.0%}。"
            f"紧张感 {tension}，连贯性 {coherence}，多样性 {variety}，动机强度 {motivation}。"
        )
        if risks:
            comment += "风险信号：" + "、".join(str(item.get("signal")) for item in risks) + "。"
        else:
            comment += "各项指标处于健康区间。"
        return EvaluationResult(
            scores=scores,
            risk_signals=risks,
            weight_adjustments=adjustments,
            narrative_guidance=guidance,
            comment=comment,
            source="heuristic",
            model=self.name,
            metrics=metrics,
        )


def _clamp(value: float) -> int:
    return max(0, min(100, round(value)))


def _variance(values: list[int]) -> float:
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    return sum((item - mean) ** 2 for item in values) / len(values)
