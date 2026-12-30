from __future__ import annotations

from pathlib import Path

from novel_engine.agency.plan import Plan, PlanStep
from novel_engine.config.repository import ConfigRepository
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.project import ProjectStore


def _engine(tmp_path: Path) -> Engine:
    engine = Engine(ConfigRepository(), ProjectStore(tmp_path / "agency"))
    engine.start("wuxia", new_book=True)
    return engine


def test_plan_has_three_steps(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    plan = engine._simulation._planner.plan("iron_judge", "goal_silence", 0)
    assert len(plan.steps) == 3
    assert plan.steps[0].action_id == "investigate"
    assert plan.steps[1].action_id == "travel"


def test_plan_executor_returns_step_action(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    plan = Plan(
        character_id="iron_judge",
        goal_id="goal_silence",
        steps=[PlanStep(index=0, goal="查探", action_id="investigate")],
    )
    action = engine._simulation._plan_executor.next_action("iron_judge", plan)
    assert action is not None
    assert action.action_id == "investigate"


def test_reaction_adjusts_relation(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    board = engine.blackboard
    board.set(
        "characters.su_wan.known.events",
        [
            {
                "event_id": "ev_1",
                "type": "combat",
                "source": "shen_luo",
                "target": "su_wan",
                "location": "药王谷",
                "tick": 1,
                "content": "沈落打了苏晚",
                "data": {"target": "su_wan", "category": "combat"},
            }
        ],
    )
    before = engine._relations.strength("shen_luo", "su_wan")
    engine._simulation._reactions.scan("su_wan")
    after = engine._relations.strength("shen_luo", "su_wan")
    assert after < before


def test_dialogue_profile_uses_relation(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    voices = engine._relations_voice.profiles("shen_luo", ["su_wan", "iron_judge"])
    assert voices
    assert any("苏晚" in voice.prompt_line() for voice in voices)
    assert any("铁面判官" in voice.prompt_line() for voice in voices)


def test_conversation_renders_without_llm(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    dialogue = engine._conversations.render("shen_luo", "su_wan", "interrogate", "断剑门")
    assert dialogue is not None
    assert dialogue.text
    assert engine.blackboard.get("npc_dialogues")
    stats = engine._conversations.stats()
    assert stats["template_fallbacks"] >= 1
    assert stats["llm_calls"] == 0


def test_plan_memory_prefers_successful_action(tmp_path: Path) -> None:
    from novel_engine.agency.memory import PlanOutcome

    engine = _engine(tmp_path)
    memory = engine._simulation._plan_memory
    memory.record(PlanOutcome("goal_silence", ["observe", "travel"], True, tick=1))
    memory.record(PlanOutcome("goal_silence", ["investigate", "travel"], False, tick=2))
    steps = memory.best_steps(
        "goal_silence",
        "force",
        [("查探", "investigate"), ("赶路", "travel")],
        ["investigate", "observe"],
    )
    assert steps[0][1] == "observe"


def test_perception_filters_by_distance(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    near = {"type": "npc_action", "location": "药王谷", "tick": 1, "visibility": "public"}
    far = {"type": "npc_action", "location": "断剑门", "tick": 1, "visibility": "public"}
    assert engine._perception._visible("su_wan", near)
    assert not engine._perception._visible("su_wan", far)


def test_plan_memory_transfers_between_goals(tmp_path: Path) -> None:
    from novel_engine.agency.memory import PlanOutcome

    engine = _engine(tmp_path)
    memory = engine._simulation._plan_memory
    memory.record(
        PlanOutcome(
            "goal_heal",
            ["heal", "rest"],
            True,
            category="protect",
            tick=1,
        )
    )
    steps = memory.best_steps(
        "goal_protect_daughter",
        "protect",
        [("问话", "interrogate"), ("调息", "rest")],
        ["interrogate", "heal"],
    )
    assert steps[0][1] == "heal"


def test_perception_uses_character_scent(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    engine.blackboard.set("characters.su_wan.current.location", "青石镇")
    engine.bundle.characters["su_wan"].perception = {
        "sight_range": 0,
        "hearing_range": 0,
        "scent_range": 1,
        "scent_types": ["blood"],
    }
    engine.bundle.world.world_map.locations["醉仙楼"].scent = True
    event = {
        "type": "npc_action",
        "location": "醉仙楼",
        "tick": 1,
        "scent": "blood",
        "visibility": "public",
    }
    assert engine._perception._visible("su_wan", event)
    engine.bundle.world.world_map.locations["醉仙楼"].scent = False
    assert not engine._perception._visible("su_wan", event)


def test_dialogue_uses_own_budget(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    snapshot = engine._budget.snapshot()
    assert snapshot["limits"]["dialogue"] >= 0


def test_goal_categories_from_text(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    planner = engine._simulation._planner
    assert planner.category("goal_silence", "iron_judge") == "force"
    assert planner.category("goal_heal", "su_wan") == "protect"
    assert planner.category("goal_sell_sword", "huo_san") == "deal"
    engine.bundle.characters["su_wan"].goals[0].category = "guard"
    assert planner.category("goal_heal", "su_wan") == "guard"


def test_scent_types_filter(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    engine.blackboard.set("characters.su_wan.current.location", "青石镇")
    engine.bundle.characters["su_wan"].perception = {
        "sight_range": 0,
        "hearing_range": 0,
        "scent_range": 1,
        "scent_types": ["blood"],
    }
    blood = {"type": "npc_action", "location": "醉仙楼", "tick": 1, "scent": "blood"}
    smoke = {"type": "npc_action", "location": "醉仙楼", "tick": 1, "scent": "smoke"}
    empty = {"type": "npc_action", "location": "醉仙楼", "tick": 1}
    assert engine._perception._visible("su_wan", blood)
    assert not engine._perception._visible("su_wan", smoke)
    assert not engine._perception._visible("su_wan", empty)


def test_budget_usage_reports_dialogue(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    usage = engine._budget.usage("dialogue")
    assert usage["limit"] >= 0
    assert usage["used"] == 0


def test_action_can_declare_custom_scent(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    engine.bundle.actions["investigate"].scent = "dragon"
    action = type("Action", (), {"action_id": "investigate", "category": "investigation"})()
    assert engine._simulation._scent(action) == "dragon"


def test_goal_learner_adjusts_weight() -> None:
    from novel_engine.agency.categories import GoalCategoryLearner

    bundle = ConfigRepository().load_stack("wuxia")
    learner = GoalCategoryLearner(bundle)
    protect = next(item for item in bundle.world.goal_categories if item.id == "protect")
    before = protect.keywords["活着"]
    updates = learner.learn()
    learner.apply(updates)
    after = protect.keywords["活着"]
    assert ("protect", "活着") in updates
    assert after > before
