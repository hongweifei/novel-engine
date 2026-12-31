"""局势识别、场景认领与结果判定。"""

from __future__ import annotations

from novel_engine.core.action_categories import CONFRONTATION
from novel_engine.core.models import ActionResult
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.situation import (
    KIND_CALM,
    KIND_CLUE,
    KIND_COST,
    KIND_HOSTILE,
    KIND_THREAT,
    Situation,
    build_situation,
)


def context_of(engine: Engine):
    assert engine.runner is not None
    return engine.runner._context


def move_character(engine: Engine, character_id: str, location: str) -> None:
    engine.blackboard.set(f"characters.{character_id}.current.location", location)


def test_situation_reports_hostile_present(engine: Engine) -> None:
    context = context_of(engine)
    location = engine.blackboard.location("lin_mo")
    move_character(engine, "heijiake", location)
    context.relations.adjust("lin_mo", "heijiake", -70, engine.blackboard.sim_tick(), "测试")

    situation = build_situation(context, "lin_mo", 0)

    assert situation.kind == KIND_HOSTILE
    assert situation.actor == "heijiake"
    assert situation.actor_name == "黑夹克"
    assert situation.category == CONFRONTATION
    assert situation.obstacle == "hostile_present"
    assert "heijiake" in situation.participants


def test_situation_reports_moving_thread(engine: Engine) -> None:
    context = context_of(engine)
    engine.blackboard.set(
        "plans.lao_zhou",
        {
            "character_id": "lao_zhou",
            "goal_id": "goal_protect_daughter",
            "status": "active",
            "steps": [
                {
                    "index": 0,
                    "goal": "把货船开出码头",
                    "location": "第三码头",
                    "action_id": "travel",
                    "status": "pending",
                }
            ],
        },
    )

    situation = build_situation(context, "lin_mo", 0)

    assert situation.kind == KIND_THREAT
    assert situation.actor == "lao_zhou"
    assert situation.location == "第三码头"
    assert situation.thread_goal == "把货船开出码头"
    assert situation.category == "movement"


def test_situation_reports_fresh_clue(engine: Engine) -> None:
    context = context_of(engine)
    location = engine.blackboard.location("lin_mo")
    engine.blackboard.set(
        "characters.lin_mo.known.events",
        [
            {
                "event_id": "ev_clue",
                "type": "npc_action",
                "source": "lao_zhou",
                "location": location,
                "tick": engine.blackboard.sim_tick(),
                "content": "老周把一只铁箱推进仓库",
                "visibility": "public",
            }
        ],
    )

    situation = build_situation(context, "lin_mo", 0)

    assert situation.kind == KIND_CLUE
    assert situation.event == "老周把一只铁箱推进仓库"
    assert situation.actor == "lao_zhou"
    assert situation.category == "investigation"


def test_situation_reports_cost(engine: Engine) -> None:
    engine.blackboard.set("characters.lin_mo.current.hp", 20)
    situation = build_situation(context_of(engine), "lin_mo", 0)
    assert situation.kind == KIND_COST
    assert situation.obstacle == "cost"
    assert situation.category == "rest"


def test_situation_reports_calm(engine: Engine) -> None:
    engine.blackboard.set("characters.lin_mo.needs.need_truth.value", 90.0)
    engine.blackboard.set("characters.lin_mo.needs.need_safety.value", 90.0)
    engine.blackboard.set("characters.lin_mo.needs.need_fatigue.value", 90.0)

    situation = build_situation(context_of(engine), "lin_mo", 0)

    assert situation.kind == KIND_CALM
    assert situation.category == ""
    assert situation.obstacle == "none"


def test_scene_claims_goal_and_obstacle_from_situation(engine: Engine) -> None:
    situation = Situation(
        kind=KIND_HOSTILE,
        actor="heijiake",
        actor_name="黑夹克",
        location="第三码头",
        event="黑夹克在码头清点货箱",
        participants=["heijiake"],
        obstacle="hostile_present",
        category=CONFRONTATION,
        urgency=0.9,
    )

    scene = engine.narrative.scenes.plan_scene(1, "lin_mo", None, situation=situation)

    assert "黑夹克" in scene.goal
    assert "黑夹克" in scene.obstacle
    assert "heijiake" in scene.participants
    assert scene.situation["kind"] == KIND_HOSTILE


def test_outcome_reads_negotiation_result(engine: Engine) -> None:
    scene = engine.narrative.scenes.plan_scene(1, "lin_mo", None)
    failure = ActionResult(
        action_id="confront",
        character_id="lin_mo",
        category="confrontation",
        metadata={"negotiations": [{"success": False}]},
    )
    success = ActionResult(
        action_id="confront",
        character_id="lin_mo",
        category="confrontation",
        metadata={"negotiations": [{"success": True}]},
    )

    assert engine.narrative.scenes.outcome(scene, [failure]) == "failure"
    assert engine.narrative.scenes.outcome(scene, [success]) == "success"
    assert engine.narrative.scenes.check_completion(scene, [success, failure], engine.blackboard) is True


def test_outline_mode_disables_situation(engine: Engine) -> None:
    assert engine.bundle.narrative.chapter_source == "simulated"
    engine.bundle.narrative.chapter_source = "outline"

    engine.runner._refresh_situation("lin_mo")

    assert engine.runner._situation is None


def test_simulated_with_beats_keeps_outline(engine: Engine) -> None:
    engine.bundle.narrative.chapter_source = "simulated"
    engine.bundle.narrative.scene_settings.beats = True

    chapter = engine.generate_chapter()

    assert chapter.outline is not None
    assert engine.blackboard.get("current_beat_action") in {None, ""}


def test_chapter_claims_hostile_situation(engine: Engine) -> None:
    context = context_of(engine)
    location = engine.blackboard.location("lin_mo")
    move_character(engine, "heijiake", location)
    context.relations.adjust("lin_mo", "heijiake", -70, engine.blackboard.sim_tick(), "测试")

    chapter = engine.generate_chapter()

    scene = chapter.scenes[0]
    assert scene["situation"]["kind"] == KIND_HOSTILE
    assert "黑夹克" in scene["goal"]


def test_outline_mode_keeps_beat_pinning(engine: Engine) -> None:
    engine.bundle.narrative.chapter_source = "outline"
    engine.generate_chapter()
    assert engine.blackboard.get("current_beat_action")


def test_goal_progress_reaches_milestone(engine: Engine) -> None:
    assert engine.runner is not None
    goals = engine.runner._goals
    goals.add_progress("lin_mo", "goal_find_truth", 1.5)
    assert goals.progress("lin_mo", "goal_find_truth") == 1.5
    assert goals.milestone("lin_mo", "goal_find_truth") is False
    goals.add_progress("lin_mo", "goal_find_truth", 3)
    assert goals.milestone("lin_mo", "goal_find_truth") is True


def test_simulated_chapter_skips_outline(engine: Engine) -> None:
    engine.bundle.narrative.chapter_source = "simulated"

    chapter = engine.generate_chapter()

    assert chapter.outline is None
    assert engine.blackboard.get("current_beat_action") in {None, ""}
    assert chapter.scenes[0]["situation"]["kind"]


def test_simulated_chapter_records_commitments(engine: Engine) -> None:
    engine.bundle.narrative.chapter_source = "simulated"
    engine.generate_chapter()

    commitments = engine.blackboard.get("commitments") or []
    assert commitments
    assert {item["status"] for item in commitments} == {"resolved"}
