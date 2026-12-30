from __future__ import annotations

from novel_engine.config.schemas import EconomyConfig, ProductionConfig
from novel_engine.orchestration.engine import Engine
from novel_engine.world.economy import EconomySystem


def _system(engine: Engine) -> EconomySystem:
    engine.bundle.world.economy = EconomyConfig(
        enabled=True,
        currency="credits",
        prices={"ore": 1.0, "bar": 5.0},
        stock_locations=["熔炉"],
        production=[ProductionConfig(id="smelt", location="熔炉", inputs={"ore": 2}, outputs={"bar": 1}, ticks=1)],
    )
    return EconomySystem(engine.bundle, engine.blackboard, seed=1)


def test_production_converts_inputs(engine: Engine) -> None:
    system = _system(engine)
    system.set_stock("熔炉", "ore", 4)
    system.tick(3)
    assert system.stock("熔炉", "bar") == 2.0
    assert system.stock("熔炉", "ore") == 0.0


def test_production_without_inputs_restocks(engine: Engine) -> None:
    engine.bundle.world.economy = EconomyConfig(
        enabled=True,
        currency="credits",
        prices={"water": 1.0},
        stock_locations=["井"],
        production=[ProductionConfig(id="draw", location="井", outputs={"water": 3}, ticks=2)],
    )
    system = EconomySystem(engine.bundle, engine.blackboard, seed=1)
    system.tick(4)
    assert system.stock("井", "water") == 6.0
