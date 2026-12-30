"""风格分析师：从范文提取可量化的风格参数。"""

from __future__ import annotations

import re
from typing import Any


class StyleAnalyzer:
    def analyze(self, sample_text: str) -> dict[str, Any]:
        sentences = [item for item in re.split(r"(?<=[。！？])", sample_text) if item.strip()]
        lengths = [len(item) for item in sentences]
        average = sum(lengths) / max(1, len(lengths))
        periods = sample_text.count("。")
        exclamations = sample_text.count("！")
        ellipses = sample_text.count("……")
        total = max(1, periods + exclamations + ellipses)
        dialogue_ratio = sample_text.count("“") / max(1, len(sentences))
        return {
            "description": "由范文自动分析得到",
            "sentence": {
                "max_length": max(8, min(60, round(average))),
                "prefer_period": periods >= exclamations,
                "prefer_exclamation": exclamations > periods,
            },
            "lexicon": {"descriptor_pool": "default", "verb_pool": "default", "replacements": {}},
            "imagery": {"domain": "default", "density": 0.3},
            "punctuation": {
                "period_ratio": round(periods / total, 2),
                "exclamation_ratio": round(exclamations / total, 2),
                "ellipsis_ratio": round(ellipses / total, 2),
            },
            "weaver": {"connector_style": "minimal", "connectors": {}},
            "dialogue_ratio": round(dialogue_ratio, 2),
        }
