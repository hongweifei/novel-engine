from __future__ import annotations

from novel_engine.orchestration.engine import Engine


def test_controller_falls_back_to_territory(engine: Engine) -> None:
    assert engine._world.factions.controller("第三码头") == "dock_union"


def test_controller_follows_present_members(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine.blackboard.set("characters.heijiake.current.location", "老街")
    assert engine._world.factions.update_control("第三码头") == "dock_union"


def test_controller_shifts_with_reputation(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine.blackboard.set("characters.heijiake.current.location", "第三码头")
    factions = engine._world.factions
    factions.adjust_reputation("syndicate", "heijiake", 50, "test", feedback=False)
    assert factions.update_control("第三码头") == "syndicate"
    assert factions.controller("第三码头") == "syndicate"
