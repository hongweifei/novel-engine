from __future__ import annotations

from novel_engine.core.models import WorldEvent
from novel_engine.orchestration.engine import Engine


def test_events_keep_high_importance(engine: Engine) -> None:
    engine.bundle.world.event_settings["max_world_events"] = 3
    for index, importance in enumerate([10, 20, 30, 90]):
        engine._world.broadcast(
            WorldEvent(
                event_id=f"e{index}",
                type="npc_action",
                source="heijiake",
                location="第三码头",
                tick=index,
                content=str(index),
                importance=importance,
            )
        )
    events = engine.blackboard.get("world_events", [])
    assert len(events) == 3
    assert any(item.get("importance") == 90 for item in events)
    assert not any(item.get("importance") == 10 for item in events)


def test_known_events_keep_high_importance(engine: Engine) -> None:
    engine.bundle.world.event_settings["max_known_events"] = 2
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    for index, importance in enumerate([10, 20, 90]):
        engine._world.broadcast(
            WorldEvent(
                event_id=f"k{index}",
                type="npc_action",
                source="heijiake",
                location="第三码头",
                tick=index,
                content=str(index),
                importance=importance,
            )
        )
    engine._world.tick(1)
    known = engine.blackboard.get("characters.lao_zhou.known.events", [])
    assert len(known) <= 2
    assert any(item.get("importance") == 90 for item in known)
