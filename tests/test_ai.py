from __future__ import annotations

from pathlib import Path

import pytest

from novel_engine.ai.config_generator import ConfigGenerator
from novel_engine.ai.evaluator import HeuristicEvaluator
from novel_engine.ai.style_analyzer import StyleAnalyzer
from novel_engine.config.repository import ConfigRepository
from novel_engine.errors import ConfigError
from novel_engine.orchestration.engine import Engine


def test_heuristic_evaluator(engine: Engine) -> None:
    chapter = engine.generate_chapter()
    assert chapter is not None
    result = HeuristicEvaluator(engine.bundle).evaluate(chapter, {"dominant_urgency": 90})
    assert set(result.scores) == {"tension", "coherence", "variety", "motivation"}
    assert all(0 <= item["value"] <= 100 for item in result.scores.values())
    assert result.comment


def test_style_analyzer() -> None:
    result = StyleAnalyzer().analyze("雨落在修车铺的门口。林墨没有回头。他推开门。里面很安静。")
    assert 0 <= result["punctuation"]["period_ratio"] <= 1
    assert result["sentence"]["max_length"] > 0


def test_config_generator_writes_valid_stack(tmp_path: Path) -> None:
    generated = ConfigGenerator().generate("雨夜、旧港、失踪的船医")
    assert generated["stack_id"].startswith("custom_")
    assert "meta.json" in generated["files"]
    repository = ConfigRepository(tmp_path / "stacks")
    bundle = repository.write_stack(generated["stack_id"], "自定义堆叠", generated["files"])
    assert bundle.stack_id == generated["stack_id"]
    assert bundle.meta.name == "自定义堆叠"
    assert (tmp_path / "stacks" / f"{generated['stack_id']}.json").exists()
    assert (tmp_path / "genres" / generated["stack_id"] / "meta.json").exists()
    assert any(item["id"] == generated["stack_id"] for item in repository.list_stacks())


def test_write_stack_rejects_invalid_config(tmp_path: Path) -> None:
    repository = ConfigRepository(tmp_path / "stacks")
    with pytest.raises(ConfigError):
        repository.write_stack("bad", "坏配置", {"meta.json": {}})
    assert not (tmp_path / "stacks" / "bad.json").exists()
