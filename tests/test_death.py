from __future__ import annotations

from novel_engine.config.schemas import ResourceConfig
from novel_engine.orchestration.engine import Engine
from novel_engine.world.resources import ResourceSystem


def test_hp_zero_kills_character(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.hp", 0)
    dead = engine._world.check_deaths()
    assert "lao_zhou" in dead
    assert engine.blackboard.is_dead("lao_zhou")


def test_death_broadcasts_event(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine.blackboard.set("characters.lao_zhou.current.hp", 0)
    engine._world.check_deaths()
    events = engine.blackboard.get("world_events", [])
    assert any(item.get("type") == "death" for item in events)


def test_resource_depletion_can_kill(engine: Engine) -> None:
    engine.bundle.world.resources = [
        ResourceConfig(id="oxygen", initial=10, minimum=0, decay_per_tick=-10, on_depleted={"kill": True})
    ]
    engine.blackboard.set("characters.lao_zhou.persistent.resources", {"oxygen": 10})
    system = ResourceSystem(engine.bundle, engine.blackboard)
    alerts = system.tick(2)
    assert any(alert.kind == "depleted" for alert in alerts)
    engine._simulation._apply_resource_alerts(alerts)
    assert engine.blackboard.is_dead("lao_zhou")
