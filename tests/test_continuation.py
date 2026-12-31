from __future__ import annotations

import json

import httpx
import pytest
from pydantic import ValidationError

from novel_engine.config.schemas import (
    ContinuationConfig,
    DemonstrationConfig,
    LLMConfig,
    LLMModelConfig,
    StyleProfile,
)
from novel_engine.core.models import ActionResult, Scene
from novel_engine.expression.llm_renderer import (
    LLMRenderer,
    LLMUnsupportedError,
    SceneRenderContext,
    probe_model,
    request_text,
    require_structured,
)
from novel_engine.tuning.schemas import TuningConfig


def _model(**overrides) -> LLMModelConfig:
    values = {"id": "m", "base_url": "http://example.test/v1", "api_key_env": "TEST_KEY"}
    values.update(overrides)
    return LLMModelConfig(**values)


def _config(**overrides) -> LLMConfig:
    values = {
        "renderer": "llm",
        "active_model": "m",
        "models": [_model()],
        "cache": False,
    }
    values.update(overrides)
    return LLMConfig(**values)


def _context() -> SceneRenderContext:
    scene = Scene(
        scene_id="scene_1",
        chapter=1,
        protagonist="lin_mo",
        goal="找到下一条线索",
        obstacle="现场有 2 人",
        location="老周修车铺",
        participants=["lao_zhou"],
    )
    action = ActionResult(
        action_id="investigate",
        character_id="lin_mo",
        params={"char": "林墨"},
        category="investigation",
    )
    return SceneRenderContext(
        scene=scene,
        actions=[action],
        paragraphs=["林墨在老周修车铺停下。"],
        style=StyleProfile(description="短句、冷峻"),
        protagonist="林墨",
    )


def _capture(response_body: dict, seen: list[dict]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(
            {
                "url": str(request.url),
                "body": json.loads(request.content.decode("utf-8")),
            }
        )
        return httpx.Response(200, json=response_body)

    return httpx.MockTransport(handler)


def test_completion_posts_prompt_instead_of_messages() -> None:
    seen: list[dict] = []
    model = _model(endpoint="completion")
    client = httpx.Client(transport=_capture({"choices": [{"text": "他推开门。"}]}, seen))
    assert request_text(client, model, "事实边界：", stop=["\n\n【"]) == "他推开门。"
    body = seen[0]["body"]
    assert seen[0]["url"].endswith("/completions")
    assert body["prompt"] == "事实边界："
    assert "messages" not in body
    assert body["stop"] == ["\n\n【"]


def test_completion_reads_text_field() -> None:
    model = _model(endpoint="completion")
    client = httpx.Client(transport=_capture({"choices": [{"text": "  雨落在铁皮上。  "}]}, []))
    assert request_text(client, model, "前缀") == "雨落在铁皮上。"


def test_completion_reports_missing_text() -> None:
    model = _model(endpoint="completion")
    client = httpx.Client(transport=_capture({"choices": [{"message": {"content": "x"}}]}, []))
    with pytest.raises(Exception, match="补全内容"):
        request_text(client, model, "前缀")


def _continuation_config() -> LLMConfig:
    return _config(
        prompting="demonstration",
        models=[_model(endpoint="completion")],
        continuation=ContinuationConfig(
            suffix="　　",
            demonstrations=[
                DemonstrationConfig(
                    facts="- investigate：林墨翻开桌面。",
                    text="林墨翻开桌面，指尖在灰上停了一下。",
                )
            ],
        ),
    )


def test_demonstration_prompt_has_samples_and_anchor() -> None:
    prompt = LLMRenderer(_continuation_config())._build_continuation(_context())
    assert "【样例1】" in prompt
    assert "续写：" in prompt
    assert prompt.endswith("　　")
    assert "你是" not in prompt
    assert "不要" not in prompt


def test_demonstration_prompt_lists_facts() -> None:
    prompt = LLMRenderer(_continuation_config())._build_continuation(_context())
    assert "- investigate：林墨在老周修车铺停下。" in prompt
    assert "场景目标：找到下一条线索" in prompt


def test_clean_continuation_drops_stop_and_echo() -> None:
    renderer = LLMRenderer(_continuation_config())
    raw = "林墨推开门。\n\n【样例2】\n事实边界：\n- 另一个动作"
    assert renderer._clean_continuation(raw) == "林墨推开门。"
    assert renderer._clean_continuation("事实边界：\n林墨站在门口。") == "林墨站在门口。"


def test_render_returns_cleaned_continuation() -> None:
    seen: list[dict] = []
    client = httpx.Client(transport=_capture({"choices": [{"text": "林墨推开门，雨声灌进来。\n\n【样例2】"}]}, seen))
    result = LLMRenderer(_continuation_config(), client=client).render(_context(), force=True)
    assert result.text == "林墨推开门，雨声灌进来。"
    assert seen[0]["body"]["stop"]


def test_demonstration_mode_does_not_send_instruction_prompt() -> None:
    seen: list[dict] = []
    client = httpx.Client(transport=_capture({"choices": [{"text": "他站住。"}]}, seen))
    LLMRenderer(_continuation_config(), client=client).render(_context(), force=True)
    prompt = seen[0]["body"]["prompt"]
    assert "你是小说编辑" not in prompt
    assert prompt.endswith("　　")


def test_completion_requires_demonstration_prompting() -> None:
    with pytest.raises(ValidationError):
        LLMConfig(models=[_model(endpoint="completion")], active_model="m")


def test_demonstration_requires_samples() -> None:
    with pytest.raises(ValidationError):
        LLMConfig(models=[_model()], active_model="m", prompting="demonstration")


def test_structured_tasks_rejected_for_completion() -> None:
    config = _continuation_config()
    assert config.structured_capable is False
    with pytest.raises(LLMUnsupportedError, match="续写"):
        require_structured(config)


def test_structured_tasks_allowed_for_instructions() -> None:
    require_structured(_config())


def test_probe_uses_continuation_prefix() -> None:
    seen: list[dict] = []
    client = httpx.Client(transport=_capture({"choices": [{"text": "青石板上。"}]}, seen))
    result = probe_model(_model(endpoint="completion"), client=client)
    assert result["ok"] is True
    assert seen[0]["body"]["prompt"] == "夜色落在青石板上"


def test_validate_flags_structured_features_for_continuation(monkeypatch) -> None:
    from novel_engine.config.repository import ConfigRepository
    from novel_engine.config.validate import validate_bundle

    bundle = ConfigRepository().load_stack("wuxia")
    bundle.llm = _continuation_config()
    bundle.tuning = TuningConfig()
    bundle.tuning.diagnosis.mode = "llm"
    report = validate_bundle(bundle)
    assert any(item.code == "llm_structured_required" for item in report.issues)
