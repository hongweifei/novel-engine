from __future__ import annotations

from novel_engine.core.models import ActionResult, Goal
from novel_engine.orchestration.engine import Engine


def test_feedback_adjustments_apply(engine: Engine) -> None:
    engine.blackboard.set(
        "weight_adjustments",
        [
            {"match": "action_id=investigate", "multiply": 0.2},
            {"match": "category=stealth", "multiply": 0.5},
        ],
    )
    profile = engine.bundle.action("investigate")
    assert engine.behavior._adjustment_factor("investigate", profile) == 0.2
    stealth = engine.bundle.action("hide")
    assert engine.behavior._adjustment_factor("hide", stealth) == 0.5
    assert engine.behavior._adjustment_factor("travel", engine.bundle.action("travel")) == 1.0


def test_chapter_budget_penalizes_repeats(engine: Engine) -> None:
    engine.blackboard.set("current_chapter", 2)
    engine.blackboard.set(
        "action_history",
        [
            {
                "action_id": "investigate",
                "category": "investigation",
                "metadata": {"chapter": 2},
            }
            for _ in range(5)
        ],
    )
    from novel_engine.decision.behavior_tree import _Context

    profile = engine.bundle.action("investigate")
    context = _Context(
        character_id="lin_mo",
        scene={},
        dominant=None,
        constraints=[],
        forbidden=set(),
    )
    assert engine.behavior._chapter_factor("investigate", profile, context) < 0.4


def test_evaluation_runs_every_chapter(engine: Engine) -> None:
    engine.generate_chapter()
    engine.generate_chapter()
    status = engine.status()
    assert status["critiques_count"] >= 2
    assert "weight_adjustments" in engine.blackboard.snapshot()
    assert "narrative_guidance" in engine.blackboard.snapshot()


def test_scene_goal_pool_rotates(engine: Engine) -> None:
    goal = Goal(
        id="goal_find_truth",
        owner="lin_mo",
        priority=5,
        lifetime="persistent",
        statement="任何谜题必须追到底。",
        activation={},
        completion={},
        scene_goal="找到下一条线索",
    )
    scenes = [engine.narrative.scenes.plan_scene(1, "lin_mo", goal) for _ in range(5)]
    assert len({scene.goal for scene in scenes}) > 1


def test_default_goal_pool_rotates(engine: Engine) -> None:
    scenes = [engine.narrative.scenes.plan_scene(1, "lin_mo", None) for _ in range(5)]
    assert len({scene.goal for scene in scenes}) > 1


def test_guidance_applied(engine: Engine) -> None:
    engine.blackboard.set(
        "narrative_guidance",
        [
            {"type": "increase_description_density"},
            {"type": "reduce_repetition", "recent_window": 3},
        ],
    )
    engine.generate_chapter()
    assert "increase_description_density" in engine.expression._guidance
    assert engine.expression._style._density_factor == 1.6
    assert engine.expression._templates._recent_window == 3


def test_scene_frame_pool_rotates(engine: Engine) -> None:
    scenes = [engine.narrative.scenes.plan_scene(1, "lin_mo", None) for _ in range(5)]
    frames = {engine.expression.scene_frame(scene, "夜") for scene in scenes}
    assert len(frames) > 1


def test_detail_clause_appended(engine: Engine) -> None:
    style = engine.bundle.style("noir_cold").model_copy(update={"detail_chance": 1.0})
    text = engine.expression._apply_detail("他推开门。", style, "workshop")
    assert text.startswith("他推开门。")
    assert len(text) > len("他推开门。")


def test_template_variants_rotate(engine: Engine) -> None:
    from novel_engine.config.schemas import TemplateEntry
    from novel_engine.expression.templates import TemplateContext

    entry = TemplateEntry(template_id="test", template="甲。", variants=["乙。", "丙。"])
    action = ActionResult(action_id="investigate", character_id="lin_mo")
    context = TemplateContext(action=action, blackboard=engine.blackboard, character_id="lin_mo")
    texts = {engine.expression._templates.render(entry, context) for _ in range(3)}
    assert texts == {"甲。", "乙。", "丙。"}


def test_llm_retry_on_repetition(engine: Engine) -> None:
    from novel_engine.expression.llm_renderer import LLMRenderResult

    class RepetitiveLLM:
        def __init__(self) -> None:
            self.calls: list[bool] = []

        def render(
            self,
            context,
            force: bool = False,
            retry: bool = False,
            polish: bool = False,
            diagnosis: list[dict] | None = None,
        ) -> LLMRenderResult:
            self.calls.append(retry)
            if retry:
                return LLMRenderResult(text="林墨推开门，雨水从他的衣角滴落。他停在门口，听了一会儿。")
            return LLMRenderResult(text="林墨推开门。林墨推开门。林墨推开门。林墨推开门。")

    fake = RepetitiveLLM()
    engine.expression._scene_renderer._llm = fake
    scene = engine.narrative.scenes.plan_scene(1, "lin_mo", None)
    action = ActionResult(action_id="investigate", character_id="lin_mo", category="investigation")
    result = engine.expression.render_scene(scene, [action], ["林墨推开门。"])
    assert fake.calls == [False, True]
    assert result.source == "llm"
    assert "雨水" in result.text


def test_calibration_uses_editorial_and_reader_labels(tmp_path) -> None:
    from novel_engine.market.feedback import write_feedback
    from novel_engine.review.calibration import FeedbackCalibrator

    path = tmp_path / "feedback.jsonl"
    write_feedback(
        path,
        [
            {
                "chapter": 1,
                "retention": 70,
                "market_fit": 65,
                "editorial": 55,
                "reader": 45,
            }
        ],
    )
    critiques = [
        {
            "chapter_number": 1,
            "review": {
                "perspectives": {
                    "market": {"metrics": {"retention": 80}},
                    "editorial": {"score": 60},
                    "readers": {"score": 50},
                }
            },
        }
    ]
    report = FeedbackCalibrator(path).report(critiques)
    assert report.samples == 1
    assert report.editorial_samples == 1
    assert report.reader_samples == 1
    assert report.market_bias == -10
    assert report.editorial_bias == -5
    assert report.reader_bias == -5
