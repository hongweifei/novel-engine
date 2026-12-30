"""事件总线：按距离分发世界事件。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.listeners import ListenerScope
from novel_engine.core.models import WorldEvent
from novel_engine.world.map import WorldMap

PENDING_PATH = "events.pending"


class EventBus:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard, world_map: WorldMap) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._map = world_map
        self._capture: list[WorldEvent] | None = None
        self._pending_cache: tuple[int, list[tuple[float, str, WorldEvent]]] | None = None
        self._listeners = ListenerScope()
        self._listeners.watch(blackboard, "events.pending_version", self._invalidate_pending, priority=100, force=True)
        self._listeners.watch(blackboard, "config.revision", self._invalidate_pending, priority=100, force=True)

    def close(self) -> None:
        self._listeners.close()

    def reload(self) -> None:
        """队列保存在黑板，重建时失效解析缓存。"""
        self._invalidate_pending()

    def _invalidate_pending(self, value: Any = None) -> None:
        self._pending_cache = None

    @property
    def pending(self) -> list[tuple[float, str, WorldEvent]]:
        version = int(self._blackboard.get("events.pending_version", 0) or 0)
        if self._pending_cache is not None and self._pending_cache[0] == version:
            return self._pending_cache[1]
        stored = self._blackboard.get(PENDING_PATH, []) or []
        pending: list[tuple[float, str, WorldEvent]] = []
        for item in stored:
            if not isinstance(item, dict):
                continue
            event = item.get("event")
            if not isinstance(event, dict):
                continue
            pending.append(
                (
                    float(item.get("tick", 0.0) or 0.0),
                    str(item.get("character", "")),
                    WorldEvent.from_dict(event),
                )
            )
        self._pending_cache = (version, pending)
        return pending

    def _save_pending(self, pending: list[tuple[float, str, WorldEvent]]) -> None:
        self._blackboard.set(
            PENDING_PATH,
            [
                {"tick": tick, "character": character_id, "event": event.to_dict()}
                for tick, character_id, event in pending
            ],
        )
        version = int(self._blackboard.get("events.pending_version", 0) or 0) + 1
        self._blackboard.set("events.pending_version", version)
        self._pending_cache = None

    @property
    def capturing(self) -> bool:
        return self._capture is not None

    def begin_capture(self) -> None:
        self._capture = []

    def end_capture(self) -> list[WorldEvent]:
        captured = self._capture or []
        self._capture = None
        return captured

    def broadcast(self, event: WorldEvent) -> None:
        if self._capture is not None:
            self._capture.append(event)
            return
        settings = self._bundle.world.event_settings or {}
        max_world = int(settings.get("max_world_events", 200) or 200)
        events = list(self._blackboard.get("world_events", []) or [])
        events.append(event.to_dict())
        self._blackboard.set("world_events", self._trim(events, max_world))
        adjacent_delay = int(settings.get("adjacent_delay_ticks", 1) or 1)
        same_delay = int(settings.get("same_location_delay_ticks", 0) or 0)
        by_location: dict[str, list[str]] = {}
        for character_id in self._blackboard.character_ids():
            location = str(self._blackboard.current(character_id).get("location", ""))
            by_location.setdefault(location, []).append(character_id)
        pending = self.pending
        for location, members in by_location.items():
            distance = self._map.distance(event.location, location)
            if distance > 1:
                continue
            delay = same_delay if distance == 0 else adjacent_delay
            for character_id in members:
                pending.append((event.tick + delay, character_id, event))
        self._save_pending(pending)

    def tick(self, ticks: float) -> list[WorldEvent]:
        current_tick = float(self._blackboard.get("sim_tick", 0.0) or 0.0)
        pending = self.pending
        due = [item for item in pending if item[0] <= current_tick]
        self._save_pending([item for item in pending if item[0] > current_tick])
        delivered: list[WorldEvent] = []
        max_known = int((self._bundle.world.event_settings or {}).get("max_known_events", 100) or 100)
        for _, character_id, event in due:
            delivered.append(event)
            events = list(self._blackboard.get(f"characters.{character_id}.known.events", []) or [])
            events.append(event.to_dict())
            self._blackboard.set(f"characters.{character_id}.known.events", self._trim(events, max_known))
        return delivered

    @staticmethod
    def _trim(items: list[dict[str, Any]], limit: int) -> list[dict[str, Any]]:
        if len(items) <= limit:
            return items
        indexed = list(enumerate(items))
        keep = sorted(indexed, key=lambda pair: (float(pair[1].get("importance", 50.0) or 50.0), pair[0]))[-limit:]
        kept = {index for index, _ in keep}
        return [item for index, item in indexed if index in kept]

    def chain(self, event_id: str) -> list[dict[str, Any]]:
        """沿 `causes` 反查事件链，返回从自身到根因的顺序。"""
        events = self._blackboard.get("world_events", []) or []
        by_id = {str(item.get("event_id", "")): item for item in events if isinstance(item, dict)}
        result: list[dict[str, Any]] = []
        stack = [event_id]
        seen: set[str] = set()
        while stack:
            current = stack.pop()
            if current in seen:
                continue
            seen.add(current)
            event = by_id.get(current)
            if event is None:
                continue
            result.append(event)
            stack.extend(str(cause) for cause in event.get("causes", []) or [])
        return result

    def get_events(self, location: str, tick: int | None = None) -> list[dict[str, Any]]:
        events = self._blackboard.get("world_events", []) or []
        if tick is None:
            return [item for item in events if item.get("location") == location]
        return [item for item in events if item.get("location") == location and int(item.get("tick", 0)) <= tick]
