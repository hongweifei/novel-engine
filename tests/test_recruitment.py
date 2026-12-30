from __future__ import annotations

from novel_engine.orchestration.engine import Engine


def test_recruit_joins_high_reputation_faction(engine: Engine) -> None:
    factions = engine._world.factions
    factions.adjust_reputation("dock_union", "lin_mo", 50, "test", feedback=False)
    assert factions.try_recruit("lin_mo") == "dock_union"
    assert factions.faction_of("lin_mo") == "dock_union"


def test_recruit_keeps_existing_faction(engine: Engine) -> None:
    factions = engine._world.factions
    factions.join("syndicate", "lin_mo")
    factions.adjust_reputation("dock_union", "lin_mo", 90, "test", feedback=False)
    assert factions.try_recruit("lin_mo") == "syndicate"


def test_recruit_requires_threshold(engine: Engine) -> None:
    factions = engine._world.factions
    assert factions.try_recruit("lin_mo") == ""
