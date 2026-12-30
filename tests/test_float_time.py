from __future__ import annotations

from novel_engine.core.blackboard import Blackboard
from novel_engine.core.models import WorldEvent
from novel_engine.orchestration.engine import Engine
from novel_engine.world.time import WorldTime


def test_blackboard_tick_is_float() -> None:
    board = Blackboard()
    board.set("sim_tick", 1.5)
    assert board.sim_tick() == 1.5


def test_time_advance_accepts_fraction(engine: Engine) -> None:
    time = WorldTime(engine.bundle, engine.blackboard)
    before = time.tick
    assert time.advance(0.5) == before + 0.5


def test_engine_tick_accepts_fraction(engine: Engine) -> None:
    before = engine.blackboard.sim_tick()
    engine._simulation.tick(1.5)
    assert engine.blackboard.sim_tick() == before + 1.5


def test_event_tick_is_float(engine: Engine) -> None:
    event = WorldEvent(
        event_id="float",
        type="npc_action",
        source="a",
        location="第三码头",
        tick=1.5,
        content="x",
    )
    engine._world.broadcast(event)
    events = engine.blackboard.get("world_events", [])
    assert events[-1]["tick"] == 1.5


def test_time_game_tick_keeps_int_day_hour(engine: Engine) -> None:
    engine.blackboard.set("sim_tick", 3.5)
    value = engine._world.time.to_game_time()
    assert value["day"] == 1
    assert value["hour"] == 3
    assert value["tick"] == 3.5


def test_fractional_movement(engine: Engine) -> None:
    from novel_engine.config.schemas import WeatherConfig, WeatherStateConfig

    engine.bundle.world.weather = WeatherConfig(
        enabled=True,
        start="rain",
        transition=0.0,
        states=[WeatherStateConfig(id="rain", label="雨", movement=1.5)],
    )
    engine.blackboard.set("characters.lin_mo.current.location", "第三码头")
    cost = engine._world.map.move("lin_mo", "废弃仓库")
    assert cost == 3.0
    engine._world.map.tick(1.5)
    assert engine.blackboard.location("lin_mo") == "第三码头"
    engine._world.map.tick(1.5)
    assert engine.blackboard.location("lin_mo") == "废弃仓库"
