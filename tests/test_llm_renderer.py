from __future__ import annotations

import json

import httpx
import pytest
from pydantic import ValidationError

from novel_engine.config.schemas import LLMConfig, LLMModelConfig, StyleProfile
from novel_engine.core.models import ActionResult, Scene
from novel_engine.expression.llm_renderer import (
    LLMRenderer,
    LLMRenderResult,
    LLMResponseError,
    SceneRenderContext,
    request_text,
)
from novel_engine.orchestration.engine import Engine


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


def test_llm_renderer_returns_model_text() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "改写后的场景。"}}]},
        )

    config = LLMConfig(renderer="llm", cache=False)
    client = httpx.Client(transport=httpx.MockTransport(handler))
    renderer = LLMRenderer(config, client=client)
    result = renderer.render(_context())
    assert result.text == "改写后的场景。"
    assert result.error is None


def test_llm_renderer_disabled_by_default() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("模板模式不应调用模型")

    config = LLMConfig()
    client = httpx.Client(transport=httpx.MockTransport(handler))
    renderer = LLMRenderer(config, client=client)
    assert renderer.render(_context()).text is None


class _FakeLLM:
    def __init__(self, text: str) -> None:
        self._text = text

    def render(
        self,
        context: SceneRenderContext,
        force: bool = False,
        retry: bool = False,
        polish: bool = False,
        diagnosis: list[dict] | None = None,
    ) -> LLMRenderResult:
        return LLMRenderResult(text=self._text)


def _scene() -> Scene:
    return Scene(
        scene_id="scene_1",
        chapter=1,
        protagonist="lin_mo",
        goal="找到下一条线索",
        obstacle="现场有 2 人",
        location="老周修车铺",
        participants=["lao_zhou"],
    )


def _action() -> ActionResult:
    return ActionResult(
        action_id="investigate",
        character_id="lin_mo",
        params={"char": "林墨"},
        category="investigation",
    )


def test_scene_renderer_accepts_valid_llm_output(engine: Engine) -> None:
    engine.expression._scene_renderer._llm = _FakeLLM("林墨推开门，雨水从他的衣角滴落。")
    result = engine.expression.render_scene(_scene(), [_action()], ["林墨推开门。"])
    assert result.source == "llm"
    assert result.text.startswith("林墨推开门")


def test_scene_renderer_falls_back_on_consistency_error(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.dead", True)
    engine.expression._scene_renderer._llm = _FakeLLM("老周站在门口，手里拿着扳手。")
    result = engine.expression.render_scene(_scene(), [_action()], ["林墨推开门。"])
    assert result.source == "template"
    assert result.error
    assert "dead_character_present" in result.error


def test_ab_evaluator_compares_variants(engine) -> None:
    from novel_engine.ai.ab_evaluator import ABEvaluator

    evaluator = ABEvaluator(engine.bundle)
    result = evaluator.compare(
        {
            "template": "林墨在老周修车铺停下。",
            "llm": "林墨在老周修车铺的门口停下，雨水从他的衣角滴落。他推开门，工具架上的扳手少了一把。",
        },
        [{"action_id": "investigate", "category": "investigation"}],
    )
    assert "template" in result["variants"]
    assert "llm" in result["variants"]
    assert result["winner"] in {"template", "llm"}


def test_ab_evaluator_penalizes_missing_facts(engine) -> None:
    from novel_engine.ai.ab_evaluator import ABEvaluator

    evaluator = ABEvaluator(engine.bundle)
    result = evaluator.compare(
        {
            "template": "林墨在老周修车铺推开门。",
            "llm": "林墨在码头推开门。",
        },
        [{"action_id": "investigate", "params": {"target": "老周"}}],
        {"location": "老周修车铺", "participants": ["林墨", "老周"]},
    )
    assert result["variants"]["template"]["fact_coverage"] > result["variants"]["llm"]["fact_coverage"]
    assert result["winner"] == "template"


def test_engine_ab_mode_stores_variants(engine: Engine) -> None:
    engine.expression._scene_renderer._llm = _FakeLLM("大模型改写后的场景。")
    engine.set_ab_mode(True)
    chapter = engine.generate_chapter()
    result = engine.compare_renders(chapter.number)
    assert result["scenes"]
    assert all("template" in scene["variants"] for scene in result["scenes"])
    assert all("llm" in scene["variants"] for scene in result["scenes"])
    assert all("market" in scene for scene in result["scenes"])
    assert all(
        "retention" in scene["market"]["template"] and "market_fit" in scene["market"]["template"]
        for scene in result["scenes"]
    )


def test_scene_renderer_lists_location_props(engine: Engine) -> None:
    scene = _scene()
    scene.location = "第三码头"
    context = engine.expression._scene_renderer._context(
        scene, [_action()], ["林墨在码头停下。"], engine.style, None, "", []
    )
    pool = engine.bundle.lexicon["place_props:dock"]
    assert len(context.location_props) == 4
    assert set(context.location_props) <= set(pool)
    renderer = LLMRenderer(LLMConfig(renderer="llm", cache=False))
    prompt = renderer._build_prompt(context)
    assert "本地点可用物件" in prompt
    assert all(prop in prompt for prop in context.location_props)
    assert "举升机" not in prompt


def test_scene_renderer_forbids_other_locations(engine: Engine) -> None:
    engine.blackboard.set(
        "scene_history",
        [{"chapter": 1, "location": "老周修车铺"}, {"chapter": 1, "location": "第三码头"}],
    )
    scene = _scene()
    scene.location = "第三码头"
    context = engine.expression._scene_renderer._context(
        scene,
        [_action()],
        ["林墨在码头停下。"],
        engine.style,
        ["老周修车铺的雨还在下", "工作台的抽屉被拉开了一半", "潮水声盖住了后半句"],
        "",
        [],
    )
    assert context.forbidden_locations == ["老周修车铺"]
    assert context.forbidden_props == ["工作台的抽屉"]
    assert context.recent_phrases == ["工作台的抽屉被拉开了一半", "潮水声盖住了后半句"]
    renderer = LLMRenderer(LLMConfig(renderer="llm", cache=False))
    prompt = renderer._build_prompt(context)
    assert "本场景禁止出现的地点：老周修车铺" in prompt
    assert "本场景禁止出现的物件：工作台的抽屉" in prompt


def test_llm_renderer_includes_reader_note() -> None:
    context = _context()
    context.reader_notes = ["读者说重复太多"]
    renderer = LLMRenderer(LLMConfig(renderer="llm", cache=False))
    prompt = renderer._build_prompt(context)
    assert "上一章读者反馈（本章要回应）" in prompt
    assert "读者说重复太多" in prompt


def test_llm_renderer_polish_prompt_keeps_draft() -> None:
    context = _context()
    context.draft = "草稿第一段。"
    renderer = LLMRenderer(LLMConfig(renderer="llm", cache=False))
    prompt = renderer._build_prompt(context, polish=True)
    assert "只做语言层面的提升" in prompt
    assert "草稿第一段。" in prompt


def test_request_text_sends_thinking_mode() -> None:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "好"}}]})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    model = LLMModelConfig(id="thinking", thinking="enabled")
    assert request_text(client, model, "你好", max_tokens=100) == "好"
    assert captured["body"]["thinking"] == {"type": "enabled"}


def test_request_text_reports_thinking_only_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "length",
                        "message": {"content": None, "reasoning_content": "思考内容"},
                    }
                ]
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    model = LLMModelConfig(id="thinking", thinking="enabled")
    with pytest.raises(LLMResponseError, match="思考"):
        request_text(client, model, "你好", max_tokens=16)


def test_max_tokens_accepts_model_limit() -> None:
    assert LLMModelConfig(id="large", max_tokens=262144).max_tokens == 262144
    with pytest.raises(ValidationError):
        LLMModelConfig(id="too_large", max_tokens=262145)
