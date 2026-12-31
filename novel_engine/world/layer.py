"""世界层门面：地图、时间、事件、日程与传闻。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.conditions import ConditionContext
from novel_engine.core.models import WorldEvent
from novel_engine.core.rng import Rng
from novel_engine.world.economy import EconomySystem
from novel_engine.world.events import EventBus
from novel_engine.world.factions import FactionSystem
from novel_engine.world.map import WorldMap
from novel_engine.world.occlusion import DEFAULT_EXTENT, Opening
from novel_engine.world.resources import ResourceSystem
from novel_engine.world.rumors import RumorSystem
from novel_engine.world.schedules import ScheduleSystem
from novel_engine.world.time import WorldTime
from novel_engine.world.weather import WeatherSystem

DEFAULT_COVER_HIDE_ABOVE = 0.8


class WorldLayer:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard, rng: Rng | None = None) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._rng = rng or Rng()
        self.map = WorldMap(bundle, blackboard)
        self.time = WorldTime(bundle, blackboard)
        self.events = EventBus(bundle, blackboard, self.map)
        self.schedules = ScheduleSystem(bundle, blackboard)
        self.rumors = RumorSystem(bundle, blackboard, self.map, self._rng)
        self.factions = FactionSystem(bundle, blackboard)
        self.resources = ResourceSystem(bundle, blackboard)
        self.economy = EconomySystem(bundle, blackboard, seed=bundle.meta.seed)
        self.weather = WeatherSystem(bundle, blackboard, self._rng)

    def tick(self, ticks: int, blackboard: Blackboard | None = None) -> list[WorldEvent]:
        board = blackboard or self._blackboard
        self.time.advance(ticks)
        self._expire_occluders()
        self.weather.tick(ticks)
        self.map.tick(ticks)
        self.economy.tick(ticks)
        delivered = self.events.tick(ticks)
        self.rumors.spread(self.time.tick)
        self._run_schedules(board)
        self.check_deaths(board)
        return delivered

    def broadcast(self, event: WorldEvent) -> None:
        if self.events.capturing:
            self.events.broadcast(event)
            return
        self.events.broadcast(event)
        if event.type in {"action_visible", "state_change", "death"}:
            self.rumors.add_rumor(
                event.content,
                {"location": event.location, "tick": event.tick},
                reliability=0.9,
            )

    def move(self, character_id: str, target_location: str) -> float:
        return self.map.move(character_id, target_location)

    def get_present_characters(self, location: str) -> list[str]:
        return self.map.get_present_characters(location)

    def close(self) -> None:
        """注销全部子系统监听，供热加载替换系统时调用。"""
        self.map.close()
        self.events.close()
        self.time.close()
        self.rumors.close()
        self.schedules.close()
        self.factions.close()
        self.resources.close()
        self.economy.close()
        self.weather.close()

    def rebuild(self) -> None:
        """按当前配置重建全部派生缓存，供隔离推演前后调用。"""
        self.map.reload()
        self.events.reload()
        self.time.reload()
        self.rumors.reload()
        self.schedules.reload()
        self.factions.reload()
        self.resources.reload()
        self.economy.reload()
        self.weather.reload()

    def block_path(self, start: str, target: str) -> None:
        self.map.block(start, target)

    def open_path(self, start: str, target: str) -> None:
        self.map.open(start, target)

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
        self.map.place_occluder(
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
            lifetime,
            path,
            speed,
            loop,
            openings,
        )

    def move_occluder(self, occluder_id: str, x: float, y: float) -> None:
        self.map.move_occluder(occluder_id, x, y)

    def drift_occluder(
        self,
        occluder_id: str,
        path: tuple[tuple[float, float], ...],
        speed: float = 1.0,
        loop: bool = False,
    ) -> None:
        self.map.drift_occluder(occluder_id, path, speed, loop)

    def shade_occluder(self, occluder_id: str, medium: str, value: float) -> None:
        self.map.shade_occluder(occluder_id, medium, value)

    def remove_occluder(self, occluder_id: str) -> None:
        self.map.remove_occluder(occluder_id)

    def attenuation(self, start: str, target: str, medium: str) -> float:
        return self.map.attenuation(start, target, medium)

    def cover(self, observer: str, target: str) -> float:
        """目标轮廓被遮蔽的比例。"""
        return self.map.cover(observer, target)

    def hide_above(self) -> float:
        """覆盖率超过该值时，敌对行动按不可见处理。"""
        config = self._bundle.world.perception or {}
        return float(config.get("cover_hide_above", DEFAULT_COVER_HIDE_ABOVE))

    def _expire_occluders(self) -> None:
        """移除到期的遮蔽体，并广播它们的消失。"""
        tick = self.time.tick
        for occluder_id, label, location in self.map.occlusion.advance(tick):
            self.broadcast(
                WorldEvent(
                    event_id=f"occluder_gone_{int(tick)}_{occluder_id}",
                    type="occluder_gone",
                    source=occluder_id,
                    location=location,
                    tick=tick,
                    content=f"{label or occluder_id}消失了",
                )
            )

    def schedule_action(
        self, character_id: str, tick: int, context: ConditionContext | None = None
    ) -> dict[str, Any] | None:
        return self.schedules.schedule_action(character_id, tick, context)

    def spread_rumors(self, tick: int) -> None:
        self.rumors.spread(tick)

    def resolve_item_conflict(self, item_id: str, claimants: list[str]) -> str:
        def priority(character_id: str) -> tuple[int, int]:
            character = self._bundle.characters.get(character_id)
            if character is None:
                return 1, 0
            role_priority = 0 if character.role == "protagonist" else 1
            return role_priority, -character.tier

        return min(claimants, key=priority)

    def handle_death(self, character_id: str, blackboard: Blackboard | None = None) -> None:
        board = blackboard or self._blackboard
        board.set(f"characters.{character_id}.current.hp", 0)
        board.set(f"characters.{character_id}.current.dead", True)
        character = self._bundle.characters.get(character_id)
        if character is None:
            return
        inheritance = (character.model_extra or {}).get("inheritance", {})
        items = list(board.get(f"characters.{character_id}.current.items", []) or [])
        for item, heir in inheritance.items():
            if item in items and heir:
                heir_items = list(board.get(f"characters.{heir}.current.items", []) or [])
                heir_items.append(item)
                board.set(f"characters.{heir}.current.items", heir_items)
                items.remove(item)
        board.set(f"characters.{character_id}.current.items", items)
        location = str(board.get(f"characters.{character_id}.current.location", ""))
        self.broadcast(
            WorldEvent(
                event_id=f"death_{self.time.tick}_{character_id}",
                type="death",
                source=character_id,
                location=location,
                tick=self.time.tick,
                content=f"{character.name}死了",
            )
        )

    def check_deaths(self, blackboard: Blackboard | None = None) -> list[str]:
        board = blackboard or self._blackboard
        dead: list[str] = []
        for character_id in board.character_ids():
            if character_id not in self._bundle.characters or board.is_dead(character_id):
                continue
            hp = board.get(f"characters.{character_id}.current.hp", None)
            if hp is not None and float(hp) <= 0:
                self.handle_death(character_id, board)
                dead.append(character_id)
        return dead

    def get_simulation_frequency(self, character_id: str) -> int:
        config = self._bundle.world.simulation_frequency
        if character_id not in self._bundle.characters:
            return config.far
        protagonist = self._bundle.meta.protagonist
        start = str(self._blackboard.get(f"characters.{protagonist}.current.location", ""))
        target = str(self._blackboard.get(f"characters.{character_id}.current.location", ""))
        distance = self.map.distance(start, target)
        if distance <= config.near_distance:
            return config.near
        if distance <= config.mid_distance:
            return config.mid
        return config.far

    def _run_schedules(self, board: Blackboard) -> None:
        tick = self.time.tick
        for character_id in board.character_ids():
            if character_id not in self._bundle.characters:
                continue
            character = self._bundle.character(character_id)
            if character.tier < 2:
                continue
            schedule = self.schedules.schedule_action(character_id, tick)
            if not schedule:
                continue
            location = schedule.get("location")
            if location and board.get(f"characters.{character_id}.current.location") != location:
                self.map.move(character_id, location)
