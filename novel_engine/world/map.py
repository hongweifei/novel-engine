"""世界地图：地点、连接、距离与移动。"""

from __future__ import annotations

import hashlib
import math
from collections import deque
from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.config.schemas import WorldMapLocation
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.listeners import ListenerScope
from novel_engine.core.locations import location_type
from novel_engine.world.occlusion import DEFAULT_EXTENT, CoverProfile, OcclusionField, Opening

DEFAULT_BODY_HEIGHT = 1.8
DEFAULT_BODY_WIDTH = 0.6
DEFAULT_PLACEMENT_RADIUS = 3.0


def _slot(character_id: str) -> float:
    """编号的稳定散列，映射到零到三百六十度。跨进程一致。"""
    digest = hashlib.sha256(character_id.encode("utf-8")).digest()
    return (int.from_bytes(digest[:4], "big") % 36000) / 100.0


class WorldMap:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._locations = bundle.world.world_map.locations
        self._views: dict[str, WorldMapLocation | None] = {}
        self._view_source: dict[str, Any] | None = None
        self._listeners = ListenerScope()
        self._listeners.watch(blackboard, "instance.locations", self._invalidate_views, priority=100)
        self._listeners.watch(blackboard, "config.revision", self._invalidate_views, priority=100)
        self.occlusion = OcclusionField(blackboard, bundle)

    def close(self) -> None:
        self._listeners.close()
        self.occlusion.close()

    def reload(self) -> None:
        """按当前配置重建静态地点索引，并失效地点视图缓存。"""
        self._locations = self._bundle.world.world_map.locations
        self.occlusion.reload()
        self._invalidate_views()

    def _invalidate_views(self, value: Any = None) -> None:
        self._views = {}
        self._view_source = None

    def get_type(self, location: str) -> str:
        return location_type(self._bundle, self._blackboard, location)

    def neighbors(self, location: str) -> dict[str, int]:
        item = self._location(location)
        return dict(item.connections) if item else {}

    def views(self, location: str, facing: str = "", facing_enabled: bool = False) -> dict[str, int]:
        """可直接看见的地点。未声明时等于相邻地点，动态遮挡会移除边。"""
        item = self._location(location)
        if item is not None and item.views:
            raw = {name: self.neighbors(location).get(name, 1) for name in item.views}
        else:
            raw = self.neighbors(location)
        if facing_enabled and facing and item is not None and item.view_directions:
            raw = {name: cost for name, cost in raw.items() if item.view_directions.get(name, facing) == facing}
        return {name: cost for name, cost in raw.items() if not self.blocked(location, name)}

    def blocked(self, start: str, target: str) -> bool:
        return frozenset({start, target}) in self._occlusions()

    def block(self, start: str, target: str) -> None:
        occlusions = [item for item in self._occlusion_list() if not self._same_edge(item, start, target)]
        occlusions.append({"from": start, "to": target})
        self._blackboard.set("occlusions", occlusions)

    def open(self, start: str, target: str) -> None:
        occlusions = [item for item in self._occlusion_list() if not self._same_edge(item, start, target)]
        self._blackboard.set("occlusions", occlusions)

    def coordinates(self, location: str) -> tuple[float, float] | None:
        item = self._location(location)
        if item is None:
            return None
        return (float(item.x), float(item.y))

    def point(self, entity: str) -> tuple[float, float] | None:
        """角色或地点的平面坐标。角色未声明坐标时按地点半径与编号求出站位。"""
        current = self._blackboard.get(f"characters.{entity}.current")
        if isinstance(current, dict):
            x = current.get("x")
            y = current.get("y")
            if x is not None and y is not None:
                return (float(x), float(y))
            return self._placement(entity, str(current.get("location", "")))
        return self.coordinates(entity)

    def placement(self, character_id: str, location: str) -> tuple[float, float] | None:
        """角色在地点内的站位。方位由编号的摘要决定，因此同一角色每次得到同一位置。"""
        return self._placement(character_id, location)

    def _placement(self, character_id: str, location: str) -> tuple[float, float] | None:
        center = self.coordinates(location)
        if center is None:
            return None
        item = self._location(location)
        radius = item.placement_radius if item is not None else DEFAULT_PLACEMENT_RADIUS
        if radius <= 0.0:
            return center
        angle = math.radians(_slot(character_id))
        return (center[0] + math.sin(angle) * radius, center[1] + math.cos(angle) * radius)

    def entity_location(self, entity: str) -> str:
        current = self._blackboard.get(f"characters.{entity}.current")
        if isinstance(current, dict):
            return str(current.get("location", ""))
        return entity

    def cover_profile(self) -> CoverProfile:
        """目标轮廓尺寸，取自感知配置。"""
        config = self._bundle.world.perception or {}
        return CoverProfile(
            height=float(config.get("body_height", DEFAULT_BODY_HEIGHT)),
            width=float(config.get("body_width", DEFAULT_BODY_WIDTH)),
        )

    def cover(
        self,
        observer: str,
        target: str,
        profile: CoverProfile | None = None,
        eye_height: float = 1.6,
        target_eye_height: float = 1.6,
    ) -> float:
        """目标轮廓的遮蔽比例。观察者与目标都可以是角色或地点。"""
        first = self.point(observer)
        second = self.point(target)
        if first is None or second is None:
            return 0.0
        source_z = self.elevation(self.entity_location(observer)) + eye_height
        target_z = self.elevation(self.entity_location(target)) + target_eye_height
        return self.occlusion.cover(first, second, source_z, target_z, profile or self.cover_profile())

    def elevation(self, location: str) -> float:
        item = self._location(location)
        return float(item.elevation) if item else 0.0

    def ceiling(self, location: str) -> float | None:
        item = self._location(location)
        return None if item is None or item.ceiling is None else float(item.ceiling)

    def obstruction(self, start: str, target: str) -> float:
        item = self._location(start)
        if item is None:
            return 0.0
        return max(0.0, float(item.obstructions.get(target, 0.0)))

    @staticmethod
    def direction_angle(direction: str) -> float | None:
        angles = {
            "北": 0.0,
            "东北": 45.0,
            "东": 90.0,
            "东南": 135.0,
            "南": 180.0,
            "西南": 225.0,
            "西": 270.0,
            "西北": 315.0,
        }
        if direction in angles:
            return angles[direction]
        try:
            return float(direction) % 360.0
        except (TypeError, ValueError):
            return None

    def bearing(self, start: str, target: str) -> float | None:
        first = self.coordinates(start)
        second = self.coordinates(target)
        if first is None or second is None:
            return None
        delta_x = second[0] - first[0]
        delta_y = second[1] - first[1]
        if delta_x == 0 and delta_y == 0:
            return None
        return math.degrees(math.atan2(delta_x, delta_y)) % 360.0

    def in_cone(self, observer: str, target: str, facing: str, fov: float) -> bool:
        facing_angle = self.direction_angle(facing)
        bearing = self.bearing(observer, target)
        if facing_angle is None or bearing is None or fov >= 360:
            return True
        delta = abs((bearing - facing_angle + 180.0) % 360.0 - 180.0)
        return delta <= fov / 2.0

    def ray_clear(
        self,
        start: str,
        target: str,
        eye_height: float,
        target_eye_height: float,
    ) -> bool:
        if not self.has_3d(start, target):
            return True
        source_z = self.elevation(start) + eye_height
        target_z = self.elevation(target) + target_eye_height
        middle = (source_z + target_z) / 2.0
        obstruction = self.obstruction(start, target)
        below_wall = obstruction > 0 and middle < self.elevation(start) + obstruction
        ceiling = self.ceiling(start)
        over_ceiling = ceiling is not None and target_z > self.elevation(start) + ceiling
        return not (below_wall or over_ceiling)

    def has_3d(self, start: str, target: str) -> bool:
        first = self._location(start)
        second = self._location(target)
        if first is None or second is None:
            return False
        return bool(
            first.obstructions or first.ceiling is not None or first.elevation != 0.0 or second.elevation != 0.0
        )

    def attenuation(
        self,
        start: str,
        target: str,
        medium: str,
        eye_height: float = 1.6,
        target_eye_height: float = 1.6,
    ) -> float:
        """空间遮蔽对两点之间信号的剩余强度，范围零到一。"""
        first = self.point(start)
        second = self.point(target)
        if first is None or second is None:
            return 1.0
        source_z = self.elevation(self.entity_location(start)) + eye_height
        target_z = self.elevation(self.entity_location(target)) + target_eye_height
        return self.occlusion.attenuation(first, second, source_z, target_z, medium)

    def blockers(
        self,
        start: str,
        target: str,
        medium: str,
        eye_height: float = 1.6,
        target_eye_height: float = 1.6,
    ) -> tuple[str, ...]:
        """位于两点连线上的遮蔽体编号。"""
        first = self.point(start)
        second = self.point(target)
        if first is None or second is None:
            return ()
        source_z = self.elevation(self.entity_location(start)) + eye_height
        target_z = self.elevation(self.entity_location(target)) + target_eye_height
        return self.occlusion.blockers(first, second, source_z, target_z, medium)

    def place_occluder(
        self,
        occluder_id: str,
        x: float,
        y: float,
        length: float = DEFAULT_EXTENT,
        width: float = DEFAULT_EXTENT,
        orientation: float = 0.0,
        height: float = 2.0,
        base: float = 0.0,
        opacity: dict[str, float] | None = None,
        mobile: bool = False,
        label: str = "",
        location: str = "",
        lifetime: float | None = None,
        path: tuple[tuple[float, float], ...] | None = None,
        speed: float = 1.0,
        loop: bool = False,
        openings: tuple[Opening, ...] = (),
    ) -> None:
        self.occlusion.place(
            occluder_id,
            x,
            y,
            length,
            width,
            orientation,
            height,
            base,
            opacity,
            mobile,
            label,
            location,
            None,
            lifetime,
            path,
            speed,
            loop,
            openings,
        )

    def move_occluder(self, occluder_id: str, x: float, y: float) -> None:
        self.occlusion.move(occluder_id, x, y)

    def drift_occluder(
        self,
        occluder_id: str,
        path: tuple[tuple[float, float], ...],
        speed: float = 1.0,
        loop: bool = False,
    ) -> None:
        self.occlusion.drift_path(occluder_id, path, speed, loop)

    def shade_occluder(self, occluder_id: str, medium: str, value: float) -> None:
        self.occlusion.shade(occluder_id, medium, value)

    def remove_occluder(self, occluder_id: str) -> None:
        self.occlusion.remove(occluder_id)

    def sight_signal(
        self,
        start: str,
        target: str,
        max_hops: int,
        facing: str = "",
        facing_enabled: bool = False,
        eye_height: float = 1.6,
        target_eye_height: float = 1.6,
        fov: float = 360.0,
    ) -> float:
        """沿可见关系传播的视觉信号强度，超过跳数上限即不可达。

        只计介质透过率与静态遮挡，空间遮蔽体由覆盖率单独表达，两者在感知处相乘。
        """
        if not start or not target:
            return 0.0
        if start == target:
            return 1.0
        best: dict[str, float] = {start: self.media(start).get("sight", 1.0)}
        frontier: deque[tuple[str, int]] = deque([(start, 0)])
        while frontier:
            current, depth = frontier.popleft()
            if depth >= max(1, max_hops):
                continue
            product = best[current]
            for neighbor in self.views(current, facing if current == start else "", facing_enabled):
                if current == start and not self.in_cone(start, neighbor, facing, fov):
                    continue
                if not self.ray_clear(current, neighbor, eye_height, target_eye_height):
                    continue
                candidate = product * self.media(neighbor).get("sight", 1.0)
                if candidate > best.get(neighbor, 0.0):
                    best[neighbor] = candidate
                    frontier.append((neighbor, depth + 1))
        return best.get(target, 0.0)

    def _occlusion_list(self) -> list[dict[str, str]]:
        raw = self._blackboard.get("occlusions", []) or []
        return [item for item in raw if isinstance(item, dict)]

    def _occlusions(self) -> set[frozenset[str]]:
        return {frozenset({str(item.get("from", "")), str(item.get("to", ""))}) for item in self._occlusion_list()}

    @staticmethod
    def _same_edge(item: dict[str, str], start: str, target: str) -> bool:
        return {str(item.get("from", "")), str(item.get("to", ""))} == {start, target}

    def adjacent(self, start: str, target: str) -> bool:
        return target in self.neighbors(start) or start in self.neighbors(target)

    def sealed(self, location: str) -> bool:
        item = self._location(location)
        return bool(item.sealed) if item else False

    def media(self, location: str) -> dict[str, float]:
        """地点对三种感官介质的透过程度，范围零到一。"""
        result = {"sight": 1.0, "sound": 1.0, "scent": 1.0}
        item = self._location(location)
        if item is None:
            return result
        if item.sealed:
            result.update({"sight": 0.0, "sound": 0.25, "scent": 0.0})
        if not item.scent:
            result["scent"] = 0.0
        for medium, value in (item.media or {}).items():
            if medium in result:
                result[medium] = max(0.0, min(1.0, float(value)))
        return result

    def signal(self, start: str, target: str, medium: str) -> float:
        """信号从起点传到目标点的剩余强度，按途经地点的透过程度累乘。"""
        if not start or not target:
            return 0.0
        if start == target:
            return 1.0
        best: dict[str, float] = {start: self.media(start).get(medium, 1.0)}
        queue: deque[str] = deque([start])
        while queue:
            current = queue.popleft()
            product = best[current]
            for neighbor in self.neighbors(current):
                candidate = product * self.media(neighbor).get(medium, 1.0)
                candidate *= self.attenuation(current, neighbor, medium)
                if candidate > best.get(neighbor, 0.0):
                    best[neighbor] = candidate
                    queue.append(neighbor)
        return best.get(target, 0.0)

    def visible_between(self, start: str, target: str) -> bool:
        """起点与目标之间是否有可见轮廓。空间遮蔽按覆盖率扣除。"""
        if start == target:
            return True
        return self.sight_signal(start, target, 1) * (1.0 - self.cover(start, target)) > 0.0

    def scent_open(self, start: str, target: str) -> bool:
        return self.signal(start, target, "scent") > 0.0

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

    def move(self, character_id: str, target: str) -> float:
        current = str(self._blackboard.get(f"characters.{character_id}.current.location", "") or "")
        cost = float(self.distance(current, target) * self._movement_multiplier())
        self._blackboard.set(f"characters.{character_id}.current.moving_to", target)
        self._blackboard.set(f"characters.{character_id}.current.remaining_ticks", cost)
        return cost

    def _movement_multiplier(self) -> float:
        config = self._bundle.world.weather
        if not config.enabled:
            return 1.0
        state_id = str(self._blackboard.get("weather.state", config.start) or config.start)
        for state in config.states:
            if state.id == state_id:
                return state.movement
        return 1.0

    def tick(self, ticks: float) -> None:
        for character_id in self._blackboard.character_ids():
            remaining = float(self._blackboard.get(f"characters.{character_id}.current.remaining_ticks", 0.0) or 0.0)
            if remaining <= 0:
                continue
            remaining = max(0.0, remaining - float(ticks))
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
        source = overlay if isinstance(overlay, dict) and overlay else None
        if source is not self._view_source:
            self._views = {}
            self._view_source = source
        if location in self._views:
            return self._views[location]
        view = self._build_location(location, source)
        self._views[location] = view
        return view

    def _build_location(self, location: str, source: dict[str, Any] | None) -> WorldMapLocation | None:
        if source is not None:
            raw = source.get(location)
            if isinstance(raw, WorldMapLocation):
                return raw
            if isinstance(raw, dict):
                return WorldMapLocation(
                    type=str(raw.get("type", "town")),
                    connections={str(key): int(value) for key, value in (raw.get("connections", {}) or {}).items()},
                    views=[str(name) for name in raw.get("views", []) or []],
                    scent=bool(raw.get("scent", True)),
                    sealed=bool(raw.get("sealed", False)),
                    media=dict(raw.get("media", {}) or {}),
                )
            return None
        return self._locations.get(location)
