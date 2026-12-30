from __future__ import annotations

from novel_engine.orchestration.engine import Engine


def test_adjust_stance_updates_both_directions(engine: Engine) -> None:
    factions = engine._world.factions
    assert factions.stance("dock_union", "syndicate") == -70
    factions.adjust_stance("dock_union", "syndicate", 20, "test")
    assert factions.stance("dock_union", "syndicate") == -50
    assert factions.stance("syndicate", "dock_union") == 50


def test_join_and_leave(engine: Engine) -> None:
    factions = engine._world.factions
    assert factions.join("syndicate", "lin_mo")
    assert factions.faction_of("lin_mo") == "syndicate"
    assert factions.leave("lin_mo")
    assert factions.faction_of("lin_mo") == ""


def test_reputation_feedback_shifts_stance(engine: Engine) -> None:
    dock = next(item for item in engine.bundle.world.factions if item.id == "dock_union")
    dock.dynamics.reputation_to_stance = 0.5
    dock.dynamics.reputation_threshold = 10
    factions = engine._world.factions
    factions.adjust_reputation("dock_union", "heijiake", 20, "test")
    assert factions.stance("dock_union", "syndicate") == -69.5
