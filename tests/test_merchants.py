from __future__ import annotations

from novel_engine.config.schemas import EconomyConfig, MerchantConfig
from novel_engine.config.validate import validate_bundle
from novel_engine.orchestration.engine import Engine
from novel_engine.world.economy import EconomySystem


def _system(engine: Engine, merchants: list[MerchantConfig]) -> EconomySystem:
    engine.bundle.world.economy = EconomyConfig(
        enabled=True,
        currency="credits",
        prices={"ammo": 10.0},
        stock_locations=["第三码头"],
        merchants=merchants,
    )
    engine.blackboard.set("characters.lin_mo.persistent.resources", {"credits": 500.0})
    return EconomySystem(engine.bundle, engine.blackboard, seed=1)


def _merchants() -> list[MerchantConfig]:
    return [
        MerchantConfig(character="lao_zhou", resources={"ammo": 2.0}, capacity=10.0, stock={"ammo": 5.0}),
        MerchantConfig(
            character="pharmacist",
            resources={"ammo": 2.0},
            capacity=10.0,
            markup=0.5,
            stock={"ammo": 5.0},
        ),
    ]


def test_merchant_restocks_independent_stock(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    system = _system(
        engine,
        [MerchantConfig(character="lao_zhou", resources={"ammo": 2.0}, capacity=5.0)],
    )
    system.tick(2)
    assert system.merchant_stock("lao_zhou", "ammo") == 4.0


def test_cheaper_merchant_sells_first(engine: Engine) -> None:
    for character in ("lao_zhou", "pharmacist"):
        engine.blackboard.set(f"characters.{character}.current.location", "第三码头")
    system = _system(engine, _merchants())
    cost = system.buy("lin_mo", "ammo", 3, location="第三码头")
    assert cost == 33.0
    assert system.merchant_stock("lao_zhou", "ammo") == 2.0
    assert system.merchant_stock("pharmacist", "ammo") == 5.0


def test_purchase_splits_across_merchants(engine: Engine) -> None:
    for character in ("lao_zhou", "pharmacist"):
        engine.blackboard.set(f"characters.{character}.current.location", "第三码头")
    merchants = _merchants()
    merchants[0].stock = {"ammo": 1.0}
    system = _system(engine, merchants)
    cost = system.buy("lin_mo", "ammo", 3, location="第三码头")
    assert cost == 44.0
    assert system.merchant_stock("lao_zhou", "ammo") == 0.0
    assert system.merchant_stock("pharmacist", "ammo") == 3.0


def test_merchant_stock_is_independent(engine: Engine) -> None:
    for character in ("lao_zhou", "pharmacist"):
        engine.blackboard.set(f"characters.{character}.current.location", "第三码头")
    system = _system(engine, _merchants())
    system.buy("lin_mo", "ammo", 2, location="第三码头")
    assert system.stock("第三码头", "ammo") == 0.0
    assert system.merchant_stock("pharmacist", "ammo") == 5.0


def test_selling_prefers_higher_bid(engine: Engine) -> None:
    for character in ("lao_zhou", "pharmacist"):
        engine.blackboard.set(f"characters.{character}.current.location", "第三码头")
    merchants = _merchants()
    merchants[1].discount = 0.5
    system = _system(engine, merchants)
    system._move("lin_mo", "ammo", 3)
    revenue = system.sell("lin_mo", "ammo", 3, location="第三码头")
    assert revenue == 27.0
    assert system.merchant_stock("lao_zhou", "ammo") == 8.0
    assert system.merchant_stock("pharmacist", "ammo") == 5.0


def test_merchant_capacity_limits_purchase(engine: Engine) -> None:
    for character in ("lao_zhou", "pharmacist"):
        engine.blackboard.set(f"characters.{character}.current.location", "第三码头")
    merchants = _merchants()
    merchants[0].stock = {"ammo": 0.0}
    merchants[0].capacity = 2.0
    merchants[1].discount = 0.5
    system = _system(engine, merchants)
    system._move("lin_mo", "ammo", 5)
    revenue = system.sell("lin_mo", "ammo", 5, location="第三码头")
    assert revenue == 31.5
    assert system.merchant_stock("lao_zhou", "ammo") == 2.0
    assert system.merchant_stock("pharmacist", "ammo") == 8.0


def test_duplicate_merchant_rejected(engine: Engine) -> None:
    engine.bundle.world.economy = EconomyConfig(
        enabled=True,
        currency="credits",
        merchants=[
            MerchantConfig(character="lao_zhou"),
            MerchantConfig(character="lao_zhou"),
        ],
    )
    report = validate_bundle(engine.bundle)
    assert any(issue.code == "duplicate_merchant" for issue in report.issues)


def test_merchant_requires_known_character(engine: Engine) -> None:
    engine.bundle.world.economy = EconomyConfig(
        enabled=True,
        currency="credits",
        merchants=[MerchantConfig(character="nobody", resources={"ammo": 1.0})],
    )
    report = validate_bundle(engine.bundle)
    assert any(issue.code == "unknown_merchant" for issue in report.issues)
