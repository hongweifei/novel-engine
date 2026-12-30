"""事件总线：按距离分发世界事件。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.models import WorldEvent
from novel_engine.world.map import WorldMap


class EventBus:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard, world_map: WorldMap) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._map = world_map
        self._pending: list[tuple[int, str, WorldEvent]] = []

    def broadcast(self, event: WorldEvent) -> None:
        events = list(self._blackboard.get("world_events", []) or [])
        events.append(event.to_dict())
        self._blackboard.set("world_events", events[-200:])
        settings = self._bundle.world.event_settings or {}
        adjacent_delay = int(settings.get("adjacent_delay_ticks", 1) or 1)
        same_delay = int(settings.get("same_location_delay_ticks", 0) or 0)
        by_location: dict[str, list[str]] = {}
        for character_id in self._blackboard.character_ids():
            location = str(self._blackboard.current(character_id).get("location", ""))
            by_location.setdefault(location, []).append(character_id)
        for location, members in by_location.items():
            distance = self._map.distance(event.location, location)
            if distance > 1:
                continue
            delay = same_delay if distance == 0 else adjacent_delay
            for character_id in members:
                self._pending.append((event.tick + delay, character_id, event))

    def tick(self, ticks: int) -> list[WorldEvent]:
        current_tick = int(self._blackboard.get("sim_tick", 0) or 0)
        due = [item for item in self._pending if item[0] <= current_tick]
        self._pending = [item for item in self._pending if item[0] > current_tick]
        delivered: list[WorldEvent] = []
        for _, character_id, event in due:
            delivered.append(event)
            events = list(self._blackboard.get(f"characters.{character_id}.known.events", []) or [])
            events.append(event.to_dict())
            self._blackboard.set(f"characters.{character_id}.known.events", events[-100:])
        return delivered

    def get_events(self, location: str, tick: int | None = None) -> list[dict[str, Any]]:
        events = self._blackboard.get("world_events", []) or []
        if tick is None:
            return [item for item in events if item.get("location") == location]
        return [item for item in events if item.get("location") == location and int(item.get("tick", 0)) <= tick]
