"""日程系统：非玩家角色的默认计划与覆盖条件。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.conditions import ConditionContext, evaluate
from novel_engine.core.listeners import ListenerScope


class ScheduleSystem:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._schedules = bundle.world.npc_schedules or {}
        self._listeners = ListenerScope()
        self._listeners.watch(blackboard, "config.revision", lambda _: self.reload())

    def close(self) -> None:
        self._listeners.close()

    def reload(self) -> None:
        """按当前配置重建日程索引。"""
        self._schedules = self._bundle.world.npc_schedules or {}

    def schedule_action(
        self, character_id: str, tick: int, context: ConditionContext | None = None
    ) -> dict[str, Any] | None:
        schedule = self._schedules.get(character_id)
        if not schedule:
            return None
        for override in schedule.get("overrides", []):
            if context and evaluate(override.get("condition"), context):
                return {"action": override.get("action"), "location": None, "override": True}
        for item in schedule.get("daily", []):
            start, end = item.get("tick_range", [0, 24])
            if _in_range(tick, int(start), int(end)):
                return {"action": item.get("action"), "location": item.get("location"), "override": False}
        return None

    def get_schedule(self, character_id: str) -> dict[str, Any] | None:
        return self._schedules.get(character_id)


def _in_range(tick: int, start: int, end: int) -> bool:
    tick %= 24
    if start <= end:
        return start <= tick < end
    return tick >= start or tick < end
