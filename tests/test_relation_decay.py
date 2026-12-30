from __future__ import annotations

from novel_engine.config.schemas import RelationDecayConfig
from novel_engine.orchestration.engine import Engine


def _config(**overrides) -> RelationDecayConfig:
    values = {
        "enabled": True,
        "per_tick": 1.0,
        "bond_per_tick": 0.0,
        "bond_follow": 0.25,
        "idle_ticks": 10,
        "floor": 0.0,
    }
    values.update(overrides)
    return RelationDecayConfig(**values)


def test_idle_strength_relaxes_toward_bond(engine: Engine) -> None:
    relations = engine._context.relations
    relations.set("lin_mo", "heijiake", 50, tick=0, bond=10)
    relations.decay(_config(), tick=100, ticks=100)
    assert relations.strength("lin_mo", "heijiake") == 10


def test_reunion_keeps_long_term_bond(engine: Engine) -> None:
    relations = engine._context.relations
    relations.set("lin_mo", "heijiake", 80, tick=0, bond=80)
    relations.decay(_config(per_tick=0.5, bond_per_tick=0.001), tick=10000, ticks=10000)
    assert relations.strength("lin_mo", "heijiake") > 40


def test_bond_cools_slowly(engine: Engine) -> None:
    relations = engine._context.relations
    relations.set("lin_mo", "heijiake", 80, tick=0, bond=80)
    relations.decay(_config(per_tick=1.0, bond_per_tick=0.001), tick=100, ticks=100)
    assert 70 <= relations.strength("lin_mo", "heijiake") <= 80


def test_contact_moves_bond() -> None:
    from novel_engine.core.blackboard import Blackboard
    from novel_engine.world.relations import RelationGraph

    relations = RelationGraph(Blackboard(), bond_follow=0.25)
    relations.set("a", "b", 80, tick=0)
    relations.set("a", "b", 20, tick=1)
    assert relations._edges[("a", "b")].bond == 65


def test_recent_contact_is_not_decayed(engine: Engine) -> None:
    relations = engine._context.relations
    relations.set("lin_mo", "lao_zhou", 50, tick=95, bond=50)
    relations.decay(_config(), tick=100, ticks=1)
    assert relations.strength("lin_mo", "lao_zhou") == 50


def test_floor_clears_small_values(engine: Engine) -> None:
    relations = engine._context.relations
    relations.set("lin_mo", "lao_zhou", 8, tick=0, bond=0)
    relations.decay(_config(floor=5.0), tick=50, ticks=1)
    assert relations.strength("lin_mo", "lao_zhou") == 0
