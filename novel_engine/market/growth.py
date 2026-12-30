"""成长账本：等级、资源、地位与关系的变化，以及变化的代价。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from novel_engine.core.blackboard import Blackboard
from novel_engine.market.recipe import GenreRecipe
from novel_engine.tuning.schemas import MarketTuning

SNAPSHOT_KEY = "growth.snapshot"
HISTORY_KEY = "growth.history"


@dataclass
class GrowthResult:
    gained: bool
    paid: bool
    level_jump: int
    resources_delta: int
    relations_delta: int
    status_delta: int
    expected_level: float = 0.0
    level_gap: float = 0.0
    violations: list[str] = field(default_factory=list)


class GrowthLedger:
    def __init__(
        self,
        blackboard: Blackboard,
        recipe: GenreRecipe,
        tuning: MarketTuning,
        power: Any = None,
    ) -> None:
        self._blackboard = blackboard
        self._recipe = recipe
        self._tuning = tuning
        self._power = power

    @property
    def enabled(self) -> bool:
        return self._recipe.market.growth

    def begin(self, chapter: int, protagonist: str) -> None:
        if not self.enabled:
            return
        self._blackboard.set_flag("cost_paid", False)
        self._blackboard.set(SNAPSHOT_KEY, self._snapshot(chapter, protagonist))

    def settle(self, chapter: int, protagonist: str) -> GrowthResult:
        if not self.enabled:
            return GrowthResult(False, False, 0, 0, 0, 0)
        existing = next((item for item in self._history() if int(item.get("chapter", 0) or 0) == chapter), None)
        if isinstance(existing, dict):
            return GrowthResult(
                gained=bool(existing.get("gained")),
                paid=bool(existing.get("paid")),
                level_jump=int(existing.get("level_jump", 0) or 0),
                resources_delta=int(existing.get("resources_delta", 0) or 0),
                relations_delta=int(existing.get("relations_delta", 0) or 0),
                status_delta=int(existing.get("status_delta", 0) or 0),
                violations=list(existing.get("violations", []) or []),
            )
        before = self._blackboard.get(SNAPSHOT_KEY)
        after = self._snapshot(chapter, protagonist)
        if not isinstance(before, dict):
            return GrowthResult(False, False, 0, 0, 0, 0)
        level_jump = int(after["level"]) - int(before["level"])
        resources_delta = int(after["resources"]) - int(before["resources"])
        relations_delta = int(after["relations"]) - int(before["relations"])
        status_delta = int(after["status"]) - int(before["status"])
        gained = level_jump > 0 or relations_delta > 0 or status_delta > 0
        paid = (
            bool(self._blackboard.get("flags.cost_paid", False))
            or int(after["hp"]) < int(before["hp"])
            or resources_delta < 0
            or relations_delta < 0
            or status_delta < 0
        )
        violations: list[str] = []
        if level_jump > self._tuning.growth_max_jump:
            violations.append("growth_jump_too_large")
        if self._tuning.growth_cost_required and gained and not paid:
            violations.append("growth_without_cost")
        expected = 1.0 + (chapter - 1) / max(0.1, self._recipe.market.levels_per_chapter)
        level_gap = after["level"] - expected
        if level_gap > 1:
            violations.append("growth_ahead")
        elif level_gap < -1:
            violations.append("growth_behind")
        result = GrowthResult(
            gained=gained,
            paid=paid,
            level_jump=level_jump,
            expected_level=round(expected, 2),
            level_gap=round(level_gap, 2),
            resources_delta=resources_delta,
            relations_delta=relations_delta,
            status_delta=status_delta,
            violations=violations,
        )
        history = self._history()
        history.append(
            {
                "chapter": chapter,
                "level": after["level"],
                "gained": gained,
                "paid": paid,
                "level_jump": level_jump,
                "resources_delta": resources_delta,
                "relations_delta": relations_delta,
                "status_delta": status_delta,
                "violations": violations,
            }
        )
        self._blackboard.set(HISTORY_KEY, history[-40:])
        return result

    def history(self) -> list[dict[str, Any]]:
        return self._history()

    def _history(self) -> list[dict[str, Any]]:
        value = self._blackboard.get(HISTORY_KEY, [])
        return list(value) if isinstance(value, list) else []

    def _snapshot(self, chapter: int, protagonist: str) -> dict[str, int]:
        current = self._blackboard.current(protagonist)
        persistent = self._blackboard.get(f"characters.{protagonist}.persistent", {}) or {}
        level = 0
        if self._power is not None:
            level = int(self._power.get_power_level(protagonist) or 0)
        else:
            level = int(persistent.get("level", 0) or 0)
        return {
            "chapter": chapter,
            "level": level,
            "resources": _sum_values(persistent.get("resources")),
            "relations": _sum_relations(persistent.get("relationships")),
            "status": _sum_values(persistent.get("status")),
            "hp": int(current.get("hp", 100) or 0),
        }


def _sum_values(value: Any) -> int:
    if not isinstance(value, dict):
        return 0
    return sum(int(item) for item in value.values() if isinstance(item, (int, float)))


def _sum_relations(value: Any) -> int:
    if not isinstance(value, dict):
        return 0
    total = 0
    for item in value.values():
        if isinstance(item, dict):
            total += int(item.get("value", 0) or 0)
        elif isinstance(item, (int, float)):
            total += int(item)
    return total
