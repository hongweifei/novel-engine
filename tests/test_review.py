from __future__ import annotations

import pytest

from novel_engine.ai.readers import ReaderReport, ReaderReview
from novel_engine.core.models import Chapter
from novel_engine.market.evaluator import MarketResult
from novel_engine.orchestration.engine import Engine
from novel_engine.review.budget import BudgetExceeded, BudgetLimits, BudgetTracker
from novel_engine.review.models import PerspectiveReview, ReviewIssue, ReviewReport
from novel_engine.review.pipeline import ReviewPipeline
from novel_engine.review.repair import ChapterRepairer, RepairAction, RepairPlanner, review_guidance
from novel_engine.tuning.schemas import (
    EditorialTuning,
    ReaderTuning,
    ReviewTuning,
    TuningConfig,
)


def _chapter() -> Chapter:
    return Chapter(
        number=1,
        title="测试",
        text="正文。",
        word_count=2,
        phase="setup",
        arc="",
        intensity=0.5,
    )


class FakeMarket:
    def evaluate(self, chapter: Chapter, protagonist: str) -> MarketResult:
        return MarketResult(
            scores={
                "retention": {"value": 72.0, "trend": "stable"},
                "market_fit": {"value": 68.0, "trend": "stable"},
            },
            metrics={"words": 100.0},
            violations=["chapter_too_short"],
        )


class FakeEditorial:
    model_name = "fake-editor"

    def review(self, chapter: Chapter) -> dict:
        return {
            "ok": True,
            "score": 55,
            "verdict": "revise",
            "issues": ["中段拖"],
            "suggestions": ["压缩对话"],
            "comment": "需要收紧",
        }


class FakeReaders:
    model_name = "fake-readers"

    def run(self, chapter: Chapter, genre: str) -> ReaderReport:
        return ReaderReport(
            chapter=chapter.number,
            reviews=[ReaderReview("a", "甲", 40, False, "开头慢", "下一章解释", "重复太多。")],
        )


def _pipeline() -> ReviewPipeline:
    tuning = TuningConfig(
        editorial=EditorialTuning(enabled=True),
        readers=ReaderTuning(enabled=True, interval=1, mode="online"),
    )
    return ReviewPipeline(
        FakeMarket(),  # type: ignore[arg-type]
        tuning,
        editorial=FakeEditorial(),  # type: ignore[arg-type]
        readers=FakeReaders(),  # type: ignore[arg-type]
    )


def test_review_pipeline_builds_report() -> None:
    report = _pipeline().run(_chapter(), "lin_mo", "黑色侦探")
    assert set(report.perspectives) == {"market", "editorial", "readers"}
    assert report.perspectives["market"].score == 72
    assert report.perspectives["editorial"].score == 55
    assert report.perspectives["readers"].metrics["retention_rate"] == 0.0
    assert any(issue.perspective == "editorial" for issue in report.issues)
    assert any(issue.perspective == "readers" for issue in report.issues)


def test_review_pipeline_respects_budget() -> None:
    pipeline = _pipeline()
    pipeline.budget.limits.editorial = 0
    report = pipeline.run(_chapter(), "lin_mo", "黑色侦探")
    assert "editorial" not in report.perspectives
    assert "readers" in report.perspectives


def test_budget_raises_when_exhausted() -> None:
    budget = BudgetTracker(BudgetLimits(render=1))
    budget.reserve("render")
    with pytest.raises(BudgetExceeded):
        budget.reserve("render")


def test_repair_planner_respects_chapter_repair() -> None:
    issue = ReviewIssue("editorial", "editorial", "整章结构散", 80, "rewrite_chapter")
    report = ReviewReport(chapter=1, issues=[issue])
    planner = RepairPlanner(TuningConfig(review=ReviewTuning(chapter_repair=True)))
    actions = planner.plan(report)
    assert actions
    assert actions[0].kind == "rewrite_chapter"
    disabled = RepairPlanner(TuningConfig(review=ReviewTuning(chapter_repair=False)))
    assert disabled.plan(report) == []


def test_review_guidance_omits_market() -> None:
    report = ReviewReport(
        chapter=1,
        perspectives={
            "market": PerspectiveReview("market", 70, comment="追读 70"),
            "editorial": PerspectiveReview("editorial", 60, comment="需要收紧"),
            "readers": PerspectiveReview("readers", 40, comment="开头慢"),
        },
    )
    tuning = TuningConfig()
    notes = review_guidance(report, tuning, include_readers=False)
    assert [note["type"] for note in notes] == ["editorial_note"]
    online = review_guidance(report, tuning, include_readers=True)
    assert [note["type"] for note in online] == ["editorial_note", "reader_note"]


def test_chapter_repair_rewrites_scene() -> None:

    import httpx

    from novel_engine.config.schemas import LLMConfig

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "新场景正文。"}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    chapter = Chapter(
        number=1,
        title="测试",
        text="旧场景正文。",
        word_count=5,
        phase="setup",
        arc="",
        intensity=0.5,
        scenes=[{"scene_id": "s1", "location": "码头", "text": "旧场景正文。"}],
    )
    repairer = ChapterRepairer(LLMConfig(), TuningConfig(), BudgetTracker(), client)
    applied, _failed = repairer.execute(
        chapter,
        [RepairAction("rewrite_scene", scene_id="s1", evidence="重复", severity=80)],
    )
    assert applied
    assert chapter.text == "新场景正文。"
    assert chapter.scenes[0]["text"] == "新场景正文。"


def test_chapter_repair_rewrites_chapter() -> None:
    import httpx

    from novel_engine.config.schemas import LLMConfig

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "重写后的章节。"}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    chapter = Chapter(
        number=1,
        title="测试",
        text="旧章节。",
        word_count=4,
        phase="setup",
        arc="",
        intensity=0.5,
        scenes=[{"scene_id": "s1", "location": "码头", "text": "旧章节。"}],
    )
    repairer = ChapterRepairer(LLMConfig(), TuningConfig(), BudgetTracker(), client)
    applied, _failed = repairer.execute(chapter, [RepairAction("rewrite_chapter", evidence="结构散", severity=90)])
    assert applied
    assert chapter.text == "重写后的章节。"
    assert chapter.scenes == []


def test_feedback_calibration(tmp_path) -> None:
    from novel_engine.review.calibration import FeedbackCalibrator

    path = tmp_path / "feedback.jsonl"
    path.write_text(
        '{"chapter": 1, "retention": 80, "market_fit": 70}\n',
        encoding="utf-8",
    )
    critique = {
        "chapter_number": 1,
        "review": {
            "perspectives": {
                "market": {"metrics": {"retention": 60.0}},
                "readers": {"metrics": {"retention_rate": 0.5}},
                "editorial": {"score": 50.0},
            }
        },
    }
    report = FeedbackCalibrator(path).report([critique])
    assert report.samples == 1
    assert report.market_bias == 20
    assert report.reader_bias == 30
    assert report.editorial_bias == 20
    assert report.suggestions
    assert report.adjustments
    assert report.baseline == "feedback"
    assert any(item["field"] == "readers.calibration" for item in report.adjustments)


def test_engine_executes_chapter_repair(tmp_path, monkeypatch) -> None:
    from novel_engine.config.repository import ConfigRepository
    from novel_engine.core.text import count_words
    from novel_engine.orchestration.engine import Engine
    from novel_engine.orchestration.project import ProjectStore

    engine = Engine(
        ConfigRepository(),
        ProjectStore(tmp_path / "projects"),
        tuning=TuningConfig(review=ReviewTuning(chapter_repair=True)),
    )
    engine.start("noir", new_book=True)

    class FakeRepair:
        def execute(self, chapter, actions):
            chapter.text = "修复后的章节。"
            chapter.word_count = count_words(chapter.text)
            return [{"kind": "rewrite_chapter", "scene_id": "", "evidence": "结构散", "severity": 90}], []

    engine._chapter_repair = FakeRepair()
    monkeypatch.setattr(
        engine._repair,
        "plan",
        lambda review: [RepairAction("rewrite_chapter", evidence="结构散", severity=90)],
    )
    chapter = engine.generate_chapter()
    assert chapter is not None
    assert chapter.text == "修复后的章节。"
    assert (chapter.evaluation or {}).get("repairs")
    assert (chapter.evaluation or {}).get("repair_passes") == 2


def test_apply_calibration_adjustments() -> None:
    from novel_engine.review.calibration import apply_adjustments

    tuning = TuningConfig()
    result = apply_adjustments(
        tuning,
        [{"field": "objective.retention", "delta": 0.02, "compensate": "objective.variety"}],
    )
    assert result.objective.retention == 0.27
    assert result.objective.variety == 0.13
    assert (
        abs(
            result.objective.tension
            + result.objective.coherence
            + result.objective.variety
            + result.objective.motivation
            + result.objective.retention
            + result.objective.market_fit
            - 1.0
        )
        < 1e-6
    )


def test_reader_panel_applies_calibration() -> None:
    from novel_engine.ai.readers import ReaderPanel, ReaderReview
    from novel_engine.config.schemas import LLMConfig

    class FakeReader:
        def review(self, chapter: Chapter, genre: str) -> ReaderReview:
            return ReaderReview("a", "甲", 40, False, "开头慢", "下一章解释", "重复太多。")

    panel = ReaderPanel(
        LLMConfig(),
        ReaderTuning(enabled=True, budget=1, calibration=10),
    )
    panel._readers = [FakeReader()]
    report = panel.run(_chapter(), "黑色侦探")
    assert report.reviews[0].score == 50
    assert report.reviews[0].would_read_next is True


def test_chapter_repair_fuzzy_match() -> None:
    import httpx

    from novel_engine.config.schemas import LLMConfig
    from novel_engine.review.repair import ChapterRepairer

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "新场景。"}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    old = "旧场景正文内容很长，用来测试模糊匹配。"
    chapter = Chapter(
        number=1,
        title="测试",
        text=old.replace("，", "，插入"),
        word_count=20,
        phase="setup",
        arc="",
        intensity=0.5,
        scenes=[{"scene_id": "s1", "location": "码头", "text": old}],
    )
    repairer = ChapterRepairer(LLMConfig(), TuningConfig(), BudgetTracker(), client)
    applied, failed = repairer.execute(
        chapter,
        [RepairAction("rewrite_scene", scene_id="s1", evidence="重复", severity=80)],
    )
    assert applied
    assert applied[0]["method"] == "fuzzy"
    assert "新场景。" in chapter.text
    assert not failed


def test_chapter_repair_falls_back_to_chapter() -> None:
    import httpx

    from novel_engine.config.schemas import LLMConfig
    from novel_engine.review.repair import ChapterRepairer

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "重写后的章节。"}}]},
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    chapter = Chapter(
        number=1,
        title="测试",
        text="完全不同的正文。",
        word_count=8,
        phase="setup",
        arc="",
        intensity=0.5,
        scenes=[{"scene_id": "s1", "location": "码头", "text": "旧场景。"}],
    )
    repairer = ChapterRepairer(
        LLMConfig(),
        TuningConfig(review=ReviewTuning(chapter_repair=True)),
        BudgetTracker(),
        client,
    )
    applied, failed = repairer.execute(
        chapter,
        [RepairAction("rewrite_scene", scene_id="s1", evidence="结构散", severity=80)],
    )
    assert applied
    assert applied[0]["method"] == "chapter_fallback"
    assert chapter.text == "重写后的章节。"
    assert not failed


def test_editorial_issue_maps_to_scene() -> None:
    from novel_engine.review.models import ReviewIssue

    chapter = Chapter(
        number=1,
        title="测试",
        text="林墨在码头找到浮标编号。",
        word_count=12,
        phase="setup",
        arc="",
        intensity=0.5,
        scenes=[{"scene_id": "s1", "text": "林墨在码头找到浮标编号。"}],
    )
    issue = ReviewIssue("editorial", "editorial", "浮标编号没有解释", 80, "adjust_guidance")
    ReviewPipeline._attach_scene_ids(chapter, [issue])
    assert issue.scene_id == "s1"
    assert issue.suggestion == "rewrite_scene"


def test_floor_per_perspective(engine: Engine) -> None:
    market = engine._tuning.market
    pipeline = engine._review
    assert pipeline._floor("market") == market.retention_floor
    assert pipeline._floor("editorial") == market.editorial_floor
    assert pipeline._floor("readers") == market.readers_floor
