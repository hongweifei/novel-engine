from __future__ import annotations

from novel_engine.core.models import ActionResult, WorldEvent
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.resolver import PlannedTurn


def _event(event_id: str = "pending", location: str = "第三码头") -> WorldEvent:
    return WorldEvent(
        event_id=event_id,
        type="npc_action",
        source="a",
        location=location,
        tick=0,
        content="x",
    )


def _turn(character_id: str) -> PlannedTurn:
    return PlannedTurn(
        character_id=character_id,
        priority=1,
        action=ActionResult("act", character_id, category="action"),
        plan=None,
        arbitration=None,
        scene={},
    )


def test_pending_is_stored_on_blackboard(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine._world.broadcast(_event())
    pending = engine.blackboard.get("events.pending", [])
    assert pending
    assert pending[0]["character"] == "lao_zhou"


def test_pending_survives_snapshot_restore(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine._world.broadcast(_event())
    snapshot = engine.blackboard.snapshot()
    engine.blackboard.replace({})
    engine.blackboard.replace(snapshot)
    engine._world.tick(1)
    known = engine.blackboard.get("characters.lao_zhou.known.events", [])
    assert any(item.get("content") == "x" for item in known)


def test_capture_does_not_touch_pending(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    before = engine.blackboard.get("events.pending", [])
    engine._world.events.begin_capture()
    engine._world.broadcast(_event())
    engine._world.events.end_capture()
    assert engine.blackboard.get("events.pending", []) == before


def test_rebuild_keeps_pending(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine._world.broadcast(_event())
    before = engine.blackboard.get("events.pending", [])
    engine._simulation._rebuild()
    assert engine.blackboard.get("events.pending", []) == before


def test_capture_replay_rebuilds_pending(engine: Engine) -> None:
    for character in ("lin_mo", "lao_zhou"):
        engine.blackboard.set(f"characters.{character}.current.location", "第三码头")

    def writer(engine: Engine, turn: PlannedTurn) -> None:
        engine._world.broadcast(_event(event_id=f"e-{turn.character_id}"))

    engine._simulation._apply_npc = lambda turn, protagonist: writer(engine, turn) or True
    engine._simulation._apply_group([_turn("a"), _turn("b")], "lin_mo")
    pending = engine.blackboard.get("events.pending", [])
    ids = {item["event"]["event_id"] for item in pending}
    assert {"e-a", "e-b"} <= ids
