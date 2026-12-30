from __future__ import annotations

from dataclasses import replace

from novel_engine.config.schemas import (
    CharacterConfig,
    InstanceTemplateConfig,
    NarrationConfig,
)
from novel_engine.core.models import ActionResult
from novel_engine.core.rng import Rng
from novel_engine.expression.narration import Narrator
from novel_engine.narrative.instances import InstanceSystem
from novel_engine.narrative.traps import NarrativeTrapSystem
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.pov import PovManager


def test_authorial_intent_and_motif_urgency(engine: Engine) -> None:
    intent = engine.narrative.get_authorial_intent()
    assert intent["theme"]
    assert intent["motifs"]
    assert engine.narrative.get_action_motif_urgency("rest", [], 5) > 1.0
    assert engine.narrative.record_motif_action("rest", [], 5) == ["motif_counting"]


def test_emotion_curve(engine: Engine) -> None:
    assert engine.narrative.get_emotion(1)["emotion"] == "压抑"
    assert engine.narrative.get_emotion(5)["intensity"] == 0.9
    assert engine.narrative.get_emotion_modifier(5) == 0.76


def test_time_skip(engine: Engine) -> None:
    skip = engine.narrative.plan_time_skip(4, 5)
    assert skip is not None
    assert skip["span"]["days"] == 2
    assert "2天" in engine.narrative.render_time_skip(skip)
    before = engine.world.time.tick
    engine.narrative.sync_after_skip({"days": 2})
    assert engine.world.time.tick == before + 48


def test_scene_layer(engine: Engine) -> None:
    scene = engine.narrative.scenes.plan_scene(1, "lin_mo", None)
    assert scene.protagonist == "lin_mo"
    assert scene.status == "running"
    actions = [
        ActionResult(action_id="investigate", character_id="lin_mo", category="investigation")
        for _ in range(16)
    ]
    actions[-1].category = "combat"
    assert engine.narrative.scenes.check_completion(scene, actions, engine.blackboard)
    engine.narrative.scenes.write_exit(scene, actions, engine.blackboard)
    assert engine.blackboard.get("last_scene_exit.scene_id") == scene.scene_id


def test_narrative_traps(engine: Engine) -> None:
    board = engine.blackboard
    board.set("current_chapter", 3)
    board.set(
        "action_history",
        [
            {"character_id": "lin_mo", "action_id": "investigate", "category": "investigation"},
            {"character_id": "lin_mo", "action_id": "interrogate", "category": "dialogue"},
        ],
    )
    discoveries = engine.narrative.check_hidden_rules("lin_mo")
    assert any(item["rule_id"] == "hidden_rule_daughter" for item in discoveries)

    board.set("current_chapter", 2)
    traps = NarrativeTrapSystem(engine.bundle, board, Rng(seed=1))
    twist = traps.check_twists(
        ActionResult(action_id="confront_with_information", character_id="lin_mo", category="verbal_confrontation"),
        board,
    )
    assert twist is not None
    assert twist.event_id == "twist_wrench_not_weapon"

    board.set("current_chapter", 3)
    board.set("flags.knows_dock", True)
    betrayals = NarrativeTrapSystem(engine.bundle, board, Rng(seed=1)).check_betrayals(board)
    assert any(item["betrayal_id"] == "betrayal_pharmacist" for item in betrayals)


def test_instance_system(engine: Engine) -> None:
    template = InstanceTemplateConfig(
        instance_id="inst_test",
        instance_name="测试实例",
        difficulty=1,
        world_rules={
            "power_restriction": "all_powers_sealed",
            "map": {"locations": {"测试房间": {"connections": {}}}},
        },
        reward={"base": {"points": 100}},
    )
    bundle = replace(
        engine.bundle,
        instances={"inst_test": template},
        meta=engine.bundle.meta.model_copy(update={"instance_mode": True, "hub_location": "hub"}),
    )
    board = engine.blackboard
    system = InstanceSystem(bundle, board, Rng(seed=1))
    instance = system.generate_instance(1, [])
    assert instance["instance_id"].startswith("inst_test_")
    system.enter_instance(instance, board)
    assert board.get("flags.in_instance") is True
    assert board.get("flags.power_sealed") is True
    assert board.get("characters.lin_mo.current.location") == "测试房间"
    reward = system.settle(instance, "success", board)
    assert reward["points"] == 100
    assert board.get("flags.power_sealed") is False
    board.set("instances_completed", 3)
    assert system.next_difficulty(board) == 1


def test_narrator_reliability(engine: Engine) -> None:
    action = ActionResult(action_id="investigate", character_id="lin_mo")
    narrator = Narrator(engine.bundle, engine.blackboard)
    assert narrator.apply("他提起一只黑色行李箱。", action) == ""

    narration = NarrationConfig(
        reliability="biased",
        bias_source="mem_money",
        bias_rendering={"mem_money": "他试过了，没有用。"},
    )
    bundle = replace(
        engine.bundle,
        narrative=engine.bundle.narrative.model_copy(update={"narration": narration}),
    )
    engine.blackboard.set(
        "characters.lin_mo.known.memory",
        [{"memory_id": "mem_money", "triggered_chapter": 1}],
    )
    assert Narrator(bundle, engine.blackboard).apply("他开了枪。", action) == "他试过了，没有用。"


def test_multi_pov_priority(engine: Engine) -> None:
    second = CharacterConfig(
        id="lin_mo_2",
        name="林墨二",
        role="protagonist",
        behavior_tree_id="lin_mo_bt",
    )
    narrative = engine.bundle.narrative.model_copy(
        update={"chapter_modes": engine.bundle.narrative.chapter_modes.model_copy(update={"mode": "alternating"})}
    )
    bundle = replace(
        engine.bundle,
        characters={**engine.bundle.characters, "lin_mo_2": second},
        narrative=narrative,
    )
    pov = PovManager(bundle, engine.blackboard)
    assert pov.is_multi()
    assert pov.select(1) == "lin_mo"
    pov.record("lin_mo_2", 1)
    assert engine.blackboard.get("pov_history.lin_mo_2") == 1
