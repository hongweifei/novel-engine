from __future__ import annotations

from novel_engine.config.schemas import EconomyConfig, MerchantConfig
from novel_engine.orchestration.engine import Engine
from novel_engine.world.economy import EconomySystem


def test_merchant_restocks_location(engine: Engine) -> None:
    engine.bundle.world.economy = EconomyConfig(
        enabled=True,
        currency="credits",
        prices={"ammo": 10.0},
        stock_locations=["第三码头"],
        merchants=[
            MerchantConfig(character="lao_zhou", resources={"ammo": 2.0}, capacity=5.0),
        ],
    )
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    system = EconomySystem(engine.bundle, engine.blackboard, seed=1)
    system.tick(2)
    assert system.stock("第三码头", "ammo") == 4.0
    system.tick(2)
    assert system.stock("第三码头", "ammo") == 5.0


def test_merchant_requires_known_character(engine: Engine) -> None:
    engine.bundle.world.economy = EconomyConfig(
        enabled=True,
        currency="credits",
        merchants=[MerchantConfig(character="nobody", resources={"ammo": 1.0})],
    )
    from novel_engine.config.validate import validate_bundle

    report = validate_bundle(engine.bundle)
    assert any(issue.code == "unknown_merchant" for issue in report.issues)
