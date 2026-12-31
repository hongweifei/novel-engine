"""回合结算：先收集本回合全部计划，再统一消解目标冲突与移动容量。"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from novel_engine.config.schemas import ConflictConfig
from novel_engine.core.action_categories import is_hostile, is_movement
from novel_engine.core.models import ActionResult

Acquire = Callable[["PlannedTurn"], "str | None"]
"""锁定判定：返回空表示可以执行，返回字符串表示中断理由。"""


@dataclass
class PlannedTurn:
    character_id: str
    priority: int
    action: ActionResult
    plan: Any
    arbitration: Any
    scene: dict[str, Any]
    start_tick: float = 0.0
    end_tick: float = 0.0
    interrupted: bool = False
    locked: bool = False
    reason: str = ""
    notes: list[str] = field(default_factory=list)


def overlaps(first: PlannedTurn, second: PlannedTurn) -> bool:
    """两个行动的时间区间是否重叠。未声明区间的行动视为同一时刻。"""
    if first.start_tick == first.end_tick == 0 and second.start_tick == second.end_tick == 0:
        return True
    return first.start_tick < second.end_tick and second.start_tick < first.end_tick


class TurnResolver:
    def __init__(self, settings: ConflictConfig | None = None, acquire: Acquire | None = None) -> None:
        self._settings = settings or ConflictConfig()
        self._acquire = acquire

    def resolve(self, turns: list[PlannedTurn]) -> list[PlannedTurn]:
        ordered = sorted(turns, key=lambda turn: (-turn.priority, turn.character_id))
        claimed_targets: dict[str, PlannedTurn] = {}
        claimed_objects: dict[tuple[str, str], PlannedTurn] = {}
        destinations: dict[str, list[PlannedTurn]] = {}
        for turn in ordered:
            if turn.interrupted:
                continue
            if self._acquire is not None:
                reason = self._acquire(turn)
                if reason:
                    turn.interrupted = True
                    turn.locked = True
                    turn.reason = reason
                    continue
            action = turn.action
            claim = action.params.get("claim") or action.metadata.get("claim")
            if isinstance(claim, dict) and str(claim.get("id", "")):
                key = (str(claim.get("kind", "item")), str(claim["id"]))
                owner = claimed_objects.get(key)
                if owner is not None and owner.character_id != turn.character_id and overlaps(turn, owner):
                    turn.interrupted = True
                    turn.reason = f"{key[1]} 已被 {owner.character_id} 占用"
                    continue
                claimed_objects[key] = turn
            if is_hostile(action.category) and action.target_id and self._settings.hostile_target == "highest_priority":
                owner = claimed_targets.get(action.target_id)
                if owner is not None and owner.character_id != turn.character_id and overlaps(turn, owner):
                    turn.interrupted = True
                    turn.reason = f"目标已被 {owner.character_id} 先行处置"
                    continue
                claimed_targets[action.target_id] = turn
            if is_movement(action.category):
                destination = str(action.params.get("destination", "") or "")
                if destination and self._settings.movement_capacity > 0:
                    concurrent = [item for item in destinations.get(destination, []) if overlaps(turn, item)]
                    if len(concurrent) >= self._settings.movement_capacity:
                        turn.interrupted = True
                        turn.reason = f"{destination} 已满"
                        continue
                    destinations.setdefault(destination, []).append(turn)
        return ordered


def concurrent(turns: list[PlannedTurn]) -> list[PlannedTurn]:
    """返回与其他未中断行动存在区间重叠的行动。"""
    active = [turn for turn in turns if not turn.interrupted]
    return [turn for turn in active if any(other is not turn and overlaps(turn, other) for other in active)]
