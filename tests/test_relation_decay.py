from __future__ import annotations

from novel_engine.config.schemas import RelationDecayConfig
from novel_engine.orchestration.engine import Engine


def test_relation_decay_reduces_idle_edges(engine: Engine) -> None:
    engine.bundle.world.relation_decay = RelationDecayConfig(enabled=True, per_tick=1.0, idle_ticks=10, floor=0.0)
    relations = engine._context.relations
    relations.set("lin_mo", "heijiake", 50, tick=0)
    changed = relations.decay(engine.bundle.world.relation_decay, tick=100, ticks=100)
    assert changed >= 1
    assert relations.strength("lin_mo", "heijiake") == 0


def test_relation_decay_keeps_recent_edges(engine: Engine) -> None:
    engine.bundle.world.relation_decay = RelationDecayConfig(enabled=True, per_tick=1.0, idle_ticks=10, floor=0.0)
    relations = engine._context.relations
    relations.set("lin_mo", "lao_zhou", 50, tick=95)
    relations.decay(engine.bundle.world.relation_decay, tick=100, ticks=1)
    assert relations.strength("lin_mo", "lao_zhou") == 50


def test_relation_decay_floor(engine: Engine) -> None:
    engine.bundle.world.relation_decay = RelationDecayConfig(enabled=True, per_tick=5.0, idle_ticks=1, floor=5.0)
    relations = engine._context.relations
    relations.set("lin_mo", "lao_zhou", 8, tick=0)
    relations.decay(engine.bundle.world.relation_decay, tick=50, ticks=1)
    assert relations.strength("lin_mo", "lao_zhou") == 0
