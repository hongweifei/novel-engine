"""章节契约：开篇钩子、中段推进、章末钩子的结构检查。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from itertools import pairwise

from novel_engine.core.models import Chapter
from novel_engine.market.recipe import GenreRecipe
from novel_engine.tuning.schemas import MarketTuning


@dataclass
class ContractResult:
    opening: bool
    mid_beats: int
    closing: bool
    opening_excerpt: str
    closing_excerpt: str
    violations: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.violations

    def score(self, recipe: GenreRecipe) -> float:
        required = 1 if recipe.contract.opening_hook else 0
        required += 1 if recipe.contract.closing_hook else 0
        earned = int(self.opening) * (1 if recipe.contract.opening_hook else 0)
        earned += int(self.closing) * (1 if recipe.contract.closing_hook else 0)
        beat_ratio = min(1.0, self.mid_beats / max(1, recipe.contract.mid_beats))
        base = (earned / required * 70.0) if required else 40.0
        return round(base + beat_ratio * 30.0, 2)


class ChapterContract:
    def __init__(self, tuning: MarketTuning, recipe: GenreRecipe) -> None:
        self._tuning = tuning
        self._recipe = recipe
        self._marks = tuple(tuning.hook_marks)
        self._turns = tuple(tuning.turn_words)
        self._info = re.compile(tuning.info_pattern)

    def check(self, chapter: Chapter) -> ContractResult:
        text = chapter.text
        actions = chapter.actions
        opening_text = text[: self._tuning.opening_words]
        closing_text = text[-self._tuning.closing_words :]
        opening = self._has_hook(opening_text) or bool(chapter.market.get("opening_hook"))
        closing = self._has_hook(closing_text) or bool(chapter.market.get("closing_hook"))
        mid_beats = self._beats(actions)
        scenes = len(
            {
                str((action.get("scene") or {}).get("scene_id", ""))
                for action in actions
                if (action.get("scene") or {}).get("scene_id")
            }
        )
        violations: list[str] = []
        if self._recipe.contract.opening_hook and not opening:
            violations.append("opening_hook_missing")
        if self._recipe.contract.closing_hook and not closing:
            violations.append("closing_hook_missing")
        if mid_beats < self._recipe.contract.mid_beats:
            violations.append("mid_beats_insufficient")
        if chapter.word_count < self._recipe.pace.words * self._recipe.pace.min_words_ratio:
            violations.append("chapter_too_short")
        if 0 < scenes < self._recipe.contract.min_scenes:
            violations.append("scenes_too_few")
        return ContractResult(
            opening=opening,
            mid_beats=mid_beats,
            closing=closing,
            opening_excerpt=opening_text[-80:],
            closing_excerpt=closing_text,
            violations=violations,
        )

    def _has_hook(self, text: str) -> bool:
        if any(mark in text for mark in self._marks):
            return True
        if any(word in text for word in self._turns):
            return True
        return bool(self._info.search(text))

    @staticmethod
    def _beats(actions: list[dict]) -> int:
        categories = [str(action.get("category", "")) for action in actions if action.get("category")]
        return sum(1 for left, right in pairwise(categories) if left != right)
