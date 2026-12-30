from __future__ import annotations

from novel_engine.core.models import WorldEvent
from novel_engine.orchestration.engine import Engine


def _event(event_id: str, causes: list[str]) -> WorldEvent:
    return WorldEvent(
        event_id=event_id,
        type="npc_action",
        source="heijiake",
        location="第三码头",
        tick=0,
        content=event_id,
        causes=causes,
    )


def test_chain_follows_causes(engine: Engine) -> None:
    engine._world.broadcast(_event("root", []))
    engine._world.broadcast(_event("child", ["root"]))
    engine._world.broadcast(_event("grandchild", ["child"]))
    chain = engine._world.events.chain("grandchild")
    assert [item["event_id"] for item in chain] == ["grandchild", "child", "root"]


def test_chain_handles_missing_cause(engine: Engine) -> None:
    engine._world.broadcast(_event("orphan", ["missing"]))
    chain = engine._world.events.chain("orphan")
    assert [item["event_id"] for item in chain] == ["orphan"]
