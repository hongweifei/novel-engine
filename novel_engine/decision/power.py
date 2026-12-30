"""力量体系。引擎不内置具体体系，只通过统一接口查询能力与进阶。"""

from __future__ import annotations

from typing import Any, Protocol

from novel_engine.core.blackboard import Blackboard


class PowerSystem(Protocol):
    def get_power_level(self, character_id: str) -> float: ...

    def add_progress(self, character_id: str, target: str, amount: float) -> None: ...

    def check_advancement(self, character_id: str) -> list[str]: ...

    def get_abilities(self, character_id: str) -> list[str]: ...


class NonePower:
    def get_power_level(self, character_id: str) -> float:
        return 0.0

    def add_progress(self, character_id: str, target: str, amount: float) -> None:
        return None

    def check_advancement(self, character_id: str) -> list[str]:
        return []

    def get_abilities(self, character_id: str) -> list[str]:
        return []


class LevelBasedPower:
    def __init__(self, blackboard: Blackboard, levels: list[dict[str, Any]]) -> None:
        self._blackboard = blackboard
        self._levels = levels

    def get_power_level(self, character_id: str) -> float:
        if self._blackboard.get("flags.power_sealed", False):
            return 0.0
        return float(self._blackboard.get(f"characters.{character_id}.persistent.level", 1) or 1)

    def add_progress(self, character_id: str, target: str, amount: float) -> None:
        current = float(self._blackboard.get(f"characters.{character_id}.persistent.exp", 0) or 0)
        self._blackboard.set(f"characters.{character_id}.persistent.exp", current + amount)

    def check_advancement(self, character_id: str) -> list[str]:
        chapter = int(self._blackboard.get("current_chapter", 1) or 1)
        if int(self._blackboard.get("power.last_advance_chapter", 0) or 0) == chapter:
            return []
        exp = float(self._blackboard.get(f"characters.{character_id}.persistent.exp", 0) or 0)
        level = int(self._blackboard.get(f"characters.{character_id}.persistent.level", 1) or 1)
        next_level = level + 1
        if next_level > len(self._levels):
            return []
        required = float(self._levels[next_level - 1].get("exp_required", 0) or 0)
        if exp < required:
            return []
        self._blackboard.set(f"characters.{character_id}.persistent.level", next_level)
        self._blackboard.set("power.last_advance_chapter", chapter)
        return [str(self._levels[next_level - 1].get("name", f"level_{next_level}"))]

    def get_abilities(self, character_id: str) -> list[str]:
        if self._blackboard.get("flags.power_sealed", False):
            return []
        return list(self._blackboard.get(f"characters.{character_id}.persistent.abilities", []) or [])


class SkillBasedPower:
    def __init__(self, blackboard: Blackboard, skills: dict[str, Any], threshold: float = 100.0) -> None:
        self._blackboard = blackboard
        self._skills = skills
        self._threshold = threshold

    def get_power_level(self, character_id: str) -> float:
        if self._blackboard.get("flags.power_sealed", False):
            return 0.0
        skills = self._blackboard.get(f"characters.{character_id}.persistent.skills", {}) or {}
        if not skills:
            return 0.0
        return sum(float(value) for value in skills.values()) / len(skills)

    def add_progress(self, character_id: str, target: str, amount: float) -> None:
        skills = dict(self._blackboard.get(f"characters.{character_id}.persistent.skills", {}) or {})
        skills[target] = skills.get(target, 0.0) + amount
        self._blackboard.set(f"characters.{character_id}.persistent.skills", skills)

    def check_advancement(self, character_id: str) -> list[str]:
        skills = self._blackboard.get(f"characters.{character_id}.persistent.skills", {}) or {}
        return [name for name, value in skills.items() if float(value) >= self._threshold]

    def get_abilities(self, character_id: str) -> list[str]:
        if self._blackboard.get("flags.power_sealed", False):
            return []
        return list(self._blackboard.get(f"characters.{character_id}.persistent.abilities", []) or [])


def create_power_system(
    blackboard: Blackboard,
    config: dict[str, Any],
    skill_threshold: float = 100.0,
) -> PowerSystem:
    system_type = config.get("type", "none")
    options = config.get("config", {})
    if system_type == "level_based":
        return LevelBasedPower(blackboard, options.get("levels", []))
    if system_type == "skill_based":
        return SkillBasedPower(blackboard, options.get("skills", {}), skill_threshold)
    return NonePower()
