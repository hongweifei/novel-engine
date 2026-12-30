"""风格过滤器：句长、选词、修辞与标点。"""

from __future__ import annotations

import re
from dataclasses import dataclass

from novel_engine.config.schemas import StyleProfile
from novel_engine.core.rng import Rng
from novel_engine.errors import ConfigError
from novel_engine.expression.lexicon import LexiconRegistry


@dataclass
class StyleContext:
    location: str = ""
    tension: float = 0.5
    emotion_modifier: float = 1.0


class StyleFilter:
    def __init__(self, lexicon: LexiconRegistry, rng: Rng | None = None) -> None:
        self._lexicon = lexicon
        self._rng = rng or Rng()
        self._recent_metaphors: list[str] = []
        self._density_factor = 1.0

    def set_density_factor(self, factor: float) -> None:
        self._density_factor = max(0.0, min(3.0, float(factor)))

    def apply(self, text: str, style: StyleProfile, context: StyleContext | None = None) -> str:
        context = context or StyleContext()
        text = self._apply_replacements(text, style)
        text = self._split_long_sentences(text, style, context)
        text = self._apply_imagery(text, style, context)
        text = self._apply_punctuation(text, style)
        return text.strip()

    def _apply_replacements(self, text: str, style: StyleProfile) -> str:
        for source in sorted(style.lexicon.replacements, key=len, reverse=True):
            text = text.replace(source, style.lexicon.replacements[source])
        return text

    def _split_long_sentences(self, text: str, style: StyleProfile, context: StyleContext) -> str:
        limit = max(6, int(style.sentence.max_length * context.emotion_modifier))
        result: list[str] = []
        buffer: list[str] = []
        sentence_length = 0
        quote_depth = 0
        for index, char in enumerate(text):
            if char in "“「":
                quote_depth += 1
            elif char in "”」":
                quote_depth = max(0, quote_depth - 1)
            if char in "。！？":
                result.extend(buffer)
                result.append(char)
                buffer = []
                sentence_length = 0
                continue
            if char in "，；" and quote_depth == 0 and sentence_length >= limit:
                following = text[index + 1 : index + 2]
                if following in {
                    "像",
                    "在",
                    "把",
                    "被",
                    "却",
                    "又",
                    "而",
                    "并",
                    "且",
                    "地",
                    "得",
                    "着",
                    "了",
                    "过",
                    "的",
                }:
                    buffer.append(char)
                    sentence_length += 1
                    continue
                result.extend(buffer)
                result.append("。")
                buffer = []
                sentence_length = 0
                continue
            buffer.append(char)
            sentence_length += 1
        result.extend(buffer)
        return "".join(result)

    def _apply_imagery(self, text: str, style: StyleProfile, context: StyleContext) -> str:
        density = max(0.0, min(1.0, style.imagery.density * context.emotion_modifier * self._density_factor))
        if not self._rng.chance(density):
            return text
        try:
            metaphor = self._lexicon.get(f"metaphors.{style.imagery.domain}")
        except ConfigError:
            return text
        if metaphor in text or "像" in text or metaphor in self._recent_metaphors[-4:]:
            return text
        self._recent_metaphors.append(metaphor)
        if metaphor.endswith(("。", "！", "？", "…")):
            return f"{text}{metaphor}"
        return f"{text}{metaphor}。"

    def _apply_punctuation(self, text: str, style: StyleProfile) -> str:
        if style.sentence.prefer_exclamation and self._rng.chance(style.punctuation.exclamation_ratio):
            text = re.sub(r"([^。！？])。", r"\1！", text, count=1)
        if self._rng.chance(style.punctuation.ellipsis_ratio):
            text = re.sub(r"([^。！？])。", r"\1……", text, count=1)
        return text
