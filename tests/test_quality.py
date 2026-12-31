from __future__ import annotations

from pathlib import Path

from novel_engine.config.repository import ConfigRepository
from novel_engine.core.models import Scene
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.project import ProjectStore
from novel_engine.state.clock import SceneClock


def _engine(tmp_path: Path, stack: str) -> Engine:
    engine = Engine(ConfigRepository(), ProjectStore(tmp_path / stack))
    engine.start(stack, new_book=True)
    engine.bundle.llm.renderer = "template"
    engine.bundle.tuning.editorial.enabled = False
    engine.bundle.tuning.readers.enabled = False
    engine._build_systems()
    return engine


def test_outline_has_three_beats(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "wuxia")
    engine.bundle.narrative.chapter_source = "outline"
    chapter = engine.generate_chapter()
    assert chapter is not None
    assert chapter.outline is not None
    assert len(chapter.outline["beats"]) >= 3
    assert chapter.scenes
    assert all(scene["beat_goal"] for scene in chapter.scenes)


def test_chapter_report_has_scene_sources(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "noir")
    chapter = engine.generate_chapter()
    assert chapter is not None
    report = engine._store.load_report(chapter.number)
    assert report is not None
    assert report["scenes"]
    assert all(scene["source"] in {"llm", "template"} for scene in report["scenes"])
    assert all("constraint_repairs" in scene for scene in report["scenes"])
    assert report["props"]


def test_name_registry_repairs_near_name(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "wuxia")
    registry = engine._names
    text, conflicts = registry.repair("石落说：“走。”", "shen_luo")
    assert text.startswith("沈落说")
    assert conflicts


def test_prop_ledger_tracks_transfer(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "wuxia")
    ledger = engine._props
    ledger.transfer("半张药方", "su_wan", "青石镇", "scene_1_1", 1)
    assert ledger.holder("半张药方") == "su_wan"
    scene = Scene(
        scene_id="scene_1_2",
        chapter=1,
        protagonist="shen_luo",
        goal="确认药方",
        obstacle="无",
        location="断剑门",
    )
    ledger.apply_text("沈落把半张药方收进怀里。", scene, engine._names, "shen_luo")
    assert ledger.holder("半张药方") == "shen_luo"


def test_clock_detects_time_conflict(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "wuxia")
    clock: SceneClock = engine._clock
    night = clock.at(2)
    assert clock.validate("午后的日光斜过屋脊。", night)
    assert not clock.validate("更声从远处传来。", night)


def test_market_gate_records_ship_ready(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "noir")
    chapter = engine.generate_chapter()
    assert chapter is not None
    assert "ship_ready" in chapter.market
    assert chapter.report["ship_ready"] == chapter.market["ship_ready"]


def test_scene_brief_prompt_block() -> None:
    from novel_engine.expression.brief import SceneBrief

    brief = SceneBrief(
        time_marker="夜，断剑门。",
        props=["半张药方：持有人 su_wan，所在地 青石镇"],
        names=["沈落", "苏晚"],
        beat_goal="核对山门石阶上的血迹",
        beat_decision="在复仇与剑理之间选一个",
        beat_cost="暴露自己的行踪",
        beat_evidence="拿到一件能对上时间的物证",
        previous_tail="他低头看了一眼剑穗。",
        remaining_beats=["确认藏剑阁少了哪一把剑"],
        world_events=["铁面判官在青石镇潜伏"],
        emotion="压抑",
    )
    block = brief.prompt_block()
    assert "场景时钟" in block
    assert "道具状态" in block
    assert "当前节拍" in block
    assert "上一场结尾" in block
    assert "世界动态" in block
    assert "铁面判官在青石镇潜伏" in block


def test_report_has_llm_stats(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "noir")
    chapter = engine.generate_chapter()
    assert chapter is not None
    stats = chapter.report["llm_stats"]
    assert set(stats) == {"scene", "dialogue", "editorial"}
    assert stats["scene"]["llm_scenes"] >= 0
    assert stats["dialogue"]["template_fallbacks"] >= 0


def test_llm_stats_trend(tmp_path: Path) -> None:
    engine = _engine(tmp_path, "noir")
    engine.generate_chapter()
    engine.generate_chapter()
    trend = engine.status()["review"]["llm_stats"]["trend"]
    assert len(trend) >= 2
    assert trend[-1]["llm_stats"]
