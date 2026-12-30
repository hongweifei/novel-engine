"""天气系统：按确定性概率切换状态，影响感知范围与移动耗时。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.schemas import WeatherStateConfig
from novel_engine.core.listeners import ListenerScope
from novel_engine.core.rng import Rng

STATE_PATH = "weather.state"


class WeatherSystem:
    def __init__(self, bundle: Any, blackboard: Any, rng: Rng | None = None) -> None:
        self._bundle = bundle
        self._board = blackboard
        self._config = bundle.world.weather
        self._rng = rng or Rng()
        self._states: dict[str, WeatherStateConfig] = {item.id: item for item in self._config.states}
        self._listeners = ListenerScope()
        self._listeners.watch(blackboard, "config.revision", lambda _: self.reload())

    def close(self) -> None:
        self._listeners.close()

    def reload(self) -> None:
        """按当前配置重建天气状态表。"""
        self._config = self._bundle.world.weather
        self._states = {item.id: item for item in self._config.states}

    def enabled(self) -> bool:
        return bool(self._config.enabled and self._states)

    def current_id(self) -> str:
        stored = str(self._board.get(STATE_PATH, "") or "")
        return stored or self._config.start

    def state(self) -> WeatherStateConfig | None:
        return self._states.get(self.current_id())

    def label(self) -> str:
        state = self.state()
        return (state.label or state.id) if state else self.current_id()

    def media(self) -> dict[str, float]:
        state = self.state()
        if state is None:
            return {"sight": 1.0, "sound": 1.0, "scent": 1.0}
        return {"sight": state.sight, "sound": state.sound, "scent": state.scent}

    def movement(self) -> float:
        state = self.state()
        return state.movement if state else 1.0

    def tick(self, ticks: int) -> str:
        if not self.enabled():
            return self.current_id()
        current = self.current_id()
        for _ in range(max(1, ticks)):
            if len(self._states) < 2 or not self._rng.chance(self._config.transition):
                continue
            candidates = sorted(state_id for state_id in self._states if state_id != current)
            current = self._rng.choice(candidates)
        self._board.set(STATE_PATH, current)
        return current
