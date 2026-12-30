from __future__ import annotations

import json
from pathlib import Path

import optuna
import pytest
from pydantic import ValidationError

from novel_engine.ai.evaluator import HeuristicEvaluator
from novel_engine.config.repository import ConfigRepository
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.models import ActionResult, Chapter, Scene
from novel_engine.core.rng import Rng
from novel_engine.decision.advisor import (
    Decision,
    DecisionAdvisor,
    DecisionEvaluation,
    JevDecisionModel,
    LLMDecisionModel,
)
from novel_engine.market.evaluator import MarketEvaluator
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.project import ProjectStore
from novel_engine.tuning.bandit import LinearContextualBandit
from novel_engine.tuning.boundary import SceneBoundaryScorer
from novel_engine.tuning.calibration import apply_trial
from novel_engine.tuning.editorial import EditorialReviewer, _parse_json
from novel_engine.tuning.log import TuningLogger
from novel_engine.tuning.novelty import NoveltyScorer
from novel_engine.tuning.objective import QualityObjective
from novel_engine.tuning.schemas import (
    BanditTuning,
    DecisionTuning,
    NoveltyTuning,
    ObjectiveTuning,
    SceneTuning,
    TuningConfig,
)


def test_tuning_roundtrip(tmp_path: Path) -> None:
    repository = ConfigRepository(tmp_path / "content" / "stacks")
    tuning = TuningConfig()
    tuning.action.repeat_penalty = 0.5
    repository.write_tuning(tuning)
    loaded = repository.load_tuning()
    assert loaded.action.repeat_penalty == 0.5
    assert loaded.objective.coherence == 0.2


def test_objective_weights_must_sum_to_one() -> None:
    with pytest.raises(ValidationError):
        ObjectiveTuning(
            tension=0.5,
            coherence=0.5,
            variety=0.5,
            motivation=0.5,
            retention=0.5,
            market_fit=0.5,
        )


def test_objective_composite(engine: Engine) -> None:
    chapter = engine.generate_chapter()
    market = MarketEvaluator(
        engine.bundle, engine.bundle.recipe, engine.tuning, engine.blackboard, engine._growth
    )
    objective = QualityObjective(
        engine.tuning,
        HeuristicEvaluator(engine.bundle, engine.tuning),
        market,
    )
    result = objective.evaluate(chapter, {"dominant_urgency": 80, "protagonist": "lin_mo"})
    assert 0 <= result.composite <= 100
    assert set(result.components) == {
        "tension",
        "coherence",
        "variety",
        "motivation",
        "retention",
        "market_fit",
    }
    assert "repeated_shingle_ratio" in result.metrics


def test_bandit_update_changes_state() -> None:
    bandit = LinearContextualBandit(BanditTuning(), Rng(seed=1))
    features = [1.0, 0.5, 0.2, 0.1, 0.1, 0.0, 0.5]
    before = bandit.factor("investigate", features)
    bandit.update("investigate", features, 0.9)
    after = bandit.factor("investigate", features)
    assert before != after
    assert "investigate" in bandit.snapshot()


def test_novelty_score_penalizes_repetition() -> None:
    scorer = NoveltyScorer(NoveltyTuning())
    text = "林墨推开门，雨水从他的衣角滴落。"
    scorer.observe(text, "investigate_01")
    assert scorer.score(text) < 0.2
    assert scorer.score("黑夹克走进巷子，没有回头。") > 0.9


def test_boundary_scorer_completes_on_category_change() -> None:
    scorer = SceneBoundaryScorer(SceneTuning(), ConfigRepository().load_stack("noir").narrative.scene_settings)
    scene = Scene(
        scene_id="scene_1",
        chapter=1,
        protagonist="lin_mo",
        goal="找到线索",
        obstacle="有人在场",
        location="老周修车铺",
    )
    board = Blackboard({"characters": {"lin_mo": {"current": {"location": "老周修车铺"}}}})
    actions = [
        ActionResult(action_id="investigate", character_id="lin_mo", category="investigation")
        for _ in range(16)
    ]
    actions[-1].category = "combat"
    assert scorer.complete(scene, actions, board) is True


def test_engine_set_tuning(engine: Engine) -> None:
    tuning = engine.tuning.model_copy(
        update={"action": engine.tuning.action.model_copy(update={"repeat_penalty": 0.5})}
    )
    engine.set_tuning(tuning)
    assert engine.tuning.action.repeat_penalty == 0.5
    chapter = engine.generate_chapter()
    assert chapter is not None
    assert engine.last_objective is not None


def test_tuning_api(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from novel_engine.access.app import Runtime, create_app

    runtime = Runtime(stacks_root=tmp_path / "stacks", project_root=tmp_path / "projects")
    client = TestClient(create_app(runtime))
    current = client.get("/api/tuning").json()
    assert current["action"]["repeat_penalty"] == 0.28
    current["action"]["repeat_penalty"] = 0.5
    saved = client.put("/api/tuning", json=current)
    assert saved.status_code == 200
    assert saved.json()["action"]["repeat_penalty"] == 0.5
    assert (tmp_path / "global" / "tuning.json").exists()
    invalid = client.get("/api/tuning").json()
    invalid["objective"] = {"tension": 0.5, "coherence": 0.5, "variety": 0.5, "motivation": 0.5}
    assert client.put("/api/tuning", json=invalid).status_code == 422


def test_tuning_logger(tmp_path: Path) -> None:
    logger = TuningLogger(tmp_path / "tuning.jsonl")
    logger.record({"chapter": 1, "objective": 72.5})
    logger.record({"chapter": 2, "objective": 80.0})
    records = logger.recent(10)
    assert len(records) == 2
    assert records[-1]["objective"] == 80.0


def test_calibration_apply_trial() -> None:
    study = optuna.create_study(direction="maximize")
    trial = study.ask()
    candidate = apply_trial(TuningConfig(), trial)
    assert 0.1 <= candidate.action.repeat_penalty <= 0.6
    assert 1.0 <= candidate.action.need_boost <= 2.0


def test_editorial_review() -> None:
    import httpx

    from novel_engine.config.schemas import LLMConfig
    from novel_engine.tuning.schemas import EditorialTuning

    assert _parse_json('```json\n{"coherence": 80}\n```') == {"coherence": 80}

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": '{"score": 82, "verdict": "revise", "issues": ["中段拖"], "suggestions": ["压缩对话"], "comment": "节奏清楚"}'
                        }
                    }
                ]
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    reviewer = EditorialReviewer(LLMConfig(), EditorialTuning(enabled=True), client=client)
    result = reviewer.review(Chapter(number=1, title="t", text="正文", word_count=2, phase="", arc="", intensity=0))
    assert result["ok"] is True
    assert result["score"] == 82
    assert result["verdict"] == "revise"
    assert result["issues"][0]["text"] == "中段拖"
    assert result["issues"][0]["scene_id"] == ""
    assert result["issues"][0]["repair_action"] == ""


def test_jev_decision_model_choice() -> None:
    import httpx

    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "answers": {
                    "action": {
                        "type": "choice",
                        "choice": "investigate",
                        "confidence": 0.9,
                        "probabilities": {"investigate": 0.9, "interrogate": 0.1},
                    }
                }
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    model = JevDecisionModel(DecisionTuning(cache=False), client=client)
    decision = model.choose({"goal": "找到线索"}, {"investigate": "调查", "interrogate": "审问"}, "下一步？")
    assert decision.choice == "investigate"
    assert decision.probability == 0.9
    assert captured["body"]["questions"]["action"]["type"] == "choice"


def test_decision_advisor_shadow_and_cascade(tmp_path: Path) -> None:
    class FakeModel:
        def __init__(self, source: str, choice: str = "investigate", probability: float = 0.95) -> None:
            self.source = source
            self.choice = choice
            self.probability = probability

        def choose(self, state, options, instructions) -> Decision:
            return Decision(
                choice=self.choice,
                probability=self.probability,
                confidence=self.probability,
                latency_ms=12,
                source=self.source,
            )

    logger = TuningLogger(tmp_path / "decisions.jsonl")
    shadow = DecisionAdvisor(
        DecisionTuning(mode="shadow", cache=False),
        logger,
        jev_model=FakeModel("jev"),
        llm_model=FakeModel("llm"),
    )
    evaluation = shadow.evaluate({"goal": "x"}, {"investigate": "调查"}, "下一步？")
    assert evaluation.use is False
    assert evaluation.decision is None
    assert evaluation.agreement is True

    cascade = DecisionAdvisor(
        DecisionTuning(mode="cascade", threshold=0.75, cache=False),
        logger,
        jev_model=FakeModel("jev"),
        llm_model=FakeModel("llm"),
    )
    result = cascade.evaluate({}, {"investigate": "调查"}, "下一步？")
    assert result.use is True
    assert result.decision is not None and result.decision.source == "llm"

    weak = DecisionAdvisor(
        DecisionTuning(
            mode="cascade", primary="jev", fallback="bandit", threshold=0.75, cache=False
        ),
        logger,
        jev_model=FakeModel("jev", probability=0.4),
        llm_model=FakeModel("llm"),
    )
    assert weak.evaluate({}, {"investigate": "调查"}, "下一步？").use is False
    assert len(logger.recent(10)) == 3


def test_decision_advisor_falls_back_to_jev(tmp_path: Path) -> None:
    class BrokenModel:
        source = "llm"

        def choose(self, state, options, instructions) -> Decision:
            return Decision(error="超时", source="llm")

    class JevModel:
        source = "jev"

        def choose(self, state, options, instructions) -> Decision:
            return Decision(
                choice="interrogate", probability=0.9, confidence=0.9, source="jev"
            )

    advisor = DecisionAdvisor(
        DecisionTuning(mode="cascade", primary="llm", fallback="jev", cache=False),
        TuningLogger(tmp_path / "decisions.jsonl"),
        jev_model=JevModel(),
        llm_model=BrokenModel(),
    )
    result = advisor.evaluate({}, {"investigate": "调查"}, "下一步？")
    assert result.use is True
    assert result.decision is not None
    assert result.decision.source == "jev"
    assert result.decision.choice == "interrogate"


def test_behavior_tree_uses_advisor(engine: Engine) -> None:
    class FakeAdvisor:
        enabled = True

        def evaluate(self, state, options, instructions, context=None) -> DecisionEvaluation:
            return DecisionEvaluation(Decision(choice="interrogate", probability=0.95), True)

    engine.behavior._advisor = FakeAdvisor()
    action = engine.behavior.run("lin_mo_bt", "lin_mo", None, [])[0]
    assert action.action_id == "interrogate"


def test_llm_decision_model_choice() -> None:
    import httpx

    from novel_engine.config.schemas import LLMConfig

    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "choices": [
                    {"message": {"content": '{"choice":"investigate","confidence":0.8}'}}
                ]
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    model = LLMDecisionModel(
        DecisionTuning(cache=False),
        LLMConfig(),
        client=client,
    )
    decision = model.choose({"goal": "x"}, {"investigate": "调查"}, "下一步？")
    assert decision.choice == "investigate"
    assert decision.probability == 0.8
    assert "thinking" not in captured["body"]


def test_llm_decision_budget(tmp_path: Path) -> None:
    class CountingModel:
        source = "llm"

        def __init__(self) -> None:
            self.calls = 0

        def choose(self, state, options, instructions) -> Decision:
            self.calls += 1
            return Decision(choice="investigate", probability=0.9, source="llm")

    model = CountingModel()
    advisor = DecisionAdvisor(
        DecisionTuning(
            mode="cascade", primary="llm", fallback="bandit", llm_budget=1, cache=False
        ),
        TuningLogger(tmp_path / "decisions.jsonl"),
        llm_model=model,
    )
    first = advisor.evaluate({}, {"investigate": "调查"}, "下一步？", {"chapter": 1})
    second = advisor.evaluate({}, {"investigate": "调查"}, "下一步？", {"chapter": 1})
    assert first.use is True
    assert second.use is False
    assert model.calls == 1


def test_llm_decision_rejects_unknown_choice() -> None:
    import httpx

    from novel_engine.config.schemas import LLMConfig

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"choice":"unknown","confidence":0.9}'}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    model = LLMDecisionModel(
        DecisionTuning(cache=False),
        LLMConfig(),
        client=client,
    )
    decision = model.choose({}, {"investigate": "调查"}, "下一步？")
    assert decision.error is not None


def test_llm_decision_thinking_passthrough() -> None:
    import httpx

    from novel_engine.config.schemas import LLMConfig

    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"choice":"investigate"}'}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    model = LLMDecisionModel(
        DecisionTuning(thinking="enabled", cache=False),
        LLMConfig(),
        client=client,
    )
    model.choose({}, {"investigate": "调查"}, "下一步？")
    assert captured["body"]["thinking"] == {"type": "enabled"}


def test_engine_wires_decision_advisor(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("NOVEL_LLM_DISABLED")
    instance = Engine(
        ConfigRepository(),
        ProjectStore(tmp_path / "projects"),
        tuning=TuningConfig(decision=DecisionTuning(mode="cascade")),
    )
    instance.start("noir", new_book=True)
    assert instance.behavior is not None
    assert instance.behavior._advisor is not None


def test_engine_skips_advisor_when_models_disabled(engine: Engine) -> None:
    assert engine.behavior is not None
    assert engine.behavior._advisor is None
