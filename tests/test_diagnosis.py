from __future__ import annotations

import json
from pathlib import Path

import httpx

from novel_engine.ai.diagnostician import LLMSceneDiagnostician, RuleSceneDiagnostician
from novel_engine.config.repository import ConfigRepository
from novel_engine.config.schemas import LLMConfig
from novel_engine.core.models import Scene
from novel_engine.expression.llm_renderer import LLMRenderResult
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.project import ProjectStore
from novel_engine.tuning.schemas import DiagnosisTuning, LLMTuning, TuningConfig


def _scene() -> Scene:
    return Scene(
        scene_id="scene_1",
        chapter=1,
        protagonist="lin_mo",
        goal="找到线索",
        obstacle="现场有人",
        location="第三码头",
        participants=[],
    )


def test_rule_diagnosis_detects_repetition() -> None:
    text = "他推开门，雨水从衣角滴落。" * 30
    problems = RuleSceneDiagnostician(TuningConfig()).diagnose(_scene(), [], text, [])
    assert any(problem.type == "repetition" for problem in problems)
    assert all(problem.suggestion == "rewrite_scene" for problem in problems)


def test_llm_diagnosis_parses_and_filters_types() -> None:
    payload = {
        "problems": [
            {"type": "repetition", "evidence": "他推开门。", "severity": 72, "suggestion": "rewrite_scene"},
            {"type": "bogus", "evidence": "无", "severity": 10, "suggestion": "rewrite_scene"},
            {"type": "dialogue_dominant", "evidence": "对话。", "severity": 66, "suggestion": "unknown"},
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    diagnostician = LLMSceneDiagnostician(LLMConfig(), TuningConfig(), client=client)
    problems = diagnostician.diagnose(_scene(), [], "正文", [])
    assert len(problems) == 2
    assert {problem.type for problem in problems} == {"repetition", "dialogue_dominant"}
    assert all(problem.suggestion == "rewrite_scene" for problem in problems)


def test_llm_diagnosis_respects_budget() -> None:
    payload = {
        "problems": [
            {"type": "repetition", "evidence": "他推开门。", "severity": 72, "suggestion": "rewrite_scene"}
        ]
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    tuning = TuningConfig(diagnosis=DiagnosisTuning(llm_budget=1))
    diagnostician = LLMSceneDiagnostician(LLMConfig(), tuning, client=client)
    assert diagnostician.diagnose(_scene(), [], "正文", [])
    assert diagnostician.diagnose(_scene(), [], "正文", []) == []


def test_scene_repair_uses_diagnosis(tmp_path: Path) -> None:
    tuning = TuningConfig(llm=LLMTuning(retry_threshold=0.99, fallback_threshold=0.99))
    engine = Engine(ConfigRepository(), ProjectStore(tmp_path / "projects"), tuning=tuning)
    engine.start("noir", new_book=True)

    class FakeLLM:
        def __init__(self) -> None:
            self.repair_calls = 0

        def render(self, context, force=False, retry=False, polish=False, diagnosis=None):
            if diagnosis:
                self.repair_calls += 1
                return LLMRenderResult(text="林墨推开门，雨水从衣角滴落。老周没有抬头。")
            return LLMRenderResult(text="他推开门，雨水从衣角滴落。" * 30)

    fake = FakeLLM()
    engine.expression._scene_renderer._llm = fake
    chapter = engine.generate_chapter()
    assert chapter is not None
    assert fake.repair_calls >= 1
    diagnoses = engine.blackboard.get("diagnoses.1", [])
    assert any(item["repaired"] for item in diagnoses)
    assert any(item["applied"] == "rewrite_scene" for item in diagnoses)
    assert (chapter.evaluation or {}).get("diagnosis")


def test_engine_wires_llm_diagnostician(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("NOVEL_LLM_DISABLED")
    tuning = TuningConfig(diagnosis=DiagnosisTuning(mode="llm"))
    engine = Engine(ConfigRepository(), ProjectStore(tmp_path / "projects"), tuning=tuning)
    engine.start("noir", new_book=True)
    assert engine._diagnosis is not None
    assert engine._diagnosis._llm is not None
