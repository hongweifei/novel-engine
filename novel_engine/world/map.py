"""世界地图：地点、连接、距离与移动。"""

from __future__ import annotations

from collections import deque
from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.config.schemas import WorldMapLocation
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.locations import location_type


class WorldMap:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._locations = bundle.world.world_map.locations

    def get_type(self, location: str) -> str:
        return location_type(self._bundle, self._blackboard, location)

    def neighbors(self, location: str) -> dict[str, int]:
        item = self._location(location)
        return dict(item.connections) if item else {}

    def adjacent(self, start: str, target: str) -> bool:
        return target in self.neighbors(start) or start in self.neighbors(target)

    def sealed(self, location: str) -> bool:
        item = self._location(location)
        return bool(item.sealed) if item else False

    def visible_between(self, start: str, target: str) -> bool:
        if not start or not target or start == target:
            return True
        if self.sealed(start) or self.sealed(target):
            return False
        return self.adjacent(start, target)

    def scent_open(self, start: str, target: str) -> bool:
        if not start or not target:
            return True
        return not self.sealed(start) and not self.sealed(target)

    def distance(self, start: str, target: str) -> int:
        if start == target:
            return 0
        locations = self._current_locations()
        if start not in locations or target not in locations:
            return 99
        queue: deque[tuple[str, int]] = deque([(start, 0)])
        seen = {start}
        while queue:
            current, cost = queue.popleft()
            for neighbor, weight in self.neighbors(current).items():
                if neighbor == target:
                    return cost + weight
                if neighbor not in seen:
                    seen.add(neighbor)
                    queue.append((neighbor, cost + weight))
        return 99

    def move(self, character_id: str, target: str) -> int:
        current = str(self._blackboard.get(f"characters.{character_id}.current.location", "") or "")
        cost = self.distance(current, target)
        self._blackboard.set(f"characters.{character_id}.current.moving_to", target)
        self._blackboard.set(f"characters.{character_id}.current.remaining_ticks", cost)
        return cost

    def tick(self, ticks: int) -> None:
        for character_id in self._blackboard.character_ids():
            remaining = int(self._blackboard.get(f"characters.{character_id}.current.remaining_ticks", 0) or 0)
            if remaining <= 0:
                continue
            remaining = max(0, remaining - ticks)
            self._blackboard.set(f"characters.{character_id}.current.remaining_ticks", remaining)
            if remaining == 0:
                target = self._blackboard.get(f"characters.{character_id}.current.moving_to")
                if target:
                    self._blackboard.set(f"characters.{character_id}.current.location", target)
                    self._blackboard.delete(f"characters.{character_id}.current.moving_to")

    def get_present_characters(self, location: str) -> list[str]:
        result: list[str] = []
        for character_id in self._blackboard.character_ids():
            current = self._blackboard.current(character_id)
            if current.get("location") == location and not current.get("moving_to"):
                result.append(character_id)
        return result

    def get_location_type(self, location: str) -> str:
        return self.get_type(location)

    def _current_locations(self) -> dict[str, Any]:
        overlay = self._blackboard.get("instance.locations", None)
        if isinstance(overlay, dict) and overlay:
            return overlay
        return self._locations

    def _location(self, location: str) -> WorldMapLocation | None:
        overlay = self._blackboard.get("instance.locations", None)
        if isinstance(overlay, dict) and overlay:
            raw = overlay.get(location)
            if isinstance(raw, WorldMapLocation):
                return raw
            if isinstance(raw, dict):
                return WorldMapLocation(
                    type=str(raw.get("type", "town")),
                    connections={str(key): int(value) for key, value in (raw.get("connections", {}) or {}).items()},
                    scent=bool(raw.get("scent", True)),
                    sealed=bool(raw.get("sealed", False)),
                )
            return None
        return self._locations.get(location)
