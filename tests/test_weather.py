from __future__ import annotations

from novel_engine.config.schemas import WeatherConfig, WeatherStateConfig
from novel_engine.orchestration.engine import Engine


def _configure(engine: Engine) -> None:
    engine.bundle.world.weather = WeatherConfig(
        enabled=True,
        start="clear",
        transition=1.0,
        states=[
            WeatherStateConfig(id="clear", label="晴", sight=1.0, sound=1.0, scent=1.0, movement=1.0),
            WeatherStateConfig(id="fog", label="雾", sight=0.2, sound=0.6, scent=0.3, movement=1.5),
        ],
    )


def test_weather_changes_state(engine: Engine) -> None:
    from novel_engine.core.rng import Rng
    from novel_engine.world.weather import WeatherSystem

    _configure(engine)
    WeatherSystem(engine.bundle, engine.blackboard, Rng(1)).tick(1)
    assert engine.blackboard.get("weather.state") == "fog"


def test_weather_reduces_perception(engine: Engine) -> None:
    _configure(engine)
    engine.blackboard.set("weather.state", "fog")
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine.blackboard.set("in_game_time.phase", "昼")
    assert engine._perception.ranges("lao_zhou")["sight"] == 0


def test_weather_increases_movement(engine: Engine) -> None:
    _configure(engine)
    engine.blackboard.set("weather.state", "fog")
    engine.blackboard.set("characters.lin_mo.current.location", "第三码头")
    assert engine._world.map.move("lin_mo", "废弃仓库") == 3
