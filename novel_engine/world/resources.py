"""资源系统：角色持有的通用存量，按刻衰减，跌破临界值时发出告警。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from novel_engine.config.schemas import ResourceConfig
from novel_engine.core.listeners import ListenerScope

RESOURCES_PATH = "characters.{character_id}.persistent.resources"
ALERT_PATH = "resource_alerts.{character_id}.{resource_id}"
DEPLETED_PATH = "resource_depleted.{character_id}.{resource_id}"


@dataclass
class ResourceAlert:
    character_id: str
    resource_id: str
    value: float
    effects: dict[str, Any]
    kind: str = "critical"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ResourceSystem:
    def __init__(self, bundle: Any, blackboard: Any) -> None:
        self._bundle = bundle
        self._board = blackboard
        self._config: dict[str, ResourceConfig] = {item.id: item for item in bundle.world.resources}
        self._listeners = ListenerScope()
        self._listeners.watch(blackboard, "config.revision", lambda _: self.reload())

    def close(self) -> None:
        self._listeners.close()

    def reload(self) -> None:
        """按当前配置重建资源定义。"""
        self._config = {item.id: item for item in self._bundle.world.resources}

    def ids(self) -> list[str]:
        return list(self._config)

    def config(self, resource_id: str) -> ResourceConfig | None:
        return self._config.get(resource_id)

    def stored(self, character_id: str) -> dict[str, float]:
        raw = self._board.get(RESOURCES_PATH.format(character_id=character_id), {}) or {}
        return {str(key): float(value or 0.0) for key, value in raw.items()}

    def ensure(self, character_id: str) -> dict[str, float]:
        resources = self.stored(character_id)
        changed = False
        for resource_id, config in self._config.items():
            if resource_id not in resources:
                resources[resource_id] = config.initial
                changed = True
        if changed:
            self._board.set(RESOURCES_PATH.format(character_id=character_id), resources)
        return resources

    def get(self, character_id: str, resource_id: str) -> float:
        resources = self.ensure(character_id)
        return float(resources.get(resource_id, 0.0))

    def set(self, character_id: str, resource_id: str, value: float) -> float:
        resources = self.ensure(character_id)
        config = self._config.get(resource_id)
        if config is not None:
            value = max(config.minimum, value)
            if config.maximum is not None:
                value = min(config.maximum, value)
        resources[resource_id] = value
        self._board.set(RESOURCES_PATH.format(character_id=character_id), resources)
        return value

    def adjust(self, character_id: str, resource_id: str, delta: float) -> float:
        return self.set(character_id, resource_id, self.get(character_id, resource_id) + delta)

    def critical(self, character_id: str) -> list[str]:
        resources = self.ensure(character_id)
        return [
            resource_id
            for resource_id, config in self._config.items()
            if config.critical_below is not None and resources.get(resource_id, 0.0) <= config.critical_below
        ]

    def tick(self, ticks: int) -> list[ResourceAlert]:
        if not self._config:
            return []
        alerts: list[ResourceAlert] = []
        for character_id in self._board.character_ids():
            if self._board.is_dead(character_id):
                continue
            resources = self.ensure(character_id)
            for resource_id, config in self._config.items():
                value = float(resources.get(resource_id, config.initial))
                if config.decay_per_tick:
                    value = max(config.minimum, value + config.decay_per_tick * max(1, ticks))
                if config.maximum is not None:
                    value = min(config.maximum, value)
                resources[resource_id] = value
                if config.critical_below is not None:
                    self._check_critical(character_id, resource_id, config, value, alerts)
                self._check_depleted(character_id, resource_id, config, value, alerts)
            self._board.set(RESOURCES_PATH.format(character_id=character_id), resources)
        return alerts

    def _check_depleted(
        self,
        character_id: str,
        resource_id: str,
        config: ResourceConfig,
        value: float,
        alerts: list[ResourceAlert],
    ) -> None:
        key = DEPLETED_PATH.format(character_id=character_id, resource_id=resource_id)
        depleted = value <= config.minimum
        if not depleted:
            self._board.set(key, False)
            return
        if self._board.get(key, False):
            return
        self._board.set(key, True)
        if not config.on_depleted:
            return
        alerts.append(
            ResourceAlert(
                character_id=character_id,
                resource_id=resource_id,
                value=value,
                effects=dict(config.on_depleted),
                kind="depleted",
            )
        )

    def _check_critical(
        self,
        character_id: str,
        resource_id: str,
        config: ResourceConfig,
        value: float,
        alerts: list[ResourceAlert],
    ) -> None:
        key = ALERT_PATH.format(character_id=character_id, resource_id=resource_id)
        state = self._board.get(key, None)
        now_critical = value <= float(config.critical_below or 0.0)
        if not now_critical:
            if state:
                self._board.set(key, {"active": False, "tick": self._board.sim_tick()})
            return
        last_tick = int((state or {}).get("tick", -(10**9))) if isinstance(state, dict) else -(10**9)
        if (
            isinstance(state, dict)
            and state.get("active")
            and self._board.sim_tick() - last_tick < config.critical_cooldown
        ):
            return
        self._board.set(key, {"active": True, "tick": self._board.sim_tick()})
        alerts.append(
            ResourceAlert(
                character_id=character_id,
                resource_id=resource_id,
                value=value,
                effects=dict(config.on_critical or {}),
            )
        )
