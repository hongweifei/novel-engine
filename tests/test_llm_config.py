from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError

from novel_engine.config.repository import ConfigRepository
from novel_engine.config.schemas import LLMConfig, LLMModelConfig
from novel_engine.expression.llm_renderer import probe_model


def test_llm_config_defaults_to_template() -> None:
    config = LLMConfig()
    assert config.renderer == "template"
    assert config.get_model().text_capable


def test_llm_config_rejects_unknown_active_model() -> None:
    with pytest.raises(ValidationError):
        LLMConfig(active_model="missing")


def test_llm_config_rejects_duplicate_model_ids() -> None:
    model = LLMModelConfig(id="a")
    with pytest.raises(ValidationError):
        LLMConfig(models=[model, model])


def test_llm_renderer_requires_text_output() -> None:
    image_model = LLMModelConfig(id="vision", input_modalities=["image"], output_modalities=["image"])
    with pytest.raises(ValidationError):
        LLMConfig(renderer="llm", active_model="vision", models=[image_model])


def test_llm_config_roundtrip(tmp_path: Path) -> None:
    repository = ConfigRepository(tmp_path / "content" / "stacks")
    config = LLMConfig(
        renderer="llm",
        active_model="local",
        models=[
            LLMModelConfig(
                id="local",
                label="本地模型",
                base_url="http://localhost:11434/v1",
                model="qwen2.5:7b",
                input_modalities=["text"],
                output_modalities=["text"],
            )
        ],
    )
    repository.write_llm(config)
    loaded = repository.load_llm()
    assert loaded.renderer == "llm"
    assert loaded.get_model().base_url == "http://localhost:11434/v1"


def test_probe_model_reports_success() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"choices": [{"message": {"content": "连接正常"}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = probe_model(LLMModelConfig(id="default"), client=client)
    assert result["ok"] is True
    assert result["reply"] == "连接正常"


def test_probe_model_reports_failure() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": "invalid key"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = probe_model(LLMModelConfig(id="default"), client=client)
    assert result["ok"] is False
    assert "401" in result["error"]
