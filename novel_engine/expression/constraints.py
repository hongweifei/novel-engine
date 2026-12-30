"""渲染后约束修订：把时间、地点、物件与姓名改回场景事实。"""

from __future__ import annotations

import re
from typing import Any

from novel_engine.state.clock import SceneClock
from novel_engine.state.names import NameRegistry
from novel_engine.state.props import PropLedger

PHASE_SYNONYMS: dict[str, dict[str, str]] = {
    "早": {
        "夜": "晨",
        "昼": "晨",
        "晚": "晨",
        "月光": "晨光",
        "灯光": "晨光",
        "更声": "鸟声",
        "更鼓": "鸟声",
    },
    "昼": {
        "夜": "日",
        "早": "日",
        "晚": "日",
        "月光": "日光",
        "灯光": "日光",
        "更声": "钟声",
        "更鼓": "钟声",
    },
    "晚": {
        "夜": "暮",
        "早": "暮",
        "昼": "暮",
        "月光": "暮色",
        "灯光": "暮色",
    },
    "夜": {
        "早": "夜",
        "昼": "灯",
        "晚": "夜",
        "日光": "灯光",
        "日影": "灯影",
        "晨光": "灯光",
    },
}


class ConstraintRepairer:
    def __init__(
        self,
        bundle: Any,
        names: NameRegistry,
        clock: SceneClock,
        props: PropLedger,
    ) -> None:
        self._bundle = bundle
        self._names = names
        self._clock = clock
        self._props = props

    def repair(self, text: str, scene: Any, actions: list[Any]) -> tuple[str, list[str]]:
        repairs: list[str] = []
        text, name_conflicts = self._names.repair(text, scene.protagonist)
        repairs.extend(f"name:{item.token}->{item.canonical}" for item in name_conflicts)
        text, time_repairs = self._repair_time(text, scene)
        repairs.extend(time_repairs)
        text, location_repairs = self._repair_locations(text, scene)
        repairs.extend(location_repairs)
        text, prop_repairs = self._repair_props(text, scene)
        repairs.extend(prop_repairs)
        text, item_repairs = self._repair_items(text, scene)
        repairs.extend(item_repairs)
        return text, repairs

    def _repair_time(self, text: str, scene: Any) -> tuple[str, list[str]]:
        scene_time = self._clock.now()
        conflicts = self._clock.validate(text, scene_time)
        if not conflicts:
            return text, []
        synonyms = PHASE_SYNONYMS.get(scene_time.phase, {})
        repaired = text
        repairs: list[str] = []
        for conflict in conflicts:
            replacement = (
                synonyms.get(conflict.token)
                or {
                    "早": "晨",
                    "昼": "日",
                    "晚": "暮",
                    "夜": "夜",
                }[scene_time.phase]
            )
            repaired = repaired.replace(conflict.token, replacement)
            repairs.append(f"time:{conflict.token}->{replacement}")
        return repaired, repairs

    def _repair_locations(self, text: str, scene: Any) -> tuple[str, list[str]]:
        repaired = text
        repairs: list[str] = []
        protected = self._protected_phrases()
        for location in self._bundle.world.world_map.locations:
            if location == scene.location or location not in repaired:
                continue
            if any(location in phrase and phrase in repaired for phrase in protected):
                continue
            repaired = repaired.replace(location, scene.location)
            repairs.append(f"location:{location}->{scene.location}")
        return repaired, repairs

    def _repair_props(self, text: str, scene: Any) -> tuple[str, list[str]]:
        current_type = self._location_type(scene.location)
        current_props = self._bundle.lexicon.get(f"place_props:{current_type}", []) or []
        replacement = str(current_props[0]) if current_props else "物件"
        repaired = text
        repairs: list[str] = []
        for location in self._bundle.world.world_map.locations:
            if location == scene.location:
                continue
            location_type = self._location_type(location)
            for prop in self._bundle.lexicon.get(f"place_props:{location_type}", []) or []:
                if prop in current_props or prop not in repaired:
                    continue
                repaired = repaired.replace(str(prop), replacement)
                repairs.append(f"prop:{prop}->{replacement}")
        return repaired, repairs

    def _repair_items(self, text: str, scene: Any) -> tuple[str, list[str]]:
        owner_items = set(self._props.snapshot_items(scene.protagonist))
        markers = ("拿着", "握着", "掏出", "拔出", "收进", "收下")
        sentences = re.split(r"([。！？\n])", text)
        repairs: list[str] = []
        result: list[str] = []
        for part in sentences:
            if not part or part in {"。", "！", "？", "\n"}:
                result.append(part)
                continue
            if not any(marker in part for marker in markers):
                result.append(part)
                continue
            for character in self._bundle.characters.values():
                for item in character.current.get("items", []) or []:
                    item = str(item)
                    if item in owner_items or item not in part:
                        continue
                    part = part.replace(item, "旧物")
                    repairs.append(f"item:{item}->旧物")
            result.append(part)
        return "".join(result), repairs

    def _protected_phrases(self) -> list[str]:
        phrases: set[str] = set()
        for values in self._bundle.lexicon.values():
            if isinstance(values, list):
                phrases.update(str(value) for value in values if isinstance(value, str))
        for character in self._bundle.characters.values():
            phrases.update(str(item) for item in character.current.get("items", []) or [])
        return sorted(phrases, key=len, reverse=True)

    def _location_type(self, location: str) -> str:
        item = self._bundle.world.world_map.locations.get(location)
        return item.type if item else "default"
