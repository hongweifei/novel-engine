"""市场评估：追读意愿与类型符合度。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from novel_engine.core.blackboard import Blackboard
from novel_engine.core.models import Chapter
from novel_engine.market.beats import BeatLedger
from novel_engine.market.contract import ChapterContract, ContractResult
from novel_engine.market.feedback import EmptyFeedbackSource, FeedbackSource
from novel_engine.market.growth import GrowthLedger, GrowthResult
from novel_engine.market.recipe import GenreRecipe
from novel_engine.tuning.schemas import TuningConfig

if TYPE_CHECKING:
    from novel_engine.config.repository import ConfigBundle

_DIALOGUE = re.compile("[“”]")


@dataclass
class MarketResult:
    scores: dict[str, dict[str, float]] = field(default_factory=dict)
    metrics: dict[str, float] = field(default_factory=dict)
    violations: list[str] = field(default_factory=list)
    growth: GrowthResult | None = None


class MarketEvaluator:
    def __init__(
        self,
        bundle: ConfigBundle,
        recipe: GenreRecipe,
        tuning: TuningConfig,
        blackboard: Blackboard,
        growth: GrowthLedger | None = None,
        feedback: FeedbackSource | None = None,
    ) -> None:
        self._bundle = bundle
        self._recipe = recipe
        self._tuning = tuning
        self._contract = ChapterContract(tuning.market, recipe)
        self._beats = BeatLedger(blackboard, recipe)
        self._growth = growth
        self._feedback = feedback or EmptyFeedbackSource()
        self._entities = self._known_entities()

    def _known_entities(self) -> tuple[str, ...]:
        names = {character.name for character in self._bundle.characters.values()}
        names.update(self._bundle.world.world_map.locations)
        for character in self._bundle.characters.values():
            names.update(str(item) for item in character.current.get("items", []) or [])
        return tuple(sorted(name for name in names if name))

    def evaluate(self, chapter: Chapter, protagonist: str = "") -> MarketResult:
        contract = self._contract.check(chapter)
        released = self._beats.released_in(chapter.number)
        growth = self._growth.settle(chapter.number, protagonist) if self._growth else None
        metrics = self._metrics(chapter, contract, released, growth)
        retention = self._retention(contract, metrics)
        market_fit = self._market_fit(metrics, released, growth)
        feedback = self._feedback.get(chapter.number)
        if feedback is not None:
            weight = self._tuning.market.feedback_weight
            retention = retention * (1 - weight) + feedback.retention * weight
            market_fit = market_fit * (1 - weight) + feedback.market_fit * weight
            metrics["feedback"] = 1.0
            metrics["feedback_retention"] = feedback.retention
            metrics["feedback_market_fit"] = feedback.market_fit
        violations = list(contract.violations)
        if growth:
            violations.extend(growth.violations)
        return MarketResult(
            scores={
                "retention": {"value": retention, "trend": "stable"},
                "market_fit": {"value": market_fit, "trend": "stable"},
            },
            metrics=metrics,
            violations=violations,
            growth=growth,
        )

    def _retention(self, contract: ContractResult, metrics: dict[str, float]) -> float:
        target_words = self._recipe.pace.words
        length_fit = max(0.0, 1.0 - abs(metrics["words"] - target_words) / target_words)
        info = min(1.0, metrics["known_entities"] / 12.0)
        return round(
            (25.0 if contract.opening else 0.0)
            + (30.0 if contract.closing else 0.0)
            + min(1.0, metrics["mid_beats"] / max(1, self._recipe.contract.mid_beats)) * 20.0
            + length_fit * 15.0
            + info * 10.0,
            2,
        )

    def _market_fit(self, metrics: dict[str, float], released: bool, growth: GrowthResult | None) -> float:
        scene_fit = min(1.0, metrics["scenes"] / max(1, self._recipe.pace.scenes))
        dialogue_fit = max(
            0.0, 1.0 - abs(metrics["dialogue_ratio"] - self._recipe.pace.dialogue_ratio) / 0.5
        )
        if self._recipe.market.growth and growth is not None:
            if growth.gained and growth.paid and abs(growth.level_gap) <= 1:
                growth_score = 10.0
            elif growth.gained:
                growth_score = 4.0
            else:
                growth_score = 0.0
        else:
            growth_score = 10.0
        flush = 10.0 if released and metrics["scenes"] >= 2 else 0.0
        return round(
            (40.0 if released else 0.0) + scene_fit * 25.0 + dialogue_fit * 15.0 + growth_score + flush,
            2,
        )

    def _metrics(
        self,
        chapter: Chapter,
        contract: ContractResult,
        released: bool,
        growth: GrowthResult | None,
    ) -> dict[str, float]:
        text = chapter.text
        paragraphs = [item for item in re.split(r"\n\s*\n", text) if item.strip()]
        dialogue_paragraphs = sum(1 for item in paragraphs if _DIALOGUE.search(item))
        compact = "".join(text.split())
        digits = len(re.findall(r"[0-9０-９]", compact))
        known = sum(1 for name in self._entities if name in text)
        scenes = len(
            {
                str((action.get("scene") or {}).get("scene_id", ""))
                for action in chapter.actions
                if (action.get("scene") or {}).get("scene_id")
            }
        )
        return {
            "words": float(chapter.word_count),
            "scenes": float(max(1, scenes)),
            "dialogue_ratio": round(dialogue_paragraphs / max(1, len(paragraphs)), 4),
            "info_per_100": round(digits / max(1, len(compact)) * 100, 3),
            "known_entities": float(known),
            "mid_beats": float(contract.mid_beats),
            "opening_hook": 1.0 if contract.opening else 0.0,
            "closing_hook": 1.0 if contract.closing else 0.0,
            "release": 1.0 if released else 0.0,
            "growth_gained": 1.0 if growth and growth.gained else 0.0,
            "growth_paid": 1.0 if growth and growth.paid else 0.0,
            "growth_gap": growth.level_gap if growth else 0.0,
        }
