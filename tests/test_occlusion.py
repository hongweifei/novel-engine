from __future__ import annotations

import math

import pytest

from novel_engine.config.schemas import EffectConfig, OccluderConfig
from novel_engine.core.models import ActionResult
from novel_engine.errors import BlackboardError
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.patches import apply_diff
from novel_engine.world.occlusion import Drift, Occluder, Opening, _crossing

CROWD = {"sight": 1.0, "sound": 0.25, "scent": 0.15}


def _layout(engine: Engine) -> None:
    locations = engine.bundle.world.world_map.locations
    locations["第三码头"].x = 0.0
    locations["第三码头"].y = 0.0
    locations["废弃仓库"].x = 10.0
    locations["废弃仓库"].y = 0.0
    engine._world.map.reload()


def _blocker(engine: Engine) -> None:
    engine._world.place_occluder(
        "crowd",
        x=5.0,
        y=0.0,
        length=2,
        width=2,
        height=2.0,
        base=0.0,
        opacity=CROWD,
    )


def test_opaque_occluder_blocks_sight(engine: Engine) -> None:
    _layout(engine)
    _blocker(engine)
    assert engine._world.map.attenuation("第三码头", "废弃仓库", "sight") == 0.0
    assert not engine._world.map.visible_between("第三码头", "废弃仓库")


def test_sound_keeps_its_own_opacity(engine: Engine) -> None:
    _layout(engine)
    _blocker(engine)
    assert engine._world.map.attenuation("第三码头", "废弃仓库", "sound") == 0.75
    assert engine._world.map.signal("第三码头", "废弃仓库", "sound") == 0.75


def test_partial_opacity_scales_signal(engine: Engine) -> None:
    _layout(engine)
    _blocker(engine)
    engine._world.shade_occluder("crowd", "sound", 0.5)
    assert engine._world.map.signal("第三码头", "废弃仓库", "sound") == 0.5


def test_low_occluder_does_not_block_tall_observer(engine: Engine) -> None:
    _layout(engine)
    engine._world.place_occluder(
        "crate",
        x=5.0,
        y=0.0,
        length=2,
        width=2,
        height=0.5,
        base=0.0,
        opacity=CROWD,
    )
    assert engine._world.map.attenuation("第三码头", "废弃仓库", "sight", 1.6, 1.6) == 1.0
    assert engine._world.map.attenuation("第三码头", "废弃仓库", "sight", 0.2, 0.2) == 0.0


def test_occluder_at_endpoint_does_not_block(engine: Engine) -> None:
    _layout(engine)
    engine._world.place_occluder(
        "crowd",
        x=0.0,
        y=0.0,
        length=2,
        width=2,
        height=2.0,
        base=0.0,
        opacity=CROWD,
    )
    assert engine._world.map.attenuation("第三码头", "废弃仓库", "sight") == 1.0


def test_move_occluder_restores_sight(engine: Engine) -> None:
    _layout(engine)
    _blocker(engine)
    engine._world.move_occluder("crowd", 5.0, 9.0)
    assert engine._world.map.visible_between("第三码头", "废弃仓库")


def test_remove_occluder_restores_sight(engine: Engine) -> None:
    _layout(engine)
    _blocker(engine)
    engine._world.remove_occluder("crowd")
    assert engine._world.map.visible_between("第三码头", "废弃仓库")


def test_occluder_state_replacement_invalidates_cache(engine: Engine) -> None:
    _layout(engine)
    _blocker(engine)
    assert engine._world.map.occlusion.all()
    engine.blackboard.set("world.occluders", [])
    assert engine._world.map.occlusion.all() == ()


def test_config_occluders_apply_without_blackboard(engine: Engine) -> None:
    _layout(engine)
    engine.bundle.world.occluders = [
        OccluderConfig(
            occluder_id="gate",
            x=5.0,
            y=0.0,
            radius=1.0,
            height=2.0,
            opacity=dict(CROWD),
        )
    ]
    assert engine._world.map.occlusion.all()[0].occluder_id == "gate"
    assert engine._world.map.attenuation("第三码头", "废弃仓库", "sight") == 0.0


def test_occlusion_report_from_perception(engine: Engine) -> None:
    _layout(engine)
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine.blackboard.set("in_game_time.phase", "昼")
    _blocker(engine)
    report = engine._perception.occlusion("lao_zhou", "废弃仓库")
    assert report["within"] is True
    assert report["sight"] == 0.0
    assert report["sound"] == 0.75
    assert report["blockers"] == ["crowd"]


def test_occlusion_report_omits_distant_targets(engine: Engine) -> None:
    _layout(engine)
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    report = engine._perception.occlusion("lao_zhou", "警局")
    assert report["within"] is False
    assert report["sight"] == 0.0
    assert report["blockers"] == []


def test_occluders_merge_by_id() -> None:
    base = [{"occluder_id": "crowd", "x": 0.0}, {"occluder_id": "gate", "x": 4.0}]
    patch = [{"occluder_id": "cart", "x": 8.0}]
    merged = apply_diff({"world": {"occluders": base}}, {"world": {"occluders": patch}})
    assert [item["occluder_id"] for item in merged["world"]["occluders"]] == ["crowd", "gate", "cart"]


def test_occluder_without_id_fails(engine: Engine) -> None:
    engine.blackboard.set("world.occluders", [{"x": 1.0}])
    with pytest.raises(BlackboardError, match="occluder_id"):
        engine._world.map.occlusion.all()


def test_non_object_occluder_fails(engine: Engine) -> None:
    engine.blackboard.set("world.occluders", ["crowd"])
    with pytest.raises(BlackboardError, match="对象"):
        engine._world.map.occlusion.all()


def test_non_object_opacity_fails(engine: Engine) -> None:
    engine.blackboard.set("world.occluders", [{"occluder_id": "crowd", "opacity": 1.0}])
    with pytest.raises(BlackboardError, match="opacity"):
        engine._world.map.occlusion.all()


def test_unknown_occluder_fails(engine: Engine) -> None:
    with pytest.raises(BlackboardError, match="遮蔽体不存在"):
        engine._world.map.move_occluder("crowd", 1.0, 1.0)
    with pytest.raises(BlackboardError, match="遮蔽体不存在"):
        engine._world.map.occlusion.get("crowd")


def test_transparent_medium_does_not_block(engine: Engine) -> None:
    _layout(engine)
    engine._world.place_occluder(
        "crowd",
        x=5.0,
        y=0.0,
        length=2,
        width=2,
        height=2.0,
        base=0.0,
        opacity={"sight": 0.0},
    )
    assert engine._world.map.attenuation("第三码头", "废弃仓库", "sight") == 1.0
    assert engine._world.map.blockers("第三码头", "废弃仓库", "sight") == ()


def test_occlusion_close_removes_listeners(engine: Engine) -> None:
    engine._world.map.close()
    assert engine.blackboard.listener_count("world.occluders") == 0


def _drift(engine: Engine, **overrides: object) -> None:
    engine.blackboard.set("sim_tick", 0.0)
    options = {
        "length": 1.0,
        "width": 1.0,
        "height": 2.0,
        "base": 0.0,
        "opacity": CROWD,
        "path": ((5.0, 0.0), (5.0, 30.0)),
        "speed": 5.0,
    }
    options.update(overrides)
    engine._world.place_occluder("cart", 5.0, 0.0, **options)


def test_drift_moves_occluder_along_path(engine: Engine) -> None:
    _layout(engine)
    _drift(engine)
    assert engine._world.map.occlusion.get("cart").y == 0.0
    engine.blackboard.set("sim_tick", 1.0)
    assert engine._world.map.occlusion.get("cart").y == 5.0


def test_drift_position_comes_from_total_elapsed(engine: Engine) -> None:
    _layout(engine)
    _drift(engine)
    engine._world.tick(1)
    engine._world.tick(2)
    assert engine._world.map.occlusion.get("cart").y == 15.0


def test_drift_stops_at_last_point(engine: Engine) -> None:
    _layout(engine)
    _drift(engine)
    engine.blackboard.set("sim_tick", 10.0)
    assert engine._world.map.occlusion.get("cart").y == 30.0


def test_drift_loops_back_to_start(engine: Engine) -> None:
    _layout(engine)
    _drift(engine, loop=True)
    engine.blackboard.set("sim_tick", 6.0)
    assert engine._world.map.occlusion.get("cart").y == 0.0


def test_move_clears_drift(engine: Engine) -> None:
    _layout(engine)
    _drift(engine)
    engine._world.move_occluder("cart", 1.0, 1.0)
    engine.blackboard.set("sim_tick", 5.0)
    assert engine._world.map.occlusion.get("cart").x == 1.0


def test_occluder_expires_after_lifetime(engine: Engine) -> None:
    _layout(engine)
    _drift(engine, lifetime=2.0)
    engine.blackboard.set("sim_tick", 1.0)
    assert engine._world.map.occlusion.get("cart").occluder_id == "cart"
    engine.blackboard.set("sim_tick", 2.0)
    assert engine._world.map.occlusion.all() == ()


def test_expired_occluder_stops_blocking(engine: Engine) -> None:
    _layout(engine)
    _drift(engine, lifetime=2.0)
    assert not engine._world.map.visible_between("第三码头", "废弃仓库")
    engine.blackboard.set("sim_tick", 2.0)
    assert engine._world.map.visible_between("第三码头", "废弃仓库")


def test_advance_reports_removed_occluders(engine: Engine) -> None:
    _layout(engine)
    _drift(engine, lifetime=1.0, label="货车")
    engine.blackboard.set("sim_tick", 1.0)
    assert engine._world.map.occlusion.advance(1.0) == (("cart", "货车", ""),)
    assert engine._world.map.occlusion.advance(1.0) == ()


def test_world_tick_broadcasts_expiry(engine: Engine) -> None:
    _layout(engine)
    _drift(engine, lifetime=1.0, label="货车", location="第三码头")
    engine._world.tick(1)
    events = [item for item in engine.blackboard.get("world_events", []) if item["type"] == "occluder_gone"]
    assert [(item["content"], item["location"]) for item in events] == [("货车消失了", "第三码头")]
    assert engine._world.map.occlusion.raw() == ()


def test_drift_path_effect_replaces_path(engine: Engine) -> None:
    _layout(engine)
    _drift(engine)
    engine.bundle.actions["investigate"].completion_effects.append(
        EffectConfig(type="drift_occluder", key="cart", path=[[5.0, 0.0], [0.0, 0.0]], speed=10.0)
    )
    action = ActionResult("investigate", "lin_mo", category="investigation")
    engine._simulation._executor._apply_effects(action, "lin_mo")
    engine.blackboard.set("sim_tick", 0.0)
    assert engine._world.map.occlusion.get("cart").y == 0.0
    engine.blackboard.set("sim_tick", 0.25)
    assert engine._world.map.occlusion.get("cart").x == 2.5


def test_place_occluder_effect_writes_state(engine: Engine) -> None:
    _layout(engine)
    engine.bundle.actions["investigate"].completion_effects.append(
        EffectConfig(
            type="place_occluder",
            key="crowd",
            x=5.0,
            y=0.0,
            opacity=dict(CROWD),
            label="人群",
            lifetime=3.0,
        )
    )
    action = ActionResult("investigate", "lin_mo", category="investigation")
    engine._simulation._executor._apply_effects(action, "lin_mo")
    assert engine._world.map.occlusion.get("crowd").label == "人群"
    assert engine._world.map.attenuation("第三码头", "废弃仓库", "sight") == 0.0


def test_place_occluder_effect_requires_key(engine: Engine) -> None:
    engine.bundle.actions["investigate"].completion_effects.append(EffectConfig(type="place_occluder", x=1.0))
    action = ActionResult("investigate", "lin_mo", category="investigation")
    with pytest.raises(BlackboardError, match="key"):
        engine._simulation._executor._apply_effects(action, "lin_mo")


def test_drift_occluder_effect_requires_path(engine: Engine) -> None:
    engine.bundle.actions["investigate"].completion_effects.append(EffectConfig(type="drift_occluder", key="cart"))
    action = ActionResult("investigate", "lin_mo", category="investigation")
    with pytest.raises(BlackboardError, match="path"):
        engine._simulation._executor._apply_effects(action, "lin_mo")


def test_single_point_drift_stays_in_place() -> None:
    drift = Drift(path=((3.0, 4.0),), speed=5.0)
    assert drift.position(9.0) == (3.0, 4.0)


def test_zero_speed_drift_stays_in_place() -> None:
    drift = Drift(path=((0.0, 0.0), (10.0, 0.0)), speed=0.0)
    assert drift.position(9.0) == (0.0, 0.0)


def test_degenerate_drift_stays_at_start() -> None:
    drift = Drift(path=((2.0, 2.0), (2.0, 2.0)), speed=5.0)
    assert drift.position(9.0) == (2.0, 2.0)


def test_empty_drift_path_fails() -> None:
    with pytest.raises(BlackboardError, match="漂移路径不能为空"):
        Drift(path=()).position(0.0)


def test_non_object_drift_fails() -> None:
    with pytest.raises(BlackboardError, match="漂移必须是对象"):
        Drift.from_dict([[0.0, 0.0]])


def test_drift_without_points_fails() -> None:
    with pytest.raises(BlackboardError, match="漂移路径不能为空"):
        Drift.from_dict({"path": []})


def test_drift_round_trip() -> None:
    drift = Drift(path=((0.0, 0.0), (4.0, 0.0)), speed=2.0, loop=True)
    restored = Drift.from_dict(drift.to_dict())
    assert restored == drift
    assert restored.position(3.0) == drift.position(3.0)


def _duel(engine: Engine) -> None:
    """两个角色站在同一地点，中间隔着十步。"""
    _layout(engine)
    for character_id, x in (("lao_zhou", 0.0), ("heijiake", 10.0)):
        engine.blackboard.set(f"characters.{character_id}.current.location", "第三码头")
        engine.blackboard.set(f"characters.{character_id}.current.x", x)
        engine.blackboard.set(f"characters.{character_id}.current.y", 0.0)


def test_cover_is_zero_without_occluders(engine: Engine) -> None:
    _duel(engine)
    assert engine._world.map.cover("lao_zhou", "heijiake") == 0.0


def test_cover_full_behind_wide_occluder(engine: Engine) -> None:
    _duel(engine)
    engine._world.place_occluder(
        "wall",
        x=5.0,
        y=0.0,
        length=8,
        width=8,
        height=2.0,
        base=0.0,
        opacity={"sight": 1.0},
    )
    assert engine._world.map.cover("lao_zhou", "heijiake") == 1.0


def test_cover_partial_for_raised_occluder(engine: Engine) -> None:
    _duel(engine)
    engine._world.place_occluder(
        "banner",
        x=5.0,
        y=0.0,
        length=0.1,
        width=0.1,
        height=0.7,
        base=1.0,
        opacity={"sight": 1.0},
    )
    cover = engine._world.map.cover("lao_zhou", "heijiake")
    assert 0.0 < cover < 1.0


def test_cover_zero_when_occluder_off_line(engine: Engine) -> None:
    _duel(engine)
    engine._world.place_occluder(
        "crate",
        x=5.0,
        y=10.0,
        length=2,
        width=2,
        height=2.0,
        base=0.0,
        opacity={"sight": 1.0},
    )
    assert engine._world.map.cover("lao_zhou", "heijiake") == 0.0


def test_cover_combines_several_occluders(engine: Engine) -> None:
    _duel(engine)
    engine._world.place_occluder(
        "banner",
        x=5.0,
        y=-0.06,
        length=0.1,
        width=0.1,
        height=2.0,
        base=0.0,
        opacity={"sight": 1.0},
    )
    single = engine._world.map.cover("lao_zhou", "heijiake")
    engine._world.place_occluder(
        "awning",
        x=5.0,
        y=0.06,
        length=0.1,
        width=0.1,
        height=2.0,
        base=0.0,
        opacity={"sight": 1.0},
    )
    combined = engine._world.map.cover("lao_zhou", "heijiake")
    assert 0.0 < single < combined < 1.0


def test_overlapping_occluders_do_not_double_count(engine: Engine) -> None:
    _duel(engine)
    for occluder_id, distance in (("near", 3.0), ("far", 7.0)):
        engine._world.place_occluder(
            occluder_id,
            x=distance,
            y=0.0,
            length=0.1,
            width=0.1,
            height=2.0,
            base=0.0,
            opacity={"sight": 1.0},
        )
        single = engine._world.map.cover("lao_zhou", "heijiake")
        assert 0.0 < single < 1.0
    both = engine._world.map.cover("lao_zhou", "heijiake")
    assert both == pytest.approx(single, abs=1e-6)


def test_cover_uses_character_coordinates(engine: Engine) -> None:
    _duel(engine)
    engine._world.place_occluder(
        "crowd",
        x=5.0,
        y=0.0,
        length=2,
        width=2,
        height=2.0,
        base=0.0,
        opacity={"sight": 1.0},
    )
    assert engine._world.map.cover("lao_zhou", "heijiake") == 1.0
    engine.blackboard.set("characters.heijiake.current.x", 0.0)
    engine.blackboard.set("characters.heijiake.current.y", 10.0)
    assert engine._world.map.cover("lao_zhou", "heijiake") == 0.0


def test_cover_report_includes_coverage(engine: Engine) -> None:
    _layout(engine)
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine.blackboard.set("characters.lao_zhou.current.x", 0.0)
    engine.blackboard.set("characters.lao_zhou.current.y", 0.0)
    engine.blackboard.set("in_game_time.phase", "昼")
    engine._world.place_occluder(
        "crowd",
        x=5.0,
        y=0.0,
        length=8,
        width=8,
        height=2.0,
        base=0.0,
        opacity={"sight": 1.0},
    )
    report = engine._perception.occlusion("lao_zhou", "废弃仓库")
    assert report["coverage"] == 1.0
    assert report["sight"] == 0.0


def _sight_only(engine: Engine) -> None:
    engine.bundle.world.weather.enabled = False
    engine.bundle.world.world_map.locations["第三码头"].connections["废弃仓库"] = 1
    engine.bundle.world.world_map.locations["废弃仓库"].connections["第三码头"] = 1
    engine._world.map.reload()
    engine.bundle.world.perception.update({"hearing_range": 0, "scent_range": 0, "night_penalty": 0})
    engine.bundle.characters["lao_zhou"].perception = {}
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine.blackboard.set("characters.lao_zhou.current.x", 0.0)
    engine.blackboard.set("characters.lao_zhou.current.y", 0.0)
    engine.blackboard.set("characters.heijiake.current.location", "废弃仓库")
    engine.blackboard.set("characters.heijiake.current.x", 10.0)
    engine.blackboard.set("characters.heijiake.current.y", 0.0)
    engine.blackboard.set("characters.lao_zhou.current.alertness", 1.0)
    engine.blackboard.set("in_game_time.phase", "昼")
    engine._perception.reload()


def _banner(engine: Engine, opacity: float) -> None:
    engine._world.place_occluder(
        "banner",
        x=3.0,
        y=0.0,
        length=1.0,
        width=1.0,
        height=0.5,
        base=1.2,
        opacity={"sight": opacity},
    )


EVENT = {"type": "npc_action", "source": "heijiake", "location": "废弃仓库", "loudness": 1.0}


def test_open_sight_is_visible(engine: Engine) -> None:
    _layout(engine)
    _sight_only(engine)
    assert engine._perception._visible("lao_zhou", EVENT)


def test_cover_reduces_clarity(engine: Engine) -> None:
    _layout(engine)
    _sight_only(engine)
    _banner(engine, 1.0)
    assert engine._perception._visible("lao_zhou", EVENT) is False


def test_opacity_weights_coverage(engine: Engine) -> None:
    _layout(engine)
    _sight_only(engine)
    _banner(engine, 0.5)
    assert engine._perception._visible("lao_zhou", EVENT)


def test_scene_state_reports_cover(engine: Engine) -> None:
    from novel_engine.world.scene_state import build_scene_state

    _duel(engine)
    engine._world.place_occluder(
        "crowd",
        x=5.0,
        y=0.0,
        length=8,
        width=8,
        height=2.0,
        base=0.0,
        opacity={"sight": 1.0},
    )
    engine.blackboard.set("scene.target", "heijiake")
    scene = build_scene_state(engine.bundle, engine.blackboard, engine._world, "lao_zhou")
    assert scene["cover"] == 1.0


def _hostile(engine: Engine) -> ActionResult:
    return ActionResult("investigate", "lao_zhou", category="investigation", target_id="heijiake")


def test_concealed_action_stays_silent(engine: Engine) -> None:
    _duel(engine)
    engine._world.place_occluder(
        "crowd",
        x=5.0,
        y=0.0,
        length=8,
        width=8,
        height=2.0,
        base=0.0,
        opacity={"sight": 1.0},
    )
    action = _hostile(engine)
    engine._simulation._executor._apply_effects(action, "lao_zhou")
    events = [item for item in engine.blackboard.get("world_events", []) if item["type"] == "action_visible"]
    assert events == []
    assert action.metadata["cover"] == 1.0


def test_open_action_is_broadcast(engine: Engine) -> None:
    _duel(engine)
    action = _hostile(engine)
    engine._simulation._executor._apply_effects(action, "lao_zhou")
    events = [item for item in engine.blackboard.get("world_events", []) if item["type"] == "action_visible"]
    assert len(events) == 1
    assert "cover" not in action.metadata


def test_partial_cover_still_broadcasts(engine: Engine) -> None:
    _duel(engine)
    engine._world.place_occluder(
        "banner",
        x=5.0,
        y=0.0,
        length=0.1,
        width=0.1,
        height=0.7,
        base=1.0,
        opacity={"sight": 1.0},
    )
    action = _hostile(engine)
    engine._simulation._executor._apply_effects(action, "lao_zhou")
    events = [item for item in engine.blackboard.get("world_events", []) if item["type"] == "action_visible"]
    assert len(events) == 1
    assert 0.0 < action.metadata["cover"] < 1.0


def _axis_pair(engine: Engine) -> None:
    """两个角色沿南北方向相隔十步。"""
    _layout(engine)
    for character_id, y in (("lao_zhou", 0.0), ("heijiake", 10.0)):
        engine.blackboard.set(f"characters.{character_id}.current.location", "第三码头")
        engine.blackboard.set(f"characters.{character_id}.current.x", 0.0)
        engine.blackboard.set(f"characters.{character_id}.current.y", y)


def test_crossing_returns_interval() -> None:
    occluder = Occluder(
        occluder_id="wall",
        x=2.0,
        y=5.0,
        length=8.0,
        width=0.4,
        orientation=90.0,
        height=2.0,
        base=0.0,
    )
    crossing = _crossing(occluder, (0.0, 0.0), (0.0, 10.0))
    assert crossing is not None
    assert 0.0 < crossing[0] < crossing[1] < 1.0


def test_crossing_rotates_with_orientation() -> None:
    occluder = Occluder(
        occluder_id="wall",
        x=2.0,
        y=5.0,
        length=8.0,
        width=0.4,
        orientation=0.0,
        height=2.0,
        base=0.0,
    )
    assert _crossing(occluder, (0.0, 0.0), (0.0, 10.0)) is None


def test_crossing_rejects_endpoint_inside() -> None:
    occluder = Occluder(
        occluder_id="crowd",
        x=0.0,
        y=5.0,
        length=2.0,
        width=2.0,
        height=2.0,
        base=0.0,
    )
    assert _crossing(occluder, (0.0, 5.0), (0.0, 10.0)) is None


def test_crossing_rejects_disjoint_segment() -> None:
    occluder = Occluder(
        occluder_id="crowd",
        x=8.0,
        y=5.0,
        length=2.0,
        width=2.0,
        height=2.0,
        base=0.0,
    )
    assert _crossing(occluder, (0.0, 0.0), (0.0, 10.0)) is None


def test_orientation_decides_crossing(engine: Engine) -> None:
    _axis_pair(engine)
    engine._world.place_occluder(
        "wall",
        x=2.0,
        y=5.0,
        length=8.0,
        width=0.4,
        orientation=0.0,
        height=2.0,
        opacity={"sight": 1.0},
    )
    assert engine._world.map.cover("lao_zhou", "heijiake") == 0.0
    engine._world.place_occluder(
        "wall",
        x=2.0,
        y=5.0,
        length=8.0,
        width=0.4,
        orientation=90.0,
        height=2.0,
        opacity={"sight": 1.0},
    )
    assert engine._world.map.cover("lao_zhou", "heijiake") == 1.0


def test_orientation_changes_cover(engine: Engine) -> None:
    _axis_pair(engine)
    engine._world.place_occluder(
        "panel",
        x=0.0,
        y=5.0,
        length=2.0,
        width=0.1,
        orientation=0.0,
        height=2.0,
        opacity={"sight": 1.0},
    )
    facing = engine._world.map.cover("lao_zhou", "heijiake")
    engine._world.place_occluder(
        "panel",
        x=0.0,
        y=5.0,
        length=2.0,
        width=0.1,
        orientation=90.0,
        height=2.0,
        opacity={"sight": 1.0},
    )
    sideways = engine._world.map.cover("lao_zhou", "heijiake")
    assert 0.0 < facing < 1.0
    assert sideways == 1.0


def test_extent_must_be_positive(engine: Engine) -> None:
    with pytest.raises(BlackboardError, match="长宽必须大于零"):
        engine._world.place_occluder("crowd", x=0.0, y=0.0, length=0.0)
    with pytest.raises(BlackboardError, match="长宽必须大于零"):
        engine._world.place_occluder("crowd", x=0.0, y=0.0, width=-1.0)


def test_extent_must_be_number(engine: Engine) -> None:
    engine.blackboard.set("world.occluders", [{"occluder_id": "crowd", "length": "长"}])
    with pytest.raises(BlackboardError, match="必须是数字"):
        engine._world.map.occlusion.all()


def test_place_occluder_effect_sets_orientation(engine: Engine) -> None:
    _axis_pair(engine)
    engine.bundle.actions["investigate"].completion_effects.append(
        EffectConfig(
            type="place_occluder",
            key="wall",
            x=2.0,
            y=5.0,
            length=8.0,
            width=0.4,
            orientation=90.0,
            opacity={"sight": 1.0},
        )
    )
    action = ActionResult("investigate", "lao_zhou", category="investigation")
    engine._simulation._executor._apply_effects(action, "lao_zhou")
    occluder = engine._world.map.occlusion.get("wall")
    assert occluder.orientation == 90.0
    assert occluder.length == 8.0
    assert occluder.width == 0.4


def test_placement_is_stable(engine: Engine) -> None:
    _layout(engine)
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    first = engine._world.map.point("lao_zhou")
    assert engine._world.map.point("lao_zhou") == first
    assert engine._world.map.placement("lao_zhou", "第三码头") == first


def test_placement_differs_between_characters(engine: Engine) -> None:
    _layout(engine)
    for character_id in ("lao_zhou", "heijiake"):
        engine.blackboard.set(f"characters.{character_id}.current.location", "第三码头")
    assert engine._world.map.point("lao_zhou") != engine._world.map.point("heijiake")


def test_placement_uses_location_radius(engine: Engine) -> None:
    _layout(engine)
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    point = engine._world.map.point("lao_zhou")
    assert point is not None
    assert math.hypot(point[0], point[1]) == pytest.approx(3.0)


def test_zero_placement_radius_sits_at_center(engine: Engine) -> None:
    _layout(engine)
    engine.bundle.world.world_map.locations["第三码头"].placement_radius = 0.0
    engine._world.map.reload()
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    assert engine._world.map.point("lao_zhou") == (0.0, 0.0)


def test_explicit_coordinates_win(engine: Engine) -> None:
    _layout(engine)
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine.blackboard.set("characters.lao_zhou.current.x", 7.0)
    engine.blackboard.set("characters.lao_zhou.current.y", -2.0)
    assert engine._world.map.point("lao_zhou") == (7.0, -2.0)


def test_placement_enables_same_location_cover(engine: Engine) -> None:
    _layout(engine)
    for character_id in ("lao_zhou", "heijiake"):
        engine.blackboard.set(f"characters.{character_id}.current.location", "第三码头")
        engine.blackboard.delete(f"characters.{character_id}.current.x")
        engine.blackboard.delete(f"characters.{character_id}.current.y")
    first = engine._world.map.point("lao_zhou")
    second = engine._world.map.point("heijiake")
    assert first is not None and second is not None
    distance = math.hypot(second[0] - first[0], second[1] - first[1])
    assert distance > 0.0
    orientation = math.degrees(math.atan2(second[0] - first[0], second[1] - first[1])) % 360.0
    engine._world.place_occluder(
        "wall",
        x=(first[0] + second[0]) * 0.5,
        y=(first[1] + second[1]) * 0.5,
        length=0.2,
        width=distance * 2.0,
        orientation=orientation,
        height=2.0,
        base=0.0,
        opacity={"sight": 1.0},
    )
    assert engine._world.map.cover("lao_zhou", "heijiake") == 1.0


def _door(engine: Engine, **overrides: object) -> None:
    options: dict[str, object] = {"width": 2.0, "offset": 0.0, "bottom": 0.0, "height": 2.0}
    options.update(overrides)
    engine._world.place_occluder(
        "gate",
        x=5.0,
        y=0.0,
        length=8.0,
        width=0.4,
        height=2.0,
        base=0.0,
        opacity={"sight": 1.0},
        openings=(Opening(**options),),
    )


def test_opening_lets_ray_through(engine: Engine) -> None:
    _duel(engine)
    _door(engine)
    assert engine._world.map.attenuation("lao_zhou", "heijiake", "sight") == 1.0
    assert engine._world.map.visible_between("第三码头", "废弃仓库")


def test_opening_cuts_coverage(engine: Engine) -> None:
    _duel(engine)
    _door(engine, width=0.05, bottom=0.9, height=1.0)
    cover = engine._world.map.cover("lao_zhou", "heijiake")
    assert 0.0 < cover < 1.0


def test_opening_below_eye_does_not_help(engine: Engine) -> None:
    _duel(engine)
    _door(engine, width=2.0, bottom=0.0, height=0.5)
    assert engine._world.map.attenuation("lao_zhou", "heijiake", "sight") == 0.0
    assert not engine._world.map.visible_between("第三码头", "废弃仓库")


def test_opening_survives_state_round_trip(engine: Engine) -> None:
    _duel(engine)
    _door(engine, width=1.5, offset=0.5, bottom=0.2, height=1.8)
    stored = engine.blackboard.get("world.occluders")[0]["openings"][0]
    assert stored == {"width": 1.5, "offset": 0.5, "bottom": 0.2, "height": 1.8}
    assert engine._world.map.occlusion.get("gate").openings[0].width == 1.5


def test_opening_must_be_positive(engine: Engine) -> None:
    with pytest.raises(BlackboardError, match="大于零"):
        engine._world.place_occluder("gate", x=0.0, y=0.0, openings=(Opening(width=0.0),))


def test_stacked_occluders_multiply_transmission(engine: Engine) -> None:
    _duel(engine)
    for occluder_id in ("front", "back"):
        engine._world.place_occluder(
            occluder_id,
            x=5.0,
            y=0.0,
            length=2.0,
            width=2.0,
            height=2.0,
            base=0.0,
            opacity={"sight": 0.5},
        )
    assert engine._world.map.cover("lao_zhou", "heijiake") == pytest.approx(0.75)


def test_place_occluder_effect_writes_openings(engine: Engine) -> None:
    from novel_engine.config.schemas import OpeningConfig

    _duel(engine)
    engine.bundle.actions["investigate"].completion_effects.append(
        EffectConfig(
            type="place_occluder",
            key="gate",
            x=5.0,
            y=0.0,
            length=8.0,
            width=0.4,
            height=2.0,
            opacity={"sight": 1.0},
            openings=[OpeningConfig(width=2.0)],
        )
    )
    action = ActionResult("investigate", "lao_zhou", category="investigation")
    engine._simulation._executor._apply_effects(action, "lao_zhou")
    assert engine._world.map.occlusion.get("gate").openings[0].width == 2.0
    assert engine._world.map.visible_between("第三码头", "废弃仓库")


def _hostile_turn(engine: Engine, actor: str, target: str) -> object:
    from novel_engine.orchestration.resolver import PlannedTurn

    return PlannedTurn(
        character_id=actor,
        priority=1,
        action=ActionResult("investigate", actor, category="combat", target_id=target),
        plan=None,
        arbitration=None,
        scene={},
    )


def test_fully_concealed_target_cannot_be_locked(engine: Engine) -> None:
    _duel(engine)
    engine._world.place_occluder(
        "wall",
        x=5.0,
        y=0.0,
        length=8.0,
        width=8.0,
        height=2.0,
        base=0.0,
        opacity={"sight": 1.0},
    )
    reason = engine._simulation._acquire(_hostile_turn(engine, "lao_zhou", "heijiake"))
    assert reason == "目标被遮蔽，无法锁定"


def test_open_target_can_be_locked(engine: Engine) -> None:
    _duel(engine)
    assert engine._simulation._acquire(_hostile_turn(engine, "lao_zhou", "heijiake")) is None


def test_partial_cover_can_be_locked(engine: Engine) -> None:
    _duel(engine)
    engine._world.place_occluder(
        "banner",
        x=5.0,
        y=0.0,
        length=0.1,
        width=0.1,
        height=0.7,
        base=1.0,
        opacity={"sight": 1.0},
    )
    assert 0.0 < engine._world.map.cover("lao_zhou", "heijiake") < 1.0
    assert engine._simulation._acquire(_hostile_turn(engine, "lao_zhou", "heijiake")) is None


def test_self_target_skips_lock(engine: Engine) -> None:
    _duel(engine)
    engine._world.place_occluder(
        "wall",
        x=5.0,
        y=0.0,
        length=8.0,
        width=8.0,
        height=2.0,
        base=0.0,
        opacity={"sight": 1.0},
    )
    assert engine._simulation._acquire(_hostile_turn(engine, "lao_zhou", "lao_zhou")) is None


def test_cross_location_target_skips_lock(engine: Engine) -> None:
    _duel(engine)
    engine.blackboard.set("characters.heijiake.current.location", "废弃仓库")
    engine._world.place_occluder(
        "wall",
        x=5.0,
        y=0.0,
        length=8.0,
        width=8.0,
        height=2.0,
        base=0.0,
        opacity={"sight": 1.0},
    )
    assert engine._simulation._acquire(_hostile_turn(engine, "lao_zhou", "heijiake")) is None


def test_search_grants_awareness(engine: Engine) -> None:
    _duel(engine)
    engine._world.place_occluder(
        "wall",
        x=5.0,
        y=0.0,
        length=8.0,
        width=8.0,
        height=2.0,
        base=0.0,
        opacity={"sight": 1.0},
    )
    turn = _hostile_turn(engine, "lao_zhou", "heijiake")
    resolved = engine._simulation._resolver.resolve([turn])
    assert resolved[0].locked is True
    assert engine._perception.aware("lao_zhou", "heijiake") is False
    engine._simulation._register_searches(resolved)
    assert engine._perception.aware("lao_zhou", "heijiake") is True
    assert engine._simulation._acquire(_hostile_turn(engine, "lao_zhou", "heijiake")) is None


def test_awareness_expires(engine: Engine) -> None:
    _duel(engine)
    engine.blackboard.set("sim_tick", 0.0)
    engine._perception.remember("lao_zhou", "heijiake", "第三码头", 0.0)
    assert engine._perception.aware("lao_zhou", "heijiake") is True
    engine.blackboard.set("sim_tick", 12.0)
    assert engine._perception.aware("lao_zhou", "heijiake") is False


def test_forget_clears_awareness(engine: Engine) -> None:
    engine._perception.remember("lao_zhou", "heijiake", "第三码头", 0.0)
    engine._perception.forget("lao_zhou", "heijiake")
    assert engine._perception.aware("lao_zhou", "heijiake") is False


def test_interruptions_are_drained(engine: Engine) -> None:
    _duel(engine)
    engine._world.place_occluder(
        "wall",
        x=5.0,
        y=0.0,
        length=8.0,
        width=8.0,
        height=2.0,
        base=0.0,
        opacity={"sight": 1.0},
    )
    turn = _hostile_turn(engine, "lao_zhou", "heijiake")
    resolved = engine._simulation._resolver.resolve([turn])
    engine._simulation._record_interruptions(resolved)
    first = engine._simulation.drain_interruptions()
    assert [item["reason"] for item in first] == ["目标被遮蔽，无法锁定"]
    assert engine._simulation.drain_interruptions() == []


def test_interruption_renders_sentence(engine: Engine) -> None:
    sentence = engine._expression.render_interruption("lao_zhou", "目标被遮蔽，无法锁定")
    assert "老周" in sentence
    assert sentence.endswith("。")


def test_interruption_note_only_for_witnessed(engine: Engine) -> None:
    _duel(engine)
    engine._simulation._interruptions = [
        {
            "character": "heijiake",
            "action": "shoot",
            "target": "lao_zhou",
            "reason": "目标被遮蔽，无法锁定",
            "location": "第三码头",
            "tick": 0.0,
        },
        {
            "character": "heijiake",
            "action": "shoot",
            "target": "lao_zhou",
            "reason": "目标被遮蔽，无法锁定",
            "location": "废弃仓库",
            "tick": 0.0,
        },
    ]
    notes = engine._simulation._executor._interruption_notes("lao_zhou")
    assert len(notes) == 1
    assert "老周" not in notes[0]


def test_interruption_sentence_reaches_chapter(engine: Engine) -> None:
    location = engine.blackboard.location("lin_mo")
    engine._simulation._interruptions = [
        {
            "character": "heijiake",
            "action": "shoot",
            "target": "lin_mo",
            "reason": "目标被遮蔽，无法锁定",
            "location": location,
            "tick": 0.0,
        }
    ]
    chapter = engine.generate_chapter()
    assert chapter is not None
    assert "没能动手" in chapter.text or "停住了" in chapter.text


def _witness(engine: Engine) -> None:
    """老周看见黑夹克藏在墙后，林墨在同地等着听。"""
    _duel(engine)
    engine.blackboard.set("characters.lin_mo.current.location", "第三码头")
    engine.blackboard.set("characters.lin_mo.current.x", -10.0)
    engine.blackboard.set("characters.lin_mo.current.y", 0.0)
    engine._perception.remember("lao_zhou", "heijiake", "第三码头", 0.0)


def test_share_tells_listener(engine: Engine) -> None:
    _witness(engine)
    assert engine._perception.share("lao_zhou", "lin_mo") == ["heijiake"]
    assert engine._perception.aware("lin_mo", "heijiake") is True


def test_shared_awareness_lets_listener_lock(engine: Engine) -> None:
    _witness(engine)
    engine._world.place_occluder(
        "wall",
        x=0.0,
        y=0.0,
        length=8.0,
        width=4.0,
        height=2.0,
        base=0.0,
        opacity={"sight": 1.0},
    )
    assert engine._world.map.cover("lin_mo", "heijiake") == 1.0
    assert engine._simulation._acquire(_hostile_turn(engine, "lin_mo", "heijiake")) == "目标被遮蔽，无法锁定"
    engine._perception.share("lao_zhou", "lin_mo")
    assert engine._simulation._acquire(_hostile_turn(engine, "lin_mo", "heijiake")) is None


def test_shared_awareness_ages_with_source(engine: Engine) -> None:
    _witness(engine)
    engine._perception.share("lao_zhou", "lin_mo")
    engine.blackboard.set("sim_tick", 2.0)
    assert engine._perception.aware("lin_mo", "heijiake") is True
    engine.blackboard.set("sim_tick", 12.0)
    assert engine._perception.aware("lin_mo", "heijiake") is False
    assert engine._perception.aware("lao_zhou", "heijiake") is False


def test_relay_through_third_party(engine: Engine) -> None:
    _witness(engine)
    engine.blackboard.set("characters.pharmacist.current.location", "第三码头")
    engine._perception.share("lao_zhou", "lin_mo")
    told = engine._perception.share("lin_mo", "pharmacist")
    assert told == ["heijiake"]
    assert engine._perception.aware("pharmacist", "heijiake") is True


def test_relay_decays_confidence(engine: Engine) -> None:
    _witness(engine)
    engine.blackboard.set("characters.pharmacist.current.location", "第三码头")
    engine._perception.share("lao_zhou", "lin_mo")
    direct = engine._context.beliefs.confidence("lin_mo", "location:heijiake")
    engine._perception.share("lin_mo", "pharmacist")
    relayed = engine._context.beliefs.confidence("pharmacist", "location:heijiake")
    assert 0.0 < relayed < direct


def test_relay_stops_below_lock_confidence(engine: Engine) -> None:
    _witness(engine)
    engine.bundle.world.perception["lock_confidence"] = 0.9
    engine._perception.reload()
    engine.blackboard.set("characters.pharmacist.current.location", "第三码头")
    engine._perception.share("lao_zhou", "lin_mo")
    assert engine._perception.aware("lin_mo", "heijiake") is False
    assert engine._perception.share("lin_mo", "pharmacist") == []


def test_false_report_spreads(engine: Engine) -> None:
    engine.blackboard.set("sim_tick", 0.0)
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine.blackboard.set("characters.lin_mo.current.location", "第三码头")
    engine._context.beliefs.hold("lao_zhou", "location:heijiake", "废弃仓库", 0.9, source="waiter", tick=0.0)
    assert engine._perception.aware("lao_zhou", "heijiake") is True
    assert engine._perception.share("lao_zhou", "lin_mo") == ["heijiake"]
    false = engine._context.beliefs.query("lin_mo", "location:heijiake")
    assert false is not None
    assert false.value == "废弃仓库"
    assert false.source == "lao_zhou"
    assert false.confidence < 0.9


def test_share_ignores_unknown_targets(engine: Engine) -> None:
    assert engine._perception.share("lao_zhou", "lin_mo") == []


def test_share_skips_self(engine: Engine) -> None:
    engine._perception.remember("lao_zhou", "heijiake", "第三码头", 0.0)
    assert engine._perception.share("lao_zhou", "lao_zhou") == []


def test_share_skips_listener_as_target(engine: Engine) -> None:
    _duel(engine)
    engine._perception.remember("lao_zhou", "heijiake", "第三码头", 0.0)
    assert engine._perception.share("lao_zhou", "heijiake") == []
    assert engine._perception.aware("heijiake", "heijiake") is False


def test_share_writes_location_belief(engine: Engine) -> None:
    _witness(engine)
    engine._simulation._share_awareness("lao_zhou", "lin_mo")
    belief = engine._context.beliefs.query("lin_mo", "location:heijiake")
    assert belief is not None
    assert belief.value == "第三码头"
    assert belief.source == "lao_zhou"


def test_share_requires_same_location(engine: Engine) -> None:
    _witness(engine)
    engine.blackboard.set("characters.lin_mo.current.location", "废弃仓库")
    engine._simulation._share_awareness("lao_zhou", "lin_mo")
    assert engine._perception.aware("lin_mo", "heijiake") is False
    assert engine._context.beliefs.query("lin_mo", "location:heijiake") is None
