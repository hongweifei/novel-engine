from __future__ import annotations

import pytest
from pydantic import ValidationError

from novel_engine.config.schemas import LLMConfig, LLMProviderConfig


def _provider(**overrides) -> dict:
    values = {
        "id": "local",
        "label": "本地",
        "base_url": "http://127.0.0.1:11434/v1",
        "api_key_env": "LOCAL_KEY",
        "endpoint": "completion",
        "timeout": 120.0,
    }
    values.update(overrides)
    return values


def _completion_config(**overrides) -> LLMConfig:
    values = {
        "providers": [_provider()],
        "models": [{"id": "base", "provider": "local", "model": "qwen2.5"}],
        "active_model": "base",
        "prompting": "demonstration",
        "continuation": {"demonstrations": [{"facts": "事实", "text": "续写"}]},
    }
    values.update(overrides)
    return LLMConfig(**values)


def test_model_inherits_provider_connection() -> None:
    config = _completion_config()
    model = config.get_model()
    assert model.base_url == "http://127.0.0.1:11434/v1"
    assert model.api_key_env == "LOCAL_KEY"
    assert model.endpoint == "completion"
    assert model.timeout == 120.0


def test_model_overrides_provider_field() -> None:
    config = LLMConfig(
        providers=[_provider()],
        models=[{"id": "chat", "provider": "local", "model": "qwen2.5:14b", "endpoint": "chat"}],
        active_model="chat",
    )
    assert config.get_model().endpoint == "chat"
    assert config.get_model().base_url == "http://127.0.0.1:11434/v1"


def test_model_without_provider_keeps_own_connection() -> None:
    config = LLMConfig(
        providers=[_provider()],
        models=[{"id": "cloud", "base_url": "https://api.openai.com/v1", "model": "gpt-4o-mini"}],
        active_model="cloud",
    )
    assert config.get_model().base_url == "https://api.openai.com/v1"
    assert config.get_model().api_key_env == "OPENAI_API_KEY"


def test_unknown_provider_rejected() -> None:
    with pytest.raises(ValidationError, match="不存在的供应商"):
        LLMConfig(models=[{"id": "base", "provider": "missing", "model": "x"}], active_model="base")


def test_task_points_to_existing_model() -> None:
    config = LLMConfig(
        models=[{"id": "a", "model": "x"}, {"id": "b", "model": "y"}],
        active_model="a",
        tasks={"scene": "b", "diagnosis": "a"},
    )
    assert config.get_model(task="scene").id == "b"
    assert config.get_model(task="diagnosis").id == "a"


def test_task_without_assignment_falls_back_to_active() -> None:
    config = LLMConfig(models=[{"id": "a", "model": "x"}], active_model="a")
    assert config.get_model(task="readers").id == "a"


def test_unknown_task_rejected() -> None:
    with pytest.raises(ValidationError, match="未知的任务"):
        LLMConfig(models=[{"id": "a", "model": "x"}], active_model="a", tasks={"battle": "a"})


def test_task_requires_existing_model() -> None:
    with pytest.raises(ValidationError, match="不存在的模型"):
        LLMConfig(models=[{"id": "a", "model": "x"}], active_model="a", tasks={"scene": "ghost"})


def test_explicit_model_wins_over_task() -> None:
    config = LLMConfig(
        models=[{"id": "a", "model": "x"}, {"id": "b", "model": "y"}],
        active_model="a",
        tasks={"scene": "b"},
    )
    assert config.get_model("a").id == "a"
    assert config.get_model(task="scene").id == "b"


def test_provider_configuration_is_serializable() -> None:
    provider = LLMProviderConfig(id="local", base_url="http://127.0.0.1:11434/v1")
    assert provider.endpoint == "chat"
    assert provider.label == ""
