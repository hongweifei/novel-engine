from __future__ import annotations

from novel_engine.core.locations import location_type
from novel_engine.core.models import WorldEvent
from novel_engine.orchestration.engine import Engine


def test_location_type_reads_instance_map(engine: Engine) -> None:
    board = engine.blackboard
    assert board is not None
    board.set("instance.locations", {"急诊大厅": {"type": "hospital"}})
    assert location_type(engine.bundle, board, "急诊大厅") == "hospital"
    assert location_type(engine.bundle, board, "第三码头") == "dock"
    assert location_type(engine.bundle, board, "不存在的地方") == "unknown"


def test_map_distance_and_move(engine: Engine) -> None:
    world = engine._world
    assert world.map.distance("老周修车铺", "第三码头") == 3
    world.move("lin_mo", "第三码头")
    world.tick(3)
    assert engine.blackboard.get("characters.lin_mo.current.location") == "第三码头"


def test_event_delivery(engine: Engine) -> None:
    world = engine._world
    event = WorldEvent(
        event_id="ev_test",
        type="action_visible",
        source="lin_mo",
        location="老周修车铺",
        tick=0,
        content="林墨在修车铺拔枪",
    )
    world.broadcast(event)
    world.tick(1)
    events = engine.blackboard.get("characters.lao_zhou.known.events", [])
    assert any(item["event_id"] == "ev_test" for item in events)


def test_rumor_spread(engine: Engine) -> None:
    world = engine._world
    world.rumors.add_rumor("第三码头发生了激烈战斗", {"location": "第三码头", "tick": 0}, reliability=1.0)
    world.rumors.spread(1)
    rumors = engine.blackboard.get("rumors", [])
    assert rumors
    assert len(rumors[0]["current_reach"]) >= 1


def test_schedule(engine: Engine) -> None:
    schedule = engine._world.schedule_action("lao_zhou", 5)
    assert schedule is not None
    assert schedule["action"] == "repair"
