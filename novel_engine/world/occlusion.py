"""空间遮蔽：按几何求交计算视线、声音与气味的剩余强度。"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

from novel_engine.core.blackboard import Blackboard
from novel_engine.core.listeners import ListenerScope
from novel_engine.errors import BlackboardError

MEDIUMS = ("sight", "sound", "scent")
DEFAULT_OPACITY = {"sight": 1.0, "sound": 0.25, "scent": 0.15}
PATH = "world.occluders"


@dataclass(frozen=True)
class Occluder:
    occluder_id: str
    x: float
    y: float
    radius: float
    height: float
    base: float
    opacity: dict[str, float] = field(default_factory=dict)
    mobile: bool = False

    def opacity_for(self, medium: str) -> float:
        return max(0.0, min(1.0, float(self.opacity.get(medium, DEFAULT_OPACITY.get(medium, 0.0)))))

    def to_dict(self) -> dict[str, Any]:
        return {
            "occluder_id": self.occluder_id,
            "x": self.x,
            "y": self.y,
            "radius": self.radius,
            "height": self.height,
            "base": self.base,
            "opacity": dict(self.opacity),
            "mobile": self.mobile,
        }


def _closest(x0: float, y0: float, x1: float, y1: float, cx: float, cy: float) -> tuple[float, float]:
    """线段上离圆心最近的参数与距离。"""
    delta_x = x1 - x0
    delta_y = y1 - y0
    length = delta_x * delta_x + delta_y * delta_y
    if length == 0.0:
        return 0.0, math.hypot(cx - x0, cy - y0)
    parameter = ((cx - x0) * delta_x + (cy - y0) * delta_y) / length
    parameter = max(0.0, min(1.0, parameter))
    distance = math.hypot(cx - (x0 + delta_x * parameter), cy - (y0 + delta_y * parameter))
    return parameter, distance


class OcclusionField:
    def __init__(self, blackboard: Blackboard, bundle: Any) -> None:
        self._board = blackboard
        self._bundle = bundle
        self._cache: dict[str, Occluder] | None = None
        self._listeners = ListenerScope()
        self._listeners.watch(blackboard, PATH, lambda _: self.reload(), priority=95)
        self._listeners.watch(blackboard, "config.revision", lambda _: self.reload(), priority=95)

    def close(self) -> None:
        self._listeners.close()

    def reload(self) -> None:
        self._cache = None

    def all(self) -> tuple[Occluder, ...]:
        if self._cache is None:
            raw = self._board.get(PATH)
            entries = raw if isinstance(raw, list) else [item.model_dump() for item in self._bundle.world.occluders]
            self._cache = {item.occluder_id: item for item in (self._parse(entry) for entry in entries)}
        return tuple(self._cache.values())

    def get(self, occluder_id: str) -> Occluder:
        for item in self.all():
            if item.occluder_id == occluder_id:
                return item
        raise BlackboardError(f"遮蔽体不存在：{occluder_id}")

    @staticmethod
    def _parse(entry: Any) -> Occluder:
        if not isinstance(entry, dict):
            raise BlackboardError(f"遮蔽体条目必须是对象：{entry!r}")
        occluder_id = str(entry.get("occluder_id", ""))
        if not occluder_id:
            raise BlackboardError("遮蔽体缺少 occluder_id")
        opacity = entry.get("opacity") or {}
        if not isinstance(opacity, dict):
            raise BlackboardError(f"遮蔽体 {occluder_id} 的 opacity 必须是对象")
        return Occluder(
            occluder_id=occluder_id,
            x=float(entry.get("x", 0.0) or 0.0),
            y=float(entry.get("y", 0.0) or 0.0),
            radius=max(0.0, float(entry.get("radius", 1.0) or 0.0)),
            height=max(0.0, float(entry.get("height", 2.0) or 0.0)),
            base=float(entry.get("base", 0.0) or 0.0),
            opacity={str(key): float(value) for key, value in opacity.items()},
            mobile=bool(entry.get("mobile", False)),
        )

    def _save(self, items: list[Occluder]) -> None:
        self._cache = None
        self._board.set(PATH, [item.to_dict() for item in items])

    def _replace(self, occluder_id: str, item: Occluder) -> Occluder:
        self._save([entry if entry.occluder_id != occluder_id else item for entry in self.all()])
        return item

    def place(
        self,
        occluder_id: str,
        x: float,
        y: float,
        radius: float = 1.0,
        height: float = 2.0,
        base: float = 0.0,
        opacity: dict[str, float] | None = None,
        mobile: bool = False,
    ) -> Occluder:
        items = [entry for entry in self.all() if entry.occluder_id != occluder_id]
        occluder = Occluder(
            occluder_id=occluder_id,
            x=float(x),
            y=float(y),
            radius=max(0.0, float(radius)),
            height=max(0.0, float(height)),
            base=float(base),
            opacity=dict(opacity or DEFAULT_OPACITY),
            mobile=mobile,
        )
        self._save([*items, occluder])
        return occluder

    def move(self, occluder_id: str, x: float, y: float) -> Occluder:
        current = self.get(occluder_id)
        return self._replace(
            occluder_id,
            Occluder(
                occluder_id=current.occluder_id,
                x=float(x),
                y=float(y),
                radius=current.radius,
                height=current.height,
                base=current.base,
                opacity=dict(current.opacity),
                mobile=current.mobile,
            ),
        )

    def shade(self, occluder_id: str, medium: str, value: float) -> Occluder:
        current = self.get(occluder_id)
        opacity = dict(current.opacity)
        opacity[medium] = max(0.0, min(1.0, float(value)))
        return self._replace(
            occluder_id,
            Occluder(
                occluder_id=current.occluder_id,
                x=current.x,
                y=current.y,
                radius=current.radius,
                height=current.height,
                base=current.base,
                opacity=opacity,
                mobile=current.mobile,
            ),
        )

    def remove(self, occluder_id: str) -> None:
        self._save([item for item in self.all() if item.occluder_id != occluder_id])

    @staticmethod
    def _covers(
        occluder: Occluder,
        first: tuple[float, float],
        second: tuple[float, float],
        first_z: float,
        second_z: float,
        medium: str,
    ) -> bool:
        parameter, distance = _closest(first[0], first[1], second[0], second[1], occluder.x, occluder.y)
        if distance > occluder.radius or not 0.0 < parameter < 1.0:
            return False
        if medium != "sight":
            return True
        height = first_z + (second_z - first_z) * parameter
        return height < occluder.base + occluder.height

    def attenuation(
        self,
        first: tuple[float, float],
        second: tuple[float, float],
        first_z: float,
        second_z: float,
        medium: str,
    ) -> float:
        """信号穿过两点连线后的剩余强度，范围零到一。"""
        remaining = 1.0
        for occluder in self.all():
            if occluder.opacity_for(medium) <= 0.0:
                continue
            if not self._covers(occluder, first, second, first_z, second_z, medium):
                continue
            remaining *= 1.0 - occluder.opacity_for(medium)
            if remaining <= 0.0:
                return 0.0
        return remaining

    def blockers(
        self,
        first: tuple[float, float],
        second: tuple[float, float],
        first_z: float,
        second_z: float,
        medium: str,
    ) -> tuple[str, ...]:
        """与两点连线相交并对该介质有不透明度的遮蔽体编号。"""
        return tuple(
            occluder.occluder_id
            for occluder in self.all()
            if occluder.opacity_for(medium) > 0.0 and self._covers(occluder, first, second, first_z, second_z, medium)
        )
