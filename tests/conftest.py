from __future__ import annotations

from pathlib import Path

import pytest

from novel_engine.config.repository import ConfigRepository
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.project import ProjectStore

TEST_CONTENT = Path(__file__).resolve().parent / "test_content" / "content"


@pytest.fixture(autouse=True)
def fixture_content(monkeypatch) -> None:
    monkeypatch.setenv("NOVEL_STACKS_DIR", str(TEST_CONTENT / "stacks"))


@pytest.fixture(autouse=True)
def disable_llm(monkeypatch) -> None:
    monkeypatch.setenv("NOVEL_LLM_DISABLED", "1")


@pytest.fixture
def engine(tmp_path: Path) -> Engine:
    repository = ConfigRepository()
    store = ProjectStore(tmp_path / "projects")
    instance = Engine(repository, store)
    instance.start("noir", new_book=True)
    return instance
