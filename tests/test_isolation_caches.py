from __future__ import annotations

from novel_engine.core.models import ActionResult, WorldEvent
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.resolver import PlannedTurn
from novel_engine.world.relations import RelationEdge


def _event_for_reload() -> WorldEvent:
    return WorldEvent(
        event_id="reload",
        type="npc_action",
        source="a",
        location="第三码头",
        tick=0,
        content="x",
    )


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


def test_rebuild_refreshes_map_index(engine: Engine) -> None:
    from novel_engine.config.schemas import WorldMapLocation

    locations = dict(engine.bundle.world.world_map.locations)
    locations["广场"] = WorldMapLocation(type="town", connections={"第三码头": 1})
    engine.bundle.world.world_map.locations = locations
    engine._simulation._rebuild()
    assert engine._world.map.distance("广场", "第三码头") == 1


def test_rebuild_refreshes_intent_rules(engine: Engine) -> None:
    from novel_engine.config.schemas import IntentRuleConfig

    engine.bundle.world.intent_rules = [
        IntentRuleConfig(id="watch", intent="被监视", categories=["surveillance"], confidence=0.5)
    ]
    engine._simulation._rebuild()
    assert any(rule.id == "watch" for rule in engine._simulation._intents._rules)


def test_events_reload_keeps_pending(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine._world.broadcast(_event_for_reload())
    before = engine.blackboard.get("events.pending", [])
    engine._world.events.reload()
    assert engine.blackboard.get("events.pending", []) == before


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
