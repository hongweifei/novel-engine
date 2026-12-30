"""世界时间：刻、时段与日。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.listeners import ListenerScope


class WorldTime:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._config = bundle.world.time
        self._listeners = ListenerScope()
        self._listeners.watch(blackboard, "config.revision", lambda _: self.reload())

    def close(self) -> None:
        self._listeners.close()

    def reload(self) -> None:
        """按当前配置重建时间参数。"""
        self._config = self._bundle.world.time

    @property
    def tick(self) -> float:
        return float(self._blackboard.get("sim_tick", float(self._config.start_tick)) or 0.0)

    def advance(self, ticks: float) -> float:
        value = self.tick + max(0.0, float(ticks))
        self._blackboard.set("sim_tick", value)
        self._blackboard.set("in_game_time", self.to_game_time())
        return value

    def to_game_time(self) -> dict[str, Any]:
        return self.to_game_time_at(self.tick)

    def to_game_time_at(self, tick: float) -> dict[str, Any]:
        whole = int(tick // 1)
        day = whole // 24 + 1
        period_index = (whole % 24) // max(1, self._config.ticks_per_period)
        period = self._config.periods[period_index % len(self._config.periods)]
        hour = whole % 24
        if 5 <= hour < 11:
            phase = "早"
        elif 11 <= hour < 17:
            phase = "昼"
        elif 17 <= hour < 21:
            phase = "晚"
        else:
            phase = "夜"
        return {"day": day, "period": period, "tick": tick, "hour": hour, "phase": phase}

    def time_period(self) -> str:
        return str(self.to_game_time()["phase"])

    def format(self) -> str:
        value = self.to_game_time()
        return f"第{value['day']}天·{value['period']}"
