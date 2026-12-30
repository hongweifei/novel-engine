from __future__ import annotations

from novel_engine.core.models import ActionResult
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.resolver import PlannedTurn
from novel_engine.world.relations import RelationEdge


def _turn(character_id: str, action_id: str, priority: int) -> PlannedTurn:
    return PlannedTurn(
        character_id=character_id,
        priority=priority,
        action=ActionResult(action_id, character_id, category="action"),
        plan=None,
        arbitration=None,
        scene={},
    )


def test_rebuild_refreshes_static_caches(engine: Engine) -> None:
    engine.bundle.world.factions[0].name = "新码头帮"
    engine.bundle.world.economy.currency = "gold"
    engine._simulation._rebuild()
    assert engine._world.factions.name("dock_union") == "新码头帮"
    assert engine._world.economy.currency() == "gold"


def test_isolation_ignores_stale_relation_cache(engine: Engine) -> None:
    relations = engine._context.relations
    relations._edges[("stale", "target")] = RelationEdge("stale", "target", strength=99)

    def writer(engine: Engine, turn: PlannedTurn) -> None:
        engine.blackboard.set(f"flags.{turn.character_id}", True)
        engine._context.relations.set(turn.character_id, "target", 50, tick=0)

    engine._simulation._apply_npc = lambda turn, protagonist: writer(engine, turn) or True
    engine._simulation._apply_group(
        [_turn("a", "strike", 1), _turn("b", "guard", 2)],
        "lin_mo",
    )
    assert ("stale", "target") not in engine._context.relations._edges
    assert engine._context.relations.strength("a", "target") == 50
    assert engine._context.relations.strength("b", "target") == 50


def test_isolation_matches_clean_board(engine: Engine) -> None:
    def writer(engine: Engine, turn: PlannedTurn) -> None:
        engine.blackboard.set(f"flags.{turn.character_id}", True)

    engine._simulation._apply_npc = lambda turn, protagonist: writer(engine, turn) or True
    engine._simulation._apply_group([_turn("a", "strike", 1), _turn("b", "guard", 2)], "lin_mo")
    first = {key: engine.blackboard.flag(key) for key in ("a", "b")}
    engine.blackboard.replace({})
    engine._simulation._apply_group([_turn("a", "strike", 1), _turn("b", "guard", 2)], "lin_mo")
    second = {key: engine.blackboard.flag(key) for key in ("a", "b")}
    assert first == second == {"a": True, "b": True}
