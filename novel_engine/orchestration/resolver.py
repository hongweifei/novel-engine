"""回合结算：先收集本回合全部计划，再统一消解目标冲突与移动容量。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from novel_engine.config.schemas import ConflictConfig
from novel_engine.core.action_categories import is_hostile, is_movement
from novel_engine.core.models import ActionResult


@dataclass
class PlannedTurn:
    character_id: str
    priority: int
    action: ActionResult
    plan: Any
    arbitration: Any
    scene: dict[str, Any]
    interrupted: bool = False
    reason: str = ""
    notes: list[str] = field(default_factory=list)


class TurnResolver:
    def __init__(self, settings: ConflictConfig | None = None) -> None:
        self._settings = settings or ConflictConfig()

    def resolve(self, turns: list[PlannedTurn]) -> list[PlannedTurn]:
        ordered = sorted(turns, key=lambda turn: (-turn.priority, turn.character_id))
        claimed_targets: dict[str, str] = {}
        claimed_objects: dict[tuple[str, str], str] = {}
        destinations: dict[str, int] = {}
        for turn in ordered:
            action = turn.action
            claim = action.params.get("claim") or action.metadata.get("claim")
            if isinstance(claim, dict) and str(claim.get("id", "")):
                key = (str(claim.get("kind", "item")), str(claim["id"]))
                owner = claimed_objects.get(key)
                if owner is not None and owner != turn.character_id:
                    turn.interrupted = True
                    turn.reason = f"{key[1]} 已被 {owner} 占用"
                    continue
                claimed_objects[key] = turn.character_id
            if is_hostile(action.category) and action.target_id and self._settings.hostile_target == "highest_priority":
                owner = claimed_targets.get(action.target_id)
                if owner is not None and owner != turn.character_id:
                    turn.interrupted = True
                    turn.reason = f"目标已被 {owner} 先行处置"
                    continue
                claimed_targets[action.target_id] = turn.character_id
            if is_movement(action.category):
                destination = str(action.params.get("destination", "") or "")
                if destination and self._settings.movement_capacity > 0:
                    current = destinations.get(destination, 0)
                    if current >= self._settings.movement_capacity:
                        turn.interrupted = True
                        turn.reason = f"{destination} 已满"
                        continue
                    destinations[destination] = current + 1
        return ordered
