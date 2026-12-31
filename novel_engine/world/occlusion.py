"""空间遮蔽：按几何求交计算视线、声音与气味的剩余强度，并随时间推进位置与存在。"""

from __future__ import annotations

import bisect
import math
from dataclasses import dataclass, field, replace
from itertools import accumulate
from typing import Any

from novel_engine.core.blackboard import Blackboard
from novel_engine.core.listeners import ListenerScope
from novel_engine.errors import BlackboardError

MEDIUMS = ("sight", "sound", "scent")
DEFAULT_OPACITY = {"sight": 1.0, "sound": 0.25, "scent": 0.15}
PATH = "world.occluders"
DEFAULT_EXTENT = 1.0


@dataclass(frozen=True)
class CoverProfile:
    """目标轮廓尺寸，用于换算遮蔽比例。"""

    height: float = 1.8
    width: float = 0.6


Rect = tuple[float, float, float, float]
"""方位角与高度构成的矩形，依次是方位下界、方位上界、高度下界、高度上界。"""


def _clip(rect: Rect, base: Rect) -> Rect | None:
    """矩形与基准矩形的交集。"""
    low = max(rect[0], base[0])
    high = min(rect[1], base[1])
    bottom = max(rect[2], base[2])
    top = min(rect[3], base[3])
    if high <= low or top <= bottom:
        return None
    return (low, high, bottom, top)


def _subtract(rect: Rect, hole: Rect) -> list[Rect]:
    """从矩形中挖去开孔，最多得到四块。"""
    piece = _clip(hole, rect)
    if piece is None:
        return [rect]
    low, high, bottom, top = piece
    result: list[Rect] = []
    if rect[0] < low:
        result.append((rect[0], low, rect[2], rect[3]))
    if high < rect[1]:
        result.append((high, rect[1], rect[2], rect[3]))
    if rect[2] < bottom:
        result.append((low, high, rect[2], bottom))
    if top < rect[3]:
        result.append((low, high, top, rect[3]))
    return result


def _weighted_area(pieces: list[tuple[Rect, float]], base: Rect) -> float:
    """按不透明度加权求覆盖面积。重叠处按透射率相乘，与物理叠放一致。"""
    clipped: list[tuple[Rect, float]] = []
    for rect, opacity in pieces:
        piece = _clip(rect, base)
        if piece is not None and opacity > 0.0:
            clipped.append((piece, min(1.0, max(0.0, opacity))))
    if not clipped:
        return 0.0
    bearings = sorted({value for rect, _ in clipped for value in rect[:2]})
    total = 0.0
    for index in range(len(bearings) - 1):
        left, right = bearings[index], bearings[index + 1]
        if right <= left:
            continue
        covering = [(rect, opacity) for rect, opacity in clipped if rect[0] <= left and rect[1] >= right]
        if not covering:
            continue
        heights = sorted({value for rect, _ in covering for value in rect[2:]})
        for row in range(len(heights) - 1):
            low, high = heights[row], heights[row + 1]
            if high <= low:
                continue
            passing = 1.0
            for rect, opacity in covering:
                if rect[2] <= low and rect[3] >= high:
                    passing *= 1.0 - opacity
            total += (right - left) * (high - low) * (1.0 - passing)
    return total


def _union(base: tuple[float, float], spans: list[tuple[float, float]]) -> float:
    """把若干区间裁到基准区间内，取并集的总长度。"""
    clipped: list[tuple[float, float]] = []
    for low, high in spans:
        start = max(low, base[0])
        end = min(high, base[1])
        if end > start:
            clipped.append((start, end))
    if not clipped:
        return 0.0
    clipped.sort()
    total = 0.0
    start, end = clipped[0]
    for low, high in clipped[1:]:
        if low <= end:
            end = max(end, high)
            continue
        total += end - start
        start, end = low, high
    return total + end - start


COVER_EPSILON = 1e-9


def _snap(coverage: float) -> float:
    """把浮点噪声吸附到端点，避免刚好完全遮蔽时判成部分遮蔽。"""
    if coverage <= COVER_EPSILON:
        return 0.0
    if coverage >= 1.0 - COVER_EPSILON:
        return 1.0
    return coverage


@dataclass(frozen=True)
class Drift:
    path: tuple[tuple[float, float], ...]
    speed: float = 1.0
    loop: bool = False

    def position(self, elapsed: float) -> tuple[float, float]:
        """按经过的刻数求路径上的位置。位置只由经过的刻数决定，因此时间跳跃的分块方式不影响结果。"""
        if not self.path:
            raise BlackboardError("漂移路径不能为空")
        lengths = [
            math.hypot(second[0] - first[0], second[1] - first[1]) for first, second in zip(self.path, self.path[1:])
        ]
        ends = list(accumulate(lengths))
        total = ends[-1] if ends else 0.0
        if total <= 0.0 or self.speed <= 0.0:
            return self.path[0]
        travelled = elapsed * self.speed
        if self.loop:
            travelled %= total
        index = min(bisect.bisect_left(ends, travelled), len(ends) - 1)
        offset = 0.0 if index == 0 else ends[index - 1]
        length = lengths[index]
        ratio = min(1.0, max(0.0, (travelled - offset) / length)) if length > 0.0 else 0.0
        first = self.path[index]
        second = self.path[index + 1]
        return (first[0] + (second[0] - first[0]) * ratio, first[1] + (second[1] - first[1]) * ratio)

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": [[x, y] for x, y in self.path],
            "speed": self.speed,
            "loop": self.loop,
        }

    @staticmethod
    def from_dict(value: Any) -> Drift | None:
        if value is None:
            return None
        if not isinstance(value, dict):
            raise BlackboardError(f"漂移必须是对象：{value!r}")
        raw = value.get("path") or []
        path = tuple((float(point[0]), float(point[1])) for point in raw)
        if not path:
            raise BlackboardError("漂移路径不能为空")
        return Drift(path=path, speed=float(value.get("speed", 1.0) or 0.0), loop=bool(value.get("loop", False)))


@dataclass(frozen=True)
class Opening:
    """遮蔽体上的可穿透开孔：门、窗、栅栏缝隙。"""

    width: float
    offset: float = 0.0
    bottom: float = 0.0
    height: float = 2.0

    def __post_init__(self) -> None:
        if self.width <= 0.0 or self.height <= 0.0:
            raise BlackboardError("开孔的宽与高必须大于零")

    def to_dict(self) -> dict[str, Any]:
        return {
            "width": self.width,
            "offset": self.offset,
            "bottom": self.bottom,
            "height": self.height,
        }

    @staticmethod
    def from_dict(value: Any) -> Opening:
        if not isinstance(value, dict):
            raise BlackboardError(f"开孔必须是对象：{value!r}")
        width = float(value.get("width", 1.0) or 0.0)
        height = float(value.get("height", 2.0) or 0.0)
        return Opening(
            width=width,
            offset=float(value.get("offset", 0.0) or 0.0),
            bottom=float(value.get("bottom", 0.0) or 0.0),
            height=height,
        )


@dataclass(frozen=True)
class Occluder:
    occluder_id: str
    x: float
    y: float
    length: float
    width: float
    height: float
    base: float
    orientation: float = 0.0
    opacity: dict[str, float] = field(default_factory=dict)
    mobile: bool = False
    label: str = ""
    location: str = ""
    born: float = 0.0
    lifetime: float | None = None
    drift: Drift | None = None
    openings: tuple[Opening, ...] = ()

    def opacity_for(self, medium: str) -> float:
        return max(0.0, min(1.0, float(self.opacity.get(medium, DEFAULT_OPACITY.get(medium, 0.0)))))

    def expired(self, tick: float) -> bool:
        return self.lifetime is not None and tick - self.born >= self.lifetime

    def at(self, tick: float) -> Occluder:
        """指定时刻的位置。漂移遮蔽体的位置只由刻数决定。"""
        if self.drift is None:
            return self
        x, y = self.drift.position(max(0.0, tick - self.born))
        return replace(self, x=x, y=y)

    def to_dict(self) -> dict[str, Any]:
        data = {
            "occluder_id": self.occluder_id,
            "x": self.x,
            "y": self.y,
            "length": self.length,
            "width": self.width,
            "height": self.height,
            "orientation": self.orientation,
            "base": self.base,
            "opacity": dict(self.opacity),
            "mobile": self.mobile,
            "label": self.label,
            "location": self.location,
            "born": self.born,
        }
        if self.lifetime is not None:
            data["lifetime"] = self.lifetime
        if self.drift is not None:
            data["drift"] = self.drift.to_dict()
        if self.openings:
            data["openings"] = [item.to_dict() for item in self.openings]
        return data


def _axes(occluder: Occluder) -> tuple[float, float, float, float]:
    """朝向轴与横向轴的单位向量。朝向角以正北为零度，顺时针增加。"""
    angle = math.radians(occluder.orientation)
    along_x, along_y = math.sin(angle), math.cos(angle)
    across_x, across_y = math.cos(angle), -math.sin(angle)
    return along_x, along_y, across_x, across_y


def _local(occluder: Occluder, point: tuple[float, float]) -> tuple[float, float]:
    """把世界坐标换到遮蔽体的局部坐标，返回横向与沿朝向的分量。"""
    delta_x = point[0] - occluder.x
    delta_y = point[1] - occluder.y
    along_x, along_y, across_x, across_y = _axes(occluder)
    across = delta_x * across_x + delta_y * across_y
    along = delta_x * along_x + delta_y * along_y
    return across, along


def _corner(occluder: Occluder, across: float, along: float) -> tuple[float, float]:
    along_x, along_y, across_x, across_y = _axes(occluder)
    return (
        occluder.x + across * across_x + along * along_x,
        occluder.y + across * across_y + along * along_y,
    )


def _inside(value: float, half: float) -> bool:
    return abs(value) <= half


def _contains(occluder: Occluder, point: tuple[float, float]) -> bool:
    across, along = _local(occluder, point)
    return _inside(across, occluder.width * 0.5) and _inside(along, occluder.length * 0.5)


def _surface(occluder: Occluder, point: tuple[float, float]) -> float:
    """观察者到矩形表面的距离。"""
    across, along = _local(occluder, point)
    across = max(-occluder.width * 0.5, min(across, occluder.width * 0.5))
    along = max(-occluder.length * 0.5, min(along, occluder.length * 0.5))
    nearest = _corner(occluder, across, along)
    return math.hypot(nearest[0] - point[0], nearest[1] - point[1])


def _crossing(
    occluder: Occluder, first: tuple[float, float], second: tuple[float, float]
) -> tuple[float, float] | None:
    """线段穿过旋转矩形的参数区间。任一端点位于矩形内部时返回空。"""
    half_width = occluder.width * 0.5
    half_length = occluder.length * 0.5
    local_first = _local(occluder, first)
    local_second = _local(occluder, second)
    if _inside(local_first[0], half_width) and _inside(local_first[1], half_length):
        return None
    if _inside(local_second[0], half_width) and _inside(local_second[1], half_length):
        return None
    spans: list[tuple[float, float]] = []
    for start, end, half in (
        (local_first[0], local_second[0], half_width),
        (local_first[1], local_second[1], half_length),
    ):
        direction = end - start
        if direction == 0.0:
            if abs(start) > half:
                return None
            spans.append((0.0, 1.0))
            continue
        near = (-half - start) / direction
        far = (half - start) / direction
        spans.append((near, far) if near <= far else (far, near))
    entry = max(span[0] for span in spans)
    leave = min(span[1] for span in spans)
    if entry > leave or leave <= 0.0 or entry >= 1.0:
        return None
    return max(entry, 0.0), min(leave, 1.0)


def _span(
    occluder: Occluder,
    first: tuple[float, float],
    reference: float,
    along_low: float | None = None,
    along_high: float | None = None,
) -> tuple[float, float]:
    """遮蔽体相对观察者的角跨度，按目标的方位角展开，避免跨过正负三百六十度。"""
    low = -occluder.length * 0.5 if along_low is None else along_low
    high = occluder.length * 0.5 if along_high is None else along_high
    bearings: list[float] = []
    for across in (-occluder.width * 0.5, occluder.width * 0.5):
        for along in (low, high):
            delta = _corner(occluder, across, along)
            bearing = math.atan2(delta[0] - first[0], delta[1] - first[1])
            while bearing - reference > math.pi:
                bearing -= math.tau
            while reference - bearing > math.pi:
                bearing += math.tau
            bearings.append(bearing)
    return min(bearings), max(bearings)


def _area(rect: Rect) -> float:
    return max(0.0, rect[1] - rect[0]) * max(0.0, rect[3] - rect[2])


def _extent(value: Any, occluder_id: str) -> float:
    """长宽必须为正，零或负数的遮蔽体没有意义。"""
    try:
        number = float(value if value is not None else DEFAULT_EXTENT)
    except (TypeError, ValueError):
        raise BlackboardError(f"遮蔽体 {occluder_id} 的长宽必须是数字") from None
    if number <= 0.0:
        raise BlackboardError(f"遮蔽体 {occluder_id} 的长宽必须大于零")
    return number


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

    def raw(self) -> tuple[Occluder, ...]:
        """声明的遮蔽体状态，包含已经到期的条目。"""
        if self._cache is None:
            raw = self._board.get(PATH)
            entries = raw if isinstance(raw, list) else [item.model_dump() for item in self._bundle.world.occluders]
            self._cache = {item.occluder_id: item for item in (self._parse(entry) for entry in entries)}
        return tuple(self._cache.values())

    def all(self, tick: float | None = None) -> tuple[Occluder, ...]:
        """指定时刻存在的遮蔽体，位置已按漂移推进。"""
        moment = self._board.sim_tick() if tick is None else float(tick)
        return tuple(item.at(moment) for item in self.raw() if not item.expired(moment))

    def get(self, occluder_id: str, tick: float | None = None) -> Occluder:
        moment = self._board.sim_tick() if tick is None else float(tick)
        for item in self.all(moment):
            if item.occluder_id == occluder_id:
                return item
        raise BlackboardError(f"遮蔽体不存在：{occluder_id}")

    def advance(self, tick: float) -> tuple[tuple[str, str, str], ...]:
        """移除到期的遮蔽体，返回编号、可读名称与所在地点。"""
        moment = float(tick)
        gone = [(item.occluder_id, item.label, item.location) for item in self.raw() if item.expired(moment)]
        if gone:
            self._save([item for item in self.raw() if not item.expired(moment)])
        return tuple(gone)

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
        lifetime = entry.get("lifetime")
        return Occluder(
            occluder_id=occluder_id,
            x=float(entry.get("x", 0.0) or 0.0),
            y=float(entry.get("y", 0.0) or 0.0),
            length=_extent(entry.get("length"), occluder_id),
            width=_extent(entry.get("width"), occluder_id),
            orientation=float(entry.get("orientation", 0.0) or 0.0),
            height=max(0.0, float(entry.get("height", 2.0) or 0.0)),
            base=float(entry.get("base", 0.0) or 0.0),
            opacity={str(key): float(value) for key, value in opacity.items()},
            mobile=bool(entry.get("mobile", False)),
            label=str(entry.get("label", "")),
            location=str(entry.get("location", "")),
            born=float(entry.get("born", 0.0) or 0.0),
            lifetime=None if lifetime is None else max(0.0, float(lifetime)),
            drift=Drift.from_dict(entry.get("drift")),
            openings=tuple(Opening.from_dict(item) for item in entry.get("openings") or []),
        )

    def _save(self, items: list[Occluder]) -> None:
        self._cache = None
        self._board.set(PATH, [item.to_dict() for item in items])

    def _replace(self, occluder_id: str, item: Occluder) -> Occluder:
        self._save([entry if entry.occluder_id != occluder_id else item for entry in self.raw()])
        return item

    def place(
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
        born: float | None = None,
        lifetime: float | None = None,
        path: tuple[tuple[float, float], ...] | None = None,
        speed: float = 1.0,
        loop: bool = False,
        openings: tuple[Opening, ...] = (),
    ) -> Occluder:
        items = [entry for entry in self.raw() if entry.occluder_id != occluder_id]
        occluder = Occluder(
            occluder_id=occluder_id,
            x=float(x),
            y=float(y),
            length=_extent(length, occluder_id),
            width=_extent(width, occluder_id),
            orientation=float(orientation),
            height=max(0.0, float(height)),
            base=float(base),
            opacity=dict(opacity or DEFAULT_OPACITY),
            mobile=mobile,
            label=label,
            location=location,
            born=self._board.sim_tick() if born is None else float(born),
            lifetime=None if lifetime is None else max(0.0, float(lifetime)),
            drift=None
            if path is None
            else Drift(tuple((float(a), float(b)) for a, b in path), float(speed), bool(loop)),
            openings=openings,
        )
        self._save([*items, occluder])
        return occluder

    def move(self, occluder_id: str, x: float, y: float) -> Occluder:
        current = self._raw_get(occluder_id)
        return self._replace(
            occluder_id,
            replace(current, x=float(x), y=float(y), drift=None),
        )

    def drift_path(
        self,
        occluder_id: str,
        path: tuple[tuple[float, float], ...],
        speed: float = 1.0,
        loop: bool = False,
    ) -> Occluder:
        current = self._raw_get(occluder_id)
        drift = Drift(tuple((float(a), float(b)) for a, b in path), float(speed), bool(loop))
        return self._replace(occluder_id, replace(current, drift=drift, x=drift.path[0][0], y=drift.path[0][1]))

    def shade(self, occluder_id: str, medium: str, value: float) -> Occluder:
        current = self._raw_get(occluder_id)
        opacity = dict(current.opacity)
        opacity[medium] = max(0.0, min(1.0, float(value)))
        return self._replace(occluder_id, replace(current, opacity=opacity))

    def remove(self, occluder_id: str) -> None:
        self._save([item for item in self.raw() if item.occluder_id != occluder_id])

    def _raw_get(self, occluder_id: str) -> Occluder:
        for item in self.raw():
            if item.occluder_id == occluder_id:
                return item
        raise BlackboardError(f"遮蔽体不存在：{occluder_id}")

    @staticmethod
    def _through(
        occluder: Occluder,
        first: tuple[float, float],
        second: tuple[float, float],
        first_z: float,
        second_z: float,
        crossing: tuple[float, float],
    ) -> bool:
        """射线在进入点是否穿过某个开孔。"""
        if not occluder.openings:
            return False
        entry = crossing[0]
        point = (first[0] + (second[0] - first[0]) * entry, first[1] + (second[1] - first[1]) * entry)
        _, along = _local(occluder, point)
        height = first_z + (second_z - first_z) * entry - occluder.base
        return any(
            abs(along - opening.offset) <= opening.width * 0.5
            and opening.bottom <= height <= opening.bottom + opening.height
            for opening in occluder.openings
        )

    @staticmethod
    def _pieces(
        occluder: Occluder,
        first: tuple[float, float],
        bearing: float,
        gap: float,
        first_z: float,
    ) -> list[tuple[Rect, float]]:
        """遮蔽体在目标轮廓上的投影，按开孔挖去，返回矩形与不透明度。"""
        low, high = _span(occluder, first, bearing)
        bottom = math.atan((occluder.base - first_z) / gap)
        top = math.atan((occluder.base + occluder.height - first_z) / gap)
        rects: list[Rect] = [(low, high, bottom, top)]
        for opening in occluder.openings:
            hole_low, hole_high = _span(
                occluder,
                first,
                bearing,
                opening.offset - opening.width * 0.5,
                opening.offset + opening.width * 0.5,
            )
            hole = (
                hole_low,
                hole_high,
                math.atan((occluder.base + opening.bottom - first_z) / gap),
                math.atan((occluder.base + opening.bottom + opening.height - first_z) / gap),
            )
            rects = [piece for rect in rects for piece in _subtract(rect, hole)]
        return [(rect, occluder.opacity_for("sight")) for rect in rects if _area(rect) > 0.0]

    @classmethod
    def _covers(
        cls,
        occluder: Occluder,
        first: tuple[float, float],
        second: tuple[float, float],
        first_z: float,
        second_z: float,
        medium: str,
    ) -> bool:
        crossing = _crossing(occluder, first, second)
        if crossing is None:
            return False
        if medium != "sight":
            return True
        if cls._through(occluder, first, second, first_z, second_z, crossing):
            return False
        height = first_z + (second_z - first_z) * crossing[0]
        return height < occluder.base + occluder.height

    def attenuation(
        self,
        first: tuple[float, float],
        second: tuple[float, float],
        first_z: float,
        second_z: float,
        medium: str,
        tick: float | None = None,
    ) -> float:
        """信号穿过两点连线后的剩余强度，范围零到一。"""
        remaining = 1.0
        for occluder in self.all(tick):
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
        tick: float | None = None,
    ) -> tuple[str, ...]:
        """与两点连线相交并对该介质有不透明度的遮蔽体编号。"""
        return tuple(
            occluder.occluder_id
            for occluder in self.all(tick)
            if occluder.opacity_for(medium) > 0.0 and self._covers(occluder, first, second, first_z, second_z, medium)
        )

    def cover(
        self,
        first: tuple[float, float],
        second: tuple[float, float],
        first_z: float,
        second_z: float,
        profile: CoverProfile | None = None,
        tick: float | None = None,
    ) -> float:
        """目标轮廓被遮蔽的比例，范围零到一。

        目标按身高与肩宽张成角矩形。每个遮蔽体按朝向与长宽张成角矩形，按不透明度加权；
        开孔从遮蔽体轮廓中挖去；重叠处按透射率相乘。加权面积占目标轮廓面积的比例即为覆盖率。
        """
        body = profile or CoverProfile()
        delta_x = second[0] - first[0]
        delta_y = second[1] - first[1]
        distance = math.hypot(delta_x, delta_y)
        if distance <= 0.0:
            return 0.0
        bearing = math.atan2(delta_x, delta_y)
        half_width = math.atan((body.width * 0.5) / distance)
        width_span = half_width * 2.0
        height_top = math.atan((second_z - first_z) / distance)
        height_bottom = math.atan((second_z - body.height - first_z) / distance)
        height_span = height_top - height_bottom
        if width_span <= 0.0 or height_span <= 0.0:
            return 0.0
        base = (
            bearing - half_width,
            bearing + half_width,
            height_bottom,
            height_top,
        )
        pieces: list[tuple[Rect, float]] = []
        for occluder in self.all(tick):
            if occluder.opacity_for("sight") <= 0.0:
                continue
            if _contains(occluder, first) or _contains(occluder, second):
                continue
            gap = _surface(occluder, first)
            if gap <= 0.0 or gap >= distance:
                continue
            pieces.extend(self._pieces(occluder, first, bearing, gap, first_z))
        if not pieces:
            return 0.0
        return _snap(_weighted_area(pieces, base) / (width_span * height_span))
