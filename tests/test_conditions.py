from __future__ import annotations

from novel_engine.core.blackboard import Blackboard
from novel_engine.core.conditions import ConditionContext, evaluate


class StubGoals:
    def get_field(self, goal_id: str, field_name: str):
        return {"goal_a": {"state": "dominant"}}.get(goal_id, {}).get(field_name)


class StubNeeds:
    def get_field(self, need_id: str, field_name: str):
        return {"need_a": {"value": 12}}.get(need_id, {}).get(field_name)


class StubMemory:
    def get_field(self, memory_id: str, field_name: str):
        return {"mem_a": {"triggered": True}}.get(memory_id, {}).get(field_name)


class StubNarrative:
    def get_arc_field(self, field_name: str):
        return {"phase": "climax"}.get(field_name)


def _context() -> ConditionContext:
    board = Blackboard(
        {
            "scene": {"ally_in_danger": True, "has_clue": False},
            "flags": {"knows_dock": True},
            "characters": {"lin_mo": {"current": {"hp": 20}}},
        }
    )
    return ConditionContext(
        blackboard=board,
        character_id="lin_mo",
        scene=board.scene(),
        goals=StubGoals(),
        needs=StubNeeds(),
        memory=StubMemory(),
        narrative=StubNarrative(),
    )


def test_structured_conditions() -> None:
    context = _context()
    assert evaluate({"path": "scene.ally_in_danger", "op": "==", "value": True}, context)
    assert evaluate({"path": "characters.lin_mo.current.hp", "op": "<", "value": 30}, context)
    assert evaluate(
        {
            "all": [
                {"path": "scene.ally_in_danger", "op": "==", "value": True},
                {"path": "flags.knows_dock", "op": "==", "value": True},
            ]
        },
        context,
    )
    assert evaluate(
        {
            "any": [
                {"path": "scene.has_clue", "op": "==", "value": True},
                {"path": "flags.knows_dock", "op": "==", "value": True},
            ]
        },
        context,
    )


def test_reserved_prefixes() -> None:
    context = _context()
    assert evaluate({"path": "goal.goal_a.state", "op": "==", "value": "dominant"}, context)
    assert evaluate({"path": "need.need_a.value", "op": "<", "value": 20}, context)
    assert evaluate({"path": "memory.mem_a.triggered", "op": "==", "value": True}, context)
    assert evaluate({"path": "arc.current.phase", "op": "==", "value": "climax"}, context)


def test_string_conditions() -> None:
    context = _context()
    assert evaluate("scene.ally_in_danger == true", context)
    assert evaluate("characters.lin_mo.current.hp < 30 and flags.knows_dock == true", context)
