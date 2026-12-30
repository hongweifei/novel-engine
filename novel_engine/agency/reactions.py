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
    "direct_confidence": 1.0,
    "indirect_confidence": 0.6,
    "intent_urgency": 12.0,
    "intent_relation": -3.0,
}

LOCATED_EVENTS = {"npc_action", "action_visible", "npc_dialogue", "death"}


class ReactionSystem:
    def __init__(
        self,
        bundle: Any,
        blackboard: Any,
        goals: Any,
        relations: Any,
        perception: Any = None,
        factions: Any = None,
        beliefs: Any = None,
        intents: Any = None,
    ) -> None:
        self._bundle = bundle
        self._board = blackboard
        self._goals = goals
        self._relations = relations
        self._perception = perception
        self._factions = factions
        self._beliefs = beliefs
        self._intents = intents
        self._settings = {
            **DEFAULTS,
            **dict(bundle.world.reaction_settings or {}),
            **dict(bundle.world.belief_settings or {}),
        }

    def scan(self, character_id: str) -> int:
        protagonist = self._bundle.meta.protagonist
        if self._perception is not None:
            events = self._perception.observe(character_id)
        else:
            events = self._board.get(f"characters.{character_id}.known.events", []) or []
        changed = 0
        for event in events:
            self._observe(character_id, event)
            self._infer(character_id, event)
            if self._apply(character_id, protagonist, event):
                changed += 1
        return changed

    def _infer(self, character_id: str, event: dict[str, Any]) -> None:
        if self._intents is None:
            return
        source = str(event.get("source", ""))
        if not source or source == character_id:
            return
        for intent in self._intents.infer(character_id, source, event):
            if not intent.hostile or not intent.fresh:
                continue
            self._relations.adjust(
                source,
                character_id,
                float(self._settings["intent_relation"]),
                self._board.sim_tick(),
                intent.label,
            )
            self._boost(character_id, float(self._settings["intent_urgency"]))

    def _observe(self, character_id: str, event: dict[str, Any]) -> None:
        if self._beliefs is None or event.get("type") not in LOCATED_EVENTS:
            return
        source = str(event.get("source", ""))
        location = str(event.get("location", ""))
        if not source or not location:
            return
        direct = location == self._board.location(character_id)
        confidence = float(self._settings["direct_confidence"] if direct else self._settings["indirect_confidence"])
        self._beliefs.hold(character_id, f"location:{source}", location, confidence, source=character_id)
        if event.get("type") == "death":
            self._beliefs.hold(character_id, f"dead:{source}", True, confidence, source=character_id)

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
