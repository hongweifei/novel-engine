from __future__ import annotations

import pytest

from novel_engine.core.models import ActionResult
from novel_engine.errors import ConfigError
from novel_engine.expression.templates import TemplateContext
from novel_engine.orchestration.engine import Engine


def test_template_rendering(engine: Engine) -> None:
    action = ActionResult(
        action_id="confront_with_information",
        character_id="lin_mo",
        params={"char": "林墨", "target": "黑夹克"},
        style_tags=["confront", "information", "calm"],
        category="verbal_confrontation",
        render_mode="narrative",
        triggers_dialogue_manager=True,
        target_id="heijiake",
        scene={"location": "老周修车铺", "tension": 0.8},
    )
    text = engine.expression.render_action(action)
    assert "{" not in text
    assert "}" not in text
    assert "林墨" in text


def test_lexicon_rotation(engine: Engine) -> None:
    lexicon = engine.expression._lexicon
    values = {lexicon.get("confront_speech.calm") for _ in range(8)}
    assert len(values) > 1


def test_lexicon_by_type_uses_location_pool(engine: Engine) -> None:
    lexicon = engine.expression._lexicon
    assert lexicon.by_type("place_props", "dock") in engine.bundle.lexicon["place_props:dock"]
    assert lexicon.by_type("place_props", "unknown") in engine.bundle.lexicon["place_props:default"]


def test_lexicon_by_type_rejects_missing_pool(engine: Engine) -> None:
    with pytest.raises(ConfigError):
        engine.expression._lexicon.by_type("missing_pool", "dock")


def test_search_template_uses_location_props(engine: Engine) -> None:
    board = engine.blackboard
    assert board is not None
    board.set("characters.lin_mo.current.location", "第三码头")
    entry = next(
        item for item in engine.bundle.template_pool("search") if item.template_id == "search_01"
    )
    context = TemplateContext(
        action=ActionResult(
            action_id="search_place",
            character_id="lin_mo",
            params={"char": "林墨"},
            category="investigation",
        ),
        blackboard=board,
        character_id="lin_mo",
        location_type="dock",
    )
    text = engine.expression._templates.render(entry, context)
    assert "抽屉" not in text
    assert any(prop in text for prop in engine.bundle.lexicon["place_props:dock"])


def test_consistency_item_replacement(engine: Engine) -> None:
    action = ActionResult(
        action_id="confront_with_information",
        character_id="lin_mo",
        params={"char": "林墨", "target": "黑夹克"},
        style_tags=[],
        category="verbal_confrontation",
        render_mode="narrative",
        triggers_dialogue_manager=True,
        target_id="heijiake",
        scene={"location": "老周修车铺"},
    )
    result = engine.expression._consistency.validate("林墨握着扳手。", "lin_mo", action)
    assert "扳手" in result.text
    assert any("item_mismatch" in item for item in result.warnings)


def test_scene_consistency_warns_other_location_props(engine: Engine) -> None:
    from novel_engine.core.models import Scene

    engine.blackboard.set("characters.lin_mo.current.location", "第三码头")
    scene = Scene(
        scene_id="scene_prop",
        chapter=1,
        protagonist="lin_mo",
        goal="确认目标",
        obstacle="视线受阻",
        location="第三码头",
        participants=[],
    )
    action = ActionResult(
        action_id="investigate",
        character_id="lin_mo",
        params={"char": "林墨"},
        category="investigation",
        scene={"location": "第三码头"},
    )
    result = engine.expression._consistency.validate_scene(
        "林墨把工作台的抽屉拉开，摸到一张纸。", scene, [action]
    )
    assert any("prop_mismatch" in item for item in result.warnings)


def test_opening_hook_falls_back_to_pool(engine: Engine) -> None:
    hook = engine.expression.opening_hook(1, "保护在场的人", "现场有 2 人")
    assert hook in engine.bundle.narrative.scene_text.opening_hooks


def test_scene_frame_marks_revisit(engine: Engine) -> None:
    from novel_engine.core.models import Scene

    engine.blackboard.set(
        "scene_history",
        [{"scene_id": "scene_1_1", "location": "老周修车铺", "chapter": 1}],
    )
    scene = Scene(
        scene_id="scene_1_2",
        chapter=1,
        protagonist="lin_mo",
        goal="核对值班表缺掉的那一天",
        obstacle="现场有 2 人",
        location="老周修车铺",
    )
    templates = engine.bundle.narrative.scene_text.revisit_frame_templates
    expected = {
        template.format(
            time="夜",
            location="老周修车铺",
            protagonist="林墨",
            goal="核对值班表缺掉的那一天",
            obstacle="现场有 2 人",
        )
        for template in templates
    }
    assert engine.expression.scene_frame(scene, "夜") in expected


def test_voice_profile_uses_fingerprint(engine: Engine) -> None:
    from novel_engine.expression.scene_renderer import SceneRenderer

    character = engine.bundle.character("lin_mo")
    profile = SceneRenderer._voice_profile(character)
    assert "停顿了一下" not in profile
    assert "先说事实再下判断" in profile
    assert "短句陈述" in profile


def test_scene_opening_is_atmosphere_only(engine: Engine) -> None:
    opening = engine.expression.scene_opening("老周修车铺")
    assert opening
    assert "老周修车铺" not in opening


def test_scene_transition_rotates(engine: Engine) -> None:
    first = engine.expression.scene_transition("青石镇", "夜", "断剑门")
    second = engine.expression.scene_transition("青石镇", "夜", "断剑门")
    assert first != second


def test_scene_frame_bare_omits_time_and_place(engine: Engine) -> None:
    from novel_engine.core.models import Scene

    scene = Scene(
        scene_id="scene_bare",
        chapter=1,
        protagonist="lin_mo",
        goal="核对值班表缺掉的那一天",
        obstacle="现场有 2 人",
        location="第三码头",
    )
    frame = engine.expression.scene_frame(scene, "夜", bare=True)
    assert "夜" not in frame
    assert "第三码头" not in frame
    assert "核对值班表缺掉的那一天" in frame
