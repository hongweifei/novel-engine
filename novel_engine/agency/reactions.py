"""事件反应：非玩家角色根据已知事件调整关系与目标紧迫度。"""

from __future__ import annotations

from typing import Any

HOSTILE_EVENTS = {"combat", "fire_weapon", "verbal_confrontation", "death"}


class ReactionSystem:
    def __init__(
        self,
        bundle: Any,
        blackboard: Any,
        goals: Any,
        relations: Any,
        perception: Any = None,
    ) -> None:
        self._bundle = bundle
        self._board = blackboard
        self._goals = goals
        self._relations = relations
        self._perception = perception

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
        action_id = str(data.get("action", ""))
        changed = False
        if target == character_id and event.get("type") in HOSTILE_EVENTS:
            self._relations.adjust(
                source,
                character_id,
                -8,
                self._board.sim_tick(),
                str(event.get("type", "")),
            )
            self._boost(character_id, 15)
            changed = True
        if source == protagonist and character_id != protagonist and event.get("type") == "death":
            self._relations.adjust(
                character_id,
                protagonist,
                -15,
                self._board.sim_tick(),
                "death",
            )
            self._boost(character_id, 20)
            changed = True
        if action_id == "bribe" and target == character_id:
            self._relations.adjust(source, character_id, 6, self._board.sim_tick(), "bribe")
            changed = True
        return changed

    def _boost(self, character_id: str, amount: float) -> None:
        character = self._bundle.character(character_id)
        if not character.goals:
            return
        goal = character.goals[0]
        self._goals.adjust_urgency(goal.id, amount, character_id)
