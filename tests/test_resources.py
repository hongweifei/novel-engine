from __future__ import annotations

from novel_engine.config.schemas import ResourceConfig
from novel_engine.orchestration.engine import Engine
from novel_engine.world.resources import ResourceSystem


def _system(engine: Engine) -> ResourceSystem:
    engine.bundle.world.resources = [
        ResourceConfig(id="credits", label="现钱", initial=100, minimum=0, maximum=200),
        ResourceConfig(
            id="nerve",
            label="胆量",
            initial=50,
            decay_per_tick=-10,
            critical_below=20,
            critical_cooldown=4,
            on_critical={"goal_id": "goal_never_again", "urgency": 12},
        ),
    ]
    return ResourceSystem(engine.bundle, engine.blackboard)


def test_resources_initialize_from_config(engine: Engine) -> None:
    system = _system(engine)
    assert system.get("lin_mo", "credits") == 100
    assert system.get("lin_mo", "nerve") == 50


def test_resources_clamp_to_range(engine: Engine) -> None:
    system = _system(engine)
    assert system.set("lin_mo", "credits", 999) == 200
    assert system.adjust("lin_mo", "credits", -500) == 0


def test_resources_decay_and_alert(engine: Engine) -> None:
    system = _system(engine)
    alerts = system.tick(4)
    assert any(alert.resource_id == "nerve" for alert in alerts)
    assert "nerve" in system.critical("lin_mo")


def test_resources_alert_respects_cooldown(engine: Engine) -> None:
    system = _system(engine)
    first = system.tick(4)
    second = system.tick(1)
    assert first
    assert not second


def test_resources_alert_recovers(engine: Engine) -> None:
    system = _system(engine)
    system.tick(4)
    system.set("lin_mo", "nerve", 100)
    system.tick(1)
    assert "nerve" not in system.critical("lin_mo")
