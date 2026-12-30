from __future__ import annotations

from novel_engine.config.schemas import EconomyConfig
from novel_engine.orchestration.engine import Engine
from novel_engine.world.economy import EconomySystem


def _system(engine: Engine) -> EconomySystem:
    engine.bundle.world.economy = EconomyConfig(
        enabled=True,
        currency="credits",
        prices={"ammo": 10.0},
        spread=0.1,
        drift=0.1,
    )
    engine.blackboard.set("characters.lin_mo.persistent.resources", {"credits": 100.0})
    return EconomySystem(engine.bundle, engine.blackboard, seed=1)


def test_economy_quote_applies_spread(engine: Engine) -> None:
    system = _system(engine)
    assert system.quote("ammo", 5, "buy") == 55.0
    assert system.quote("ammo", 5, "sell") == 45.0


def test_economy_buy_moves_currency_and_goods(engine: Engine) -> None:
    system = _system(engine)
    cost = system.buy("lin_mo", "ammo", 5)
    assert cost == 55.0
    resources = engine.blackboard.get("characters.lin_mo.persistent.resources")
    assert resources["credits"] == 45.0
    assert resources["ammo"] == 5.0


def test_economy_sell_moves_goods_and_currency(engine: Engine) -> None:
    system = _system(engine)
    system.buy("lin_mo", "ammo", 5)
    revenue = system.sell("lin_mo", "ammo", 2)
    assert revenue == 18.0
    resources = engine.blackboard.get("characters.lin_mo.persistent.resources")
    assert resources["ammo"] == 3.0
    assert resources["credits"] == 63.0


def test_economy_buy_respects_balance(engine: Engine) -> None:
    system = _system(engine)
    engine.blackboard.set("characters.lin_mo.persistent.resources", {"credits": 20.0})
    system.buy("lin_mo", "ammo", 5)
    resources = engine.blackboard.get("characters.lin_mo.persistent.resources")
    assert resources["credits"] >= 0.0
    assert resources.get("ammo", 0.0) < 5.0


def test_economy_drift_is_deterministic(engine: Engine) -> None:
    def run() -> float:
        system = _system(engine)
        system.tick(1)
        return system.price("ammo")

    first = run()
    engine.blackboard.delete("economy")
    second = run()
    assert first == second


def test_economy_pressure_moves_price(engine: Engine) -> None:
    system = _system(engine)
    system.buy("lin_mo", "ammo", 5)
    before = system.price("ammo")
    system.tick(1)
    assert system.price("ammo") > before


def test_economy_stock_limits_purchase(engine: Engine) -> None:
    system = _system(engine)
    system._config.stock_locations = ["第三码头"]
    system.set_stock("第三码头", "ammo", 3)
    system.buy("lin_mo", "ammo", 5, location="第三码头")
    assert system.stock("第三码头", "ammo") == 0
    resources = engine.blackboard.get("characters.lin_mo.persistent.resources")
    assert resources["ammo"] == 3.0


def test_stock_lowers_local_price(engine: Engine) -> None:
    system = _system(engine)
    system._config.stock_locations = ["第三码头"]
    system._config.stock_elasticity = 0.1
    system.set_stock("第三码头", "ammo", 5)
    assert abs(system.price("ammo", "第三码头") - 10 / 1.5) < 1e-6
    assert system.price("ammo") == 10


def test_local_price_changes_quote(engine: Engine) -> None:
    system = _system(engine)
    system._config.stock_locations = ["第三码头"]
    system._config.stock_elasticity = 0.1
    system.set_stock("第三码头", "ammo", 5)
    assert system.quote("ammo", 1, "buy", "第三码头") < system.quote("ammo", 1, "buy")
