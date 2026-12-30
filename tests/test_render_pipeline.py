from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

import httpx

from novel_engine.config.repository import ConfigRepository
from novel_engine.config.schemas import LLMConfig, StyleProfile
from novel_engine.core.events import EventRecorder
from novel_engine.core.models import ActionResult, Scene
from novel_engine.expression.llm_renderer import LLMRenderer, LLMRenderResult, SceneRenderContext
from novel_engine.expression.scene_renderer import SceneRenderResult
from novel_engine.orchestration.draft import ChapterDraft
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.project import ProjectStore


class _FakeLLM:
    def __init__(self, text: str | Callable[[SceneRenderContext], str]) -> None:
        self._text = text

    def render(
        self,
        context: SceneRenderContext,
        force: bool = False,
        retry: bool = False,
        polish: bool = False,
        diagnosis: list[dict] | None = None,
    ) -> LLMRenderResult:
        text = self._text(context) if callable(self._text) else self._text
        return LLMRenderResult(text=text)


def _engine(tmp_path: Path, recorder: EventRecorder) -> Engine:
    repository = ConfigRepository()
    store = ProjectStore(tmp_path / "projects")
    engine = Engine(repository, store, emit=recorder)
    engine.start("noir", new_book=True)
    return engine


def test_llm_prompt_contains_voice_and_facts() -> None:
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(200, json={"choices": [{"message": {"content": "改写后的场景。"}}]})

    config = LLMConfig(renderer="llm", cache=False)
    client = httpx.Client(transport=httpx.MockTransport(handler))
    renderer = LLMRenderer(config, client=client)
    scene = Scene(
        scene_id="scene_1",
        chapter=1,
        protagonist="lin_mo",
        goal="找到下一条线索",
        obstacle="现场有 2 人",
        location="老周修车铺",
        participants=["lao_zhou"],
    )
    context = SceneRenderContext(
        scene=scene,
        actions=[ActionResult(action_id="investigate", character_id="lin_mo")],
        paragraphs=["林墨推开门。"],
        style=StyleProfile(description="短句、冷峻", samples=["雨落在铁皮棚上，声音很密。"]),
        protagonist="林墨",
        protagonist_profile="低声说，句子短",
        participant_voices=["老周：句子短，回避正面回答"],
        facts={"items": ["扳手"], "status_effects": ["受伤"]},
        recent_phrases=["雨声填满了那段空白"],
    )
    renderer.render(context)
    prompt = captured["body"]["messages"][0]["content"]
    assert "低声说" in prompt
    assert "回避正面回答" in prompt
    assert "证据预算" in prompt
    assert "扳手" in prompt
    assert "受伤" in prompt
    assert "雨落在铁皮棚上" in prompt
    assert "雨声填满了那段空白" in prompt


def test_llm_scene_rewrites_frame(tmp_path: Path) -> None:
    recorder = EventRecorder()
    engine = _engine(tmp_path, recorder)
    engine.expression._scene_renderer._llm = _FakeLLM(
        lambda context: f"大模型改写后的场景，{context.scene.location}的雨还在下。"
    )
    chapter = engine.generate_chapter()
    assert chapter is not None
    assert "大模型改写后的场景" in chapter.text
    assert "老周修车铺" in chapter.text
    stats = engine.status()["renderer"]
    assert stats["llm_scenes"] >= 1
    assert stats["fallbacks"] == 0


def test_close_scene_aligns_withheld_actions(engine: Engine) -> None:
    class StubExpression:
        paragraphs: list[str] | None = None

        def scene_close(self, scene: Scene) -> list[str]:
            return []

        def render_scene(
            self,
            scene,
            actions,
            paragraphs,
            constraints=None,
            recent_phrases=None,
            frame="",
            close=None,
            **kwargs,
        ) -> SceneRenderResult:
            self.paragraphs = paragraphs
            return SceneRenderResult("场景文本")

    stub = StubExpression()
    engine.runner._expression = stub
    draft = ChapterDraft()
    first = ActionResult(action_id="investigate", character_id="lin_mo", category="investigation")
    second = ActionResult(
        action_id="confront_with_information",
        character_id="lin_mo",
        category="verbal_confrontation",
    )
    draft.add_action(first, "")
    draft.add_action(second, "他开口。")
    scene = Scene(
        scene_id="scene_1",
        chapter=1,
        protagonist="lin_mo",
        goal="找到线索",
        obstacle="有人在场",
        location="老周修车铺",
    )
    engine.runner._close_scene(draft, scene, [first, second], 0, [])
    assert stub.paragraphs == ["", "他开口。"]


def test_llm_scene_falls_back_and_reports(tmp_path: Path) -> None:
    recorder = EventRecorder()
    engine = _engine(tmp_path, recorder)
    engine.blackboard.set("characters.waiter.current.dead", True)
    engine.expression._scene_renderer._llm = _FakeLLM("茶摊伙计站在门口，手里拿着扳手。")
    chapter = engine.generate_chapter()
    assert chapter is not None
    assert "茶摊伙计站在门口" not in chapter.text
    assert "render.fallback" in recorder.types()
    stats = engine.status()["renderer"]
    assert stats["fallbacks"] >= 1
    assert stats["last_error"]
    assert "dead_character_present" in stats["last_error"]
