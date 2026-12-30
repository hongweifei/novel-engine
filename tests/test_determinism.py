from __future__ import annotations

from pathlib import Path

from novel_engine.config.repository import ConfigRepository
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.project import ProjectStore

KEYS = ("relations", "beliefs", "intents", "npc_action_history", "world_events")


def _run(root: Path) -> dict:
    engine = Engine(ConfigRepository(), ProjectStore(root / "projects"))
    engine.start("noir", new_book=True)
    for _ in range(6):
        engine._simulation.tick(5)
    return {key: engine.blackboard.get(key) for key in KEYS}


def test_long_simulation_is_deterministic(tmp_path: Path) -> None:
    first = _run(tmp_path / "a")
    second = _run(tmp_path / "b")
    assert first == second
