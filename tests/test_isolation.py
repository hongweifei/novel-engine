from __future__ import annotations

from novel_engine.core.models import ActionResult
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.resolver import PlannedTurn


def _turn(character_id: str, action_id: str, priority: int) -> PlannedTurn:
    return PlannedTurn(
        character_id=character_id,
        priority=priority,
        action=ActionResult(action_id, character_id, category="action"),
        plan=None,
        arbitration=None,
        scene={},
    )


def _patch(engine: Engine, writer) -> None:
    engine._simulation._apply_npc = lambda turn, protagonist: writer(engine, turn) or True


def test_isolation_keeps_independent_writes(engine: Engine) -> None:
    def writer(engine: Engine, turn: PlannedTurn) -> None:
        engine.blackboard.set(f"flags.{turn.character_id}", turn.action.action_id)

    _patch(engine, writer)
    turns = [_turn("a", "strike", 1), _turn("b", "guard", 2)]
    assert engine._simulation._apply_group(turns, "lin_mo") == 2
    assert engine.blackboard.flag("a") == "strike"
    assert engine.blackboard.flag("b") == "guard"
    assert engine._simulation._isolated == 2


def test_isolation_lets_higher_priority_win(engine: Engine) -> None:
    def writer(engine: Engine, turn: PlannedTurn) -> None:
        engine.blackboard.set("flags.winner", turn.character_id)

    _patch(engine, writer)
    turns = [_turn("low", "strike", 1), _turn("high", "guard", 9)]
    engine._simulation._apply_group(turns, "lin_mo")
    assert engine.blackboard.flag("winner") == "high"


def test_isolation_applies_interrupted_first(engine: Engine) -> None:
    def writer(engine: Engine, turn: PlannedTurn) -> None:
        engine.blackboard.set(f"flags.{turn.character_id}", True)

    _patch(engine, writer)
    interrupted = _turn("blocked", "strike", 5)
    interrupted.interrupted = True
    active = _turn("free", "guard", 5)
    other = _turn("other", "guard", 5)
    engine._simulation._apply_group([interrupted, active, other], "lin_mo")
    assert engine.blackboard.flag("blocked")
    assert engine.blackboard.flag("free")
    assert engine.blackboard.flag("other")
    assert engine._simulation._isolated == 2


def test_isolation_can_be_disabled(engine: Engine) -> None:
    def writer(engine: Engine, turn: PlannedTurn) -> None:
        engine.blackboard.set(f"flags.{turn.character_id}", True)

    engine._simulation._tuning.isolate = False
    _patch(engine, writer)
    engine._simulation._apply_group([_turn("a", "strike", 1), _turn("b", "guard", 2)], "lin_mo")
    assert engine.blackboard.flag("a")
    assert engine.blackboard.flag("b")
    assert engine._simulation._isolated == 0
