from __future__ import annotations

from novel_engine.orchestration.engine import Engine


def test_phase_transition(engine: Engine) -> None:
    board = engine.blackboard
    board.set("current_chapter", 3)
    context = engine.condition_context("lin_mo")
    phase = engine._narrative.check_phase_transition(context)
    assert phase == "development"
    assert board.get("narrative_phase") == "development"


def test_arc_and_foreshadowing(engine: Engine) -> None:
    arc = engine._narrative.get_current_arc()
    assert arc is not None
    assert arc.id == "arc_daughter"
    assert engine._narrative.get_arc_phase() == "setup"
    pending = engine._narrative.get_pending_foreshadowing()
    assert pending
    engine._narrative.mark_reaped("fs_daughter_location", 2)
    assert not any(item["id"] == "fs_daughter_location" for item in engine._narrative.get_pending_foreshadowing())


def test_chapter_intensity(engine: Engine) -> None:
    assert engine._narrative.get_chapter_intensity() == 40.0


def test_scene_goal_matches_location(engine: Engine) -> None:
    from novel_engine.config.schemas import GoalConfig

    config = GoalConfig(
        id="goal_find_truth",
        scene_goals=["通用目标"],
        scene_goals_by_location={"dock": ["确认浮标编号指向哪个房间"]},
    )
    engine.blackboard.set("characters.lin_mo.current.location", "第三码头")
    assert engine.narrative.scenes._located_goal(config, "lin_mo") == "确认浮标编号指向哪个房间"
    engine.blackboard.set("characters.lin_mo.current.location", "醉生酒馆")
    assert engine.narrative.scenes._located_goal(config, "lin_mo") == "通用目标"
