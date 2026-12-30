"""事件反应：非玩家角色根据已知事件调整关系与目标紧迫度。"""

from __future__ import annotations

from typing import Any

from novel_engine.core.action_categories import is_hostile

DEFAULTS = {
    "hostile_delta": -8.0,
    "hostile_urgency": 15.0,
    "death_delta": -15.0,
    "death_urgency": 20.0,
    "faction_hostile_delta": -5.0,
}


class ReactionSystem:
    def __init__(
        self,
        bundle: Any,
        blackboard: Any,
        goals: Any,
        relations: Any,
        perception: Any = None,
        factions: Any = None,
    ) -> None:
        self._bundle = bundle
        self._board = blackboard
        self._goals = goals
        self._relations = relations
        self._perception = perception
        self._factions = factions
        self._settings = {**DEFAULTS, **dict(bundle.world.reaction_settings or {})}

    def scan(self, character_id: str) -> int:
        protagonist = self._bundle.meta.protagonist
        if self._perception is not None:
            events = self._perception.observe(character_id)
        else:
            events = self._board.get(f"characters.{character_id}.known.events", []) or []
        changed = 0
        for event in events:
            if self._apply(character_id, protagonist, event):
                changed += 1
        return changed

    def _apply(self, character_id: str, protagonist: str, event: dict[str, Any]) -> bool:
        source = str(event.get("source", ""))
        if not source or source == character_id:
            return False
        data = event.get("data", {}) or {}
        target = str(data.get("target", ""))
        category = str(data.get("category", ""))
        tick = self._board.sim_tick()
        if target == character_id and is_hostile(category):
            self._relations.adjust(
                source,
                character_id,
                float(self._settings["hostile_delta"]),
                tick,
                str(event.get("type", "")),
            )
            faction = self._factions.faction_of(character_id) if self._factions is not None else ""
            if faction:
                self._factions.adjust_reputation(
                    faction,
                    source,
                    float(self._settings["faction_hostile_delta"]),
                    category,
                )
            self._boost(character_id, float(self._settings["hostile_urgency"]))
            return True
        if event.get("type") == "death" and source == protagonist and character_id != protagonist:
            self._relations.adjust(
                character_id,
                protagonist,
                float(self._settings["death_delta"]),
                tick,
                "death",
            )
            self._boost(character_id, float(self._settings["death_urgency"]))
            return True
        return False

    def _boost(self, character_id: str, amount: float) -> None:
        character = self._bundle.character(character_id)
        if not character.goals:
            return
        goal = character.goals[0]
        self._goals.adjust_urgency(goal.id, amount, character_id)
