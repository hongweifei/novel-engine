"""一致性校验器：只检查可形式化的矛盾。"""

from __future__ import annotations

import re

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.locations import location_type
from novel_engine.core.models import ActionResult, Goal, Scene, ValidationResult
from novel_engine.tuning.schemas import TuningConfig

POSSESSION_MARKERS = ("拿着", "握着", "掏出", "拔出", "举起", "放下", "用了", "带走")


class ConsistencyChecker:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard, tuning: TuningConfig | None = None) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._low_hp = (tuning or TuningConfig()).consistency.low_hp

    def validate(
        self,
        text: str,
        character_id: str,
        action: ActionResult,
        constraints: list[Goal] | None = None,
    ) -> ValidationResult:
        warnings: list[str] = []
        errors: list[str] = []
        current = self._blackboard.current(character_id)
        hp = int(current.get("hp", 100) or 0)
        if hp <= self._low_hp and "伤口" not in text:
            text = f"{text}他压住伤口，呼吸比之前更浅。"
            warnings.append("low_hp_detail")
        masked = self._mask_locations(text)
        items = {str(item) for item in current.get("items", []) or []}
        protagonist_name = self._bundle.character(character_id).name
        for sentence in re.split(r"[。！？\n]", masked):
            if protagonist_name not in sentence or not any(marker in sentence for marker in POSSESSION_MARKERS):
                continue
            for character in self._bundle.characters.values():
                for item in character.current.get("items", []) or []:
                    if item in items or item not in sentence:
                        continue
                    owners = [
                        owner
                        for owner in self._bundle.characters.values()
                        if item in (owner.current.get("items", []) or [])
                    ]
                    if not any(owner.name in sentence for owner in owners):
                        warnings.append(f"item_mismatch:{item}")
        for goal in constraints or []:
            if action.category in goal.taboo:
                errors.append(f"goal_taboo:{goal.id}:{action.category}")
        for character in self._bundle.characters.values():
            if character.id == character_id:
                continue
            if self._blackboard.is_dead(character.id) and character.name in text:
                errors.append(f"dead_character_present:{character.id}")
        return ValidationResult(text=text, warnings=warnings, errors=errors)

    def _mask_locations(self, text: str) -> str:
        masked = text
        for location in self._bundle.world.world_map.locations:
            if location in masked:
                masked = masked.replace(location, "#" * len(location))
        return masked

    def _mask_location_phrases(self, text: str) -> str:
        locations = list(self._bundle.world.world_map.locations)
        masked = text
        for phrase in self._phrases():
            if any(location in phrase for location in locations) and phrase in masked:
                masked = masked.replace(phrase, "#" * len(phrase))
        return masked

    def _phrases(self) -> list[str]:
        phrases: set[str] = set()
        for values in self._bundle.lexicon.values():
            if isinstance(values, list):
                phrases.update(str(value) for value in values if isinstance(value, str))
        for character in self._bundle.characters.values():
            phrases.update(str(item) for item in character.current.get("items", []) or [])
        return sorted(phrases, key=len, reverse=True)

    def validate_scene(
        self,
        text: str,
        scene: Scene,
        actions: list[ActionResult],
        constraints: list[Goal] | None = None,
    ) -> ValidationResult:
        warnings: list[str] = []
        errors: list[str] = []
        protagonist = scene.protagonist
        protagonist_name = self._bundle.character(protagonist).name
        current = self._blackboard.current(protagonist)
        owned_items = {str(item) for item in current.get("items", []) or []}
        if int(current.get("hp", 100) or 0) <= self._low_hp and "伤口" not in text:
            text = f"{text}他压住伤口，呼吸比之前更浅。"
            warnings.append("low_hp_detail")

        involved = {action.character_id for action in actions}
        involved.update(str(action.target_id) for action in actions if action.target_id)
        for character in self._bundle.characters.values():
            if character.id == protagonist:
                continue
            if character.id not in involved and self._blackboard.is_dead(character.id) and character.name in text:
                errors.append(f"dead_character_present:{character.id}")

        masked_items = self._mask_locations(text)
        for sentence in re.split(r"[。！？\n]", masked_items):
            if protagonist_name not in sentence or not any(marker in sentence for marker in POSSESSION_MARKERS):
                continue
            for character in self._bundle.characters.values():
                for item in character.current.get("items", []) or []:
                    if item not in owned_items and item in sentence:
                        owners = [
                            owner
                            for owner in self._bundle.characters.values()
                            if item in (owner.current.get("items", []) or [])
                        ]
                        if not any(owner.name in sentence for owner in owners):
                            warnings.append(f"item_mismatch:{item}")

        masked = self._mask_location_phrases(text)
        allowed_locations = {scene.location, self._blackboard.location(protagonist)}
        for action in actions:
            destination = action.params.get("destination")
            if destination:
                allowed_locations.add(str(destination))
        for known_location in self._bundle.world.world_map.locations:
            if known_location not in allowed_locations and known_location in masked:
                warnings.append(f"location_mismatch:{known_location}")
        current_type = location_type(self._bundle, self._blackboard, scene.location)
        current_props = set(self._bundle.lexicon.get(f"place_props:{current_type}", []) or [])
        for known_location in self._bundle.world.world_map.locations:
            if known_location in allowed_locations:
                continue
            location_type_value = location_type(self._bundle, self._blackboard, known_location)
            for prop in self._bundle.lexicon.get(f"place_props:{location_type_value}", []) or []:
                if prop in current_props:
                    continue
                if prop in text:
                    warnings.append(f"prop_mismatch:{prop}")

        for goal in constraints or []:
            for action in actions:
                if action.category in goal.taboo:
                    errors.append(f"goal_taboo:{goal.id}:{action.category}")
        return ValidationResult(text=text, warnings=warnings, errors=errors)
