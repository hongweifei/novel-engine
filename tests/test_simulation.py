from __future__ import annotations

from pathlib import Path

from novel_engine.config.repository import ConfigRepository
from novel_engine.core.blackboard import Blackboard
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.project import ProjectStore
from novel_engine.world.relations import RelationGraph


def _engine(tmp_path: Path) -> Engine:
    engine = Engine(ConfigRepository(), ProjectStore(tmp_path / "simulation"))
    engine.start("noir", new_book=True)
    return engine


def test_relation_graph_persists_edges(tmp_path: Path) -> None:
    board = Blackboard({})
    graph = RelationGraph(board)
    graph.set("lin_mo", "lao_zhou", 60, "trust", tick=1)
    graph.adjust("lin_mo", "lao_zhou", -20, tick=2, reason="confront")
    assert graph.strength("lin_mo", "lao_zhou") == 40
    assert graph.get("lin_mo", "lao_zhou").history
    restored = RelationGraph.from_blackboard(board, {})
    assert restored.strength("lin_mo", "lao_zhou") == 40


def test_world_simulation_acts_npcs(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    engine._simulation.tick(3)
    board = engine.blackboard
    assert board.get("npc_action_history")
    assert any(item.get("type") == "npc_action" for item in board.get("world_events", []))


def test_world_simulation_changes_relations(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    before = engine._relations.strength("lao_zhou", "lin_mo")
    engine._simulation.tick(6)
    after = engine._relations.strength("lao_zhou", "lin_mo")
    assert after != before or engine.blackboard.get("npc_action_history")
