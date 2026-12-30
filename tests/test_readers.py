from __future__ import annotations

import json
from pathlib import Path

import httpx

from novel_engine.ai.readers import (
    ReaderPanel,
    ReaderProfile,
    ReaderReport,
    ReaderReview,
    VirtualReader,
    load_profiles,
)
from novel_engine.config.repository import ConfigRepository
from novel_engine.config.schemas import LLMConfig
from novel_engine.core.models import Chapter
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.project import ProjectStore
from novel_engine.review.pipeline import ReviewPipeline
from novel_engine.tuning.schemas import ReaderTuning, TuningConfig


def _chapter() -> Chapter:
    return Chapter(
        number=1,
        title="测试章",
        text="林墨推开门，雨水从衣角滴落。老周没有抬头。",
        word_count=24,
        phase="setup",
        arc="",
        intensity=0.5,
    )


def test_virtual_reader_parses_review() -> None:
    payload = {
        "score": 82,
        "would_read_next": True,
        "drop_point": "中段对话太长",
        "expectation": "想知道黑夹克是谁",
        "comment": "钩子够，但中段有点拖。",
        "evidence": "林墨推开门，雨水从衣角滴落。",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    reader = VirtualReader(LLMConfig(), ReaderTuning(enabled=True), ReaderProfile(id="a", name="读者甲"), client=client)
    review = reader.review(_chapter(), "黑色侦探")
    assert review.score == 82
    assert review.would_read_next is True
    assert review.drop_point == "中段对话太长"
    assert review.error == ""


def test_reader_panel_aggregates() -> None:
    class FakeReader:
        def __init__(self, review: ReaderReview) -> None:
            self._review = review

        def review(self, chapter: Chapter, genre: str) -> ReaderReview:
            return self._review

    panel = ReaderPanel(LLMConfig(), ReaderTuning(enabled=True, budget=2))
    panel._readers = [
        FakeReader(ReaderReview("a", "甲", 80, True, "开头慢")),
        FakeReader(ReaderReview("b", "乙", 60, False, "开头慢")),
    ]
    report = panel.run(_chapter(), "黑色侦探")
    assert report.average_score == 70
    assert report.retention_rate == 0.5
    assert report.drop_points["开头慢"] == 2


def test_load_profiles_reads_json(tmp_path: Path) -> None:
    path = tmp_path / "readers.json"
    path.write_text(
        json.dumps(
            {"readers": [{"id": "x", "name": "测试读者", "preferences": ["快节奏"]}]},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    profiles = load_profiles(path)
    assert len(profiles) == 1
    assert profiles[0].name == "测试读者"
    assert load_profiles(tmp_path / "missing.json")


def test_engine_records_reader_report(tmp_path: Path) -> None:
    tuning = TuningConfig(readers=ReaderTuning(enabled=True, interval=1, mode="online"))
    engine = Engine(ConfigRepository(), ProjectStore(tmp_path / "projects"), tuning=tuning)
    engine.start("noir", new_book=True)

    class FakePanel:
        model_name = "fake"

        def run(self, chapter: Chapter, genre: str) -> ReaderReport:
            return ReaderReport(
                chapter=chapter.number,
                reviews=[ReaderReview("a", "甲", 88, True, "", "想知道下一章", "钩子够。")],
            )

    engine._readers = FakePanel()
    engine._review = ReviewPipeline(
        engine._market,
        engine.tuning,
        editorial=engine._editorial,
        readers=engine._readers,
        budget=engine._budget,
    )
    chapter = engine.generate_chapter()
    assert chapter is not None
    readers = (chapter.evaluation or {}).get("readers") or {}
    assert readers["retention_rate"] == 1.0
    assert readers["average_score"] == 88
    guidance = engine.blackboard.get("narrative_guidance", [])
    assert any(item.get("type") == "reader_note" for item in guidance)


def test_reader_report_builds_guidance() -> None:
    report = ReaderReport(
        chapter=1,
        reviews=[ReaderReview("a", "甲", 40, False, "开头太慢", "下一章解释", "重复太多。")],
    )
    guidance = report.guidance()
    assert guidance
    assert guidance[0]["type"] == "reader_note"
    assert "开头太慢" in guidance[0]["text"]


def test_reader_note_is_exposed_by_expression(engine: Engine) -> None:
    engine.expression.set_guidance([{"type": "reader_note", "text": "读者说重复太多"}])
    assert engine.expression.reader_notes == ["读者说重复太多"]


def test_reader_temperature_sent() -> None:
    captured: dict = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"score": 60, "would_read_next": true}'}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    reader = VirtualReader(
        LLMConfig(),
        ReaderTuning(enabled=True, temperature=0.9),
        ReaderProfile(id="a", name="甲"),
        client=client,
    )
    reader.review(_chapter(), "黑色侦探")
    assert captured["body"]["temperature"] == 0.9
