"""需求系统：衰减、满足、阈值与强制分支。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.models import Need
from novel_engine.errors import NeedError


class NeedSystem:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard, goals: Any = None) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._goals = goals

    def tick(self, character_id: str, ticks: int) -> None:
        character = self._bundle.character(character_id)
        for config in character.needs:
            current = float(
                self._blackboard.get(f"characters.{character_id}.needs.{config.id}.value", config.value) or 0
            )
            decay = float((config.decay or {}).get("per_tick", 0) or 0)
            value = current - decay * ticks
            if config.consumes:
                stored = dict(self._blackboard.get(f"characters.{character_id}.persistent.resources", {}) or {})
                for resource_id, amount in config.consumes.items():
                    held = float(stored.get(resource_id, 0.0) or 0.0)
                    required = float(amount) * ticks
                    if held >= required:
                        stored[resource_id] = held - required
                    else:
                        stored[resource_id] = 0.0
                        value -= 10.0 * ticks
                self._blackboard.set(f"characters.{character_id}.persistent.resources", stored)
            value = max(0.0, min(100.0, value))
            self._blackboard.set(f"characters.{character_id}.needs.{config.id}.value", round(value, 2))
            urgent = float((config.threshold or {}).get("urgent", 30))
            critical = float((config.threshold or {}).get("critical", 15))
            urgent_applied = bool(
                self._blackboard.get(f"characters.{character_id}.needs.{config.id}.urgent_applied", False)
            )
            critical_applied = bool(
                self._blackboard.get(f"characters.{character_id}.needs.{config.id}.critical_applied", False)
            )
            if value <= critical:
                if not critical_applied:
                    branch = (config.on_critical or {}).get("force_branch")
                    if branch:
                        self._blackboard.set(f"characters.{character_id}.needs.{config.id}.forced_branch", branch)
                    self._blackboard.set(f"characters.{character_id}.needs.{config.id}.critical_applied", True)
            elif value <= urgent:
                if not urgent_applied:
                    boost_goal = (config.on_urgent or {}).get("boost_goal")
                    if boost_goal and self._goals:
                        self._goals.adjust_urgency(
                            boost_goal,
                            float((config.on_urgent or {}).get("urgency_delta", 0) or 0),
                            character_id,
                        )
                    self._blackboard.set(f"characters.{character_id}.needs.{config.id}.urgent_applied", True)
            else:
                self._blackboard.set(f"characters.{character_id}.needs.{config.id}.urgent_applied", False)
                self._blackboard.set(f"characters.{character_id}.needs.{config.id}.critical_applied", False)

    def satisfy(self, character_id: str, action_category: str) -> None:
        character = self._bundle.character(character_id)
        for config in character.needs:
            if action_category not in config.satisfy:
                continue
            current = float(
                self._blackboard.get(f"characters.{character_id}.needs.{config.id}.value", config.value) or 0
            )
            amount = float((config.on_urgent or {}).get("satisfy_amount", 15) or 15)
            self._blackboard.set(
                f"characters.{character_id}.needs.{config.id}.value",
                round(max(0.0, min(100.0, current + amount)), 2),
            )

    def get_urgent_needs(self, character_id: str) -> list[Need]:
        character = self._bundle.character(character_id)
        result: list[Need] = []
        for config in character.needs:
            value = float(self._blackboard.get(f"characters.{character_id}.needs.{config.id}.value", config.value) or 0)
            urgent = float((config.threshold or {}).get("urgent", 30))
            if value <= urgent:
                result.append(
                    Need(
                        id=config.id,
                        owner=config.owner or character_id,
                        kind=config.kind,
                        value=value,
                        decay=config.decay,
                        satisfy=config.satisfy,
                        threshold=config.threshold,
                        on_urgent=config.on_urgent,
                        on_critical=config.on_critical,
                    )
                )
        return result

    def get_forced_branches(self, character_id: str) -> list[str]:
        character = self._bundle.character(character_id)
        branches: list[str] = []
        for config in character.needs:
            value = float(self._blackboard.get(f"characters.{character_id}.needs.{config.id}.value", config.value) or 0)
            critical = float((config.threshold or {}).get("critical", 15))
            if value <= critical:
                branch = (config.on_critical or {}).get("force_branch")
                if branch:
                    branches.append(str(branch))
        return branches

    def adjust(self, character_id: str, need_id: str, delta: float) -> None:
        character = self._bundle.character(character_id)
        config = next((item for item in character.needs if item.id == need_id), None)
        if config is None:
            raise NeedError(f"需求不存在：{need_id}")
        current = float(self._blackboard.get(f"characters.{character_id}.needs.{need_id}.value", config.value) or 0)
        self._blackboard.set(
            f"characters.{character_id}.needs.{need_id}.value",
            round(max(0.0, min(100.0, current + delta)), 2),
        )

    def has(self, character_id: str, need_id: str) -> bool:
        if character_id not in self._bundle.characters:
            return False
        character = self._bundle.character(character_id)
        return any(config.id == need_id for config in character.needs)

    def is_urgent(self, character_id: str, need_id: str) -> bool:
        character = self._bundle.character(character_id)
        config = next((item for item in character.needs if item.id == need_id), None)
        if config is None:
            return False
        value = float(self._blackboard.get(f"characters.{character_id}.needs.{need_id}.value", config.value) or 0)
        return value <= float((config.threshold or {}).get("urgent", 30))

    def get_field(self, need_id: str, field_name: str) -> Any:
        owner = self._find_owner(need_id)
        if owner is None:
            return None
        return self._blackboard.get(f"characters.{owner}.needs.{need_id}.{field_name}")

    def _find_owner(self, need_id: str) -> str | None:
        for character in self._bundle.characters.values():
            if any(need.id == need_id for need in character.needs):
                return character.id
        return None
