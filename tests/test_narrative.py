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


def test_market_result_recorded(engine: Engine) -> None:
    engine.generate_chapter()
    market = engine.blackboard.get("market.last")
    assert market is not None
    assert market["floor"] > 0
    assert market["chapter"] == 1


def test_outline_adds_beats_below_floor(engine: Engine) -> None:
    from novel_engine.narrative.outline import OutlinePlanner

    planner = OutlinePlanner(engine.bundle, engine.blackboard)
    base = len(planner.plan(1, "lin_mo", None).beats)
    engine.blackboard.set(
        "market.last",
        {"retention": 40.0, "floor": 70.0, "mid_beats": 2.0, "required_beats": 5.0, "closing": True},
    )
    assert len(planner.plan(2, "lin_mo", None).beats) == base + 2


def test_outline_forces_release_when_closing_missing(engine: Engine) -> None:
    from novel_engine.narrative.outline import OutlinePlanner

    planner = OutlinePlanner(engine.bundle, engine.blackboard)
    engine.blackboard.set(
        "market.last",
        {"retention": 40.0, "floor": 70.0, "mid_beats": 5.0, "required_beats": 5.0, "closing": False},
    )
    outline = planner.plan(3, "lin_mo", None)
    assert outline.beats[2].release is True


def test_batch_stops_when_chapter_unshippable(engine: Engine) -> None:
    engine._tuning.market.retention_floor = 100.0
    chapters = engine.generate_batch(3)
    assert len(chapters) == 1
    assert engine.meta["blocked"]["chapter"] == 1
    assert engine.meta["blocked"]["meets_floor"]["market"] is False


def test_batch_continues_when_stop_disabled(engine: Engine) -> None:
    engine._tuning.market.retention_floor = 100.0
    engine._tuning.market.stop_when_unshippable = False
    chapters = engine.generate_batch(2)
    assert len(chapters) == 2
    assert "blocked" not in engine.meta


def test_status_reports_blocked_chapter(engine: Engine) -> None:
    engine._tuning.market.retention_floor = 100.0
    engine.generate_batch(2)
    assert engine.status()["review"]["blocked"]["chapter"] == 1


def test_status_exposes_world_and_cognition(engine: Engine) -> None:
    status = engine.status()
    world = status["world"]
    assert set(world) >= {
        "locations",
        "present",
        "neighbors",
        "weather",
        "factions",
        "resources",
        "economy",
        "occluders",
    }
    assert world["weather"]["media"] == {"sight": 1.0, "sound": 1.0, "scent": 1.0}
    assert any(item["id"] for item in status["cognition"])
    assert status["review"]["floors"]["market"] > 0


def test_cognition_reports_distance_and_cover(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    rows = {item["id"]: item for item in engine.status()["cognition"]}
    assert rows["lao_zhou"]["distance"] == 3
    assert rows["lao_zhou"]["knowledge"] == {"known": False}
    engine._perception.remember("lin_mo", "lao_zhou", "第三码头", 0.0)
    updated = {item["id"]: item for item in engine.status()["cognition"]}
    assert updated["lao_zhou"]["knowledge"]["known"] is True
    assert updated["lao_zhou"]["knowledge"]["aware"] is True
