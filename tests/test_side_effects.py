from __future__ import annotations

from novel_engine.core.models import ActionResult, WorldEvent
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.resolver import PlannedTurn


def _turn(character_id: str) -> PlannedTurn:
    return PlannedTurn(
        character_id=character_id,
        priority=1,
        action=ActionResult("act", character_id, category="action"),
        plan=None,
        arbitration=None,
        scene={},
    )


def _event(event_id: str = "isolated") -> WorldEvent:
    return WorldEvent(
        event_id=event_id,
        type="npc_action",
        source="a",
        location="第三码头",
        tick=0,
        content="x",
    )


def test_capture_holds_broadcast(engine: Engine) -> None:
    engine._world.events.begin_capture()
    engine._world.broadcast(_event())
    assert not any(item.get("event_id") == "isolated" for item in engine.blackboard.get("world_events", []))
    captured = engine._world.events.end_capture()
    assert [item.event_id for item in captured] == ["isolated"]


def test_capture_skips_rumor(engine: Engine) -> None:
    before = len(engine.blackboard.get("rumors", []))
    engine._world.events.begin_capture()
    engine._world.broadcast(_event("death-event"))
    engine._world.events.end_capture()
    assert len(engine.blackboard.get("rumors", [])) == before


def test_isolation_replays_side_effects_once(engine: Engine) -> None:
    emitted: list[tuple[str, dict]] = []
    engine._context.emit = lambda event_type, data: emitted.append((event_type, data))

    def writer(engine: Engine, turn: PlannedTurn) -> None:
        engine._world.broadcast(_event())
        engine._context.emit("npc.action", {"character": turn.character_id})

    engine._simulation._apply_npc = lambda turn, protagonist: writer(engine, turn) or True
    turns = [_turn("a"), _turn("b")]
    engine._simulation._apply_group(turns, "lin_mo")
    events = [item for item in engine.blackboard.get("world_events", []) if item.get("event_id") == "isolated"]
    assert len(events) == 1
    assert len(emitted) == 2
    assert engine._simulation._side_effects == 3
