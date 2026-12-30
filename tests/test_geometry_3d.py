from __future__ import annotations

from novel_engine.orchestration.engine import Engine


def _locations(engine: Engine):
    world = engine.bundle.world.world_map.locations
    return world["第三码头"], world["废弃仓库"]


def test_obstruction_blocks_low_ray(engine: Engine) -> None:
    first, _ = _locations(engine)
    first.obstructions = {"废弃仓库": 3.0}
    signal = engine._world.map.sight_signal("第三码头", "废弃仓库", 1)
    assert signal == 0


def test_high_target_clears_low_wall(engine: Engine) -> None:
    first, second = _locations(engine)
    first.obstructions = {"废弃仓库": 3.0}
    second.elevation = 10.0
    signal = engine._world.map.sight_signal("第三码头", "废弃仓库", 1)
    assert signal == 1.0


def test_ceiling_blocks_high_target(engine: Engine) -> None:
    first, second = _locations(engine)
    first.ceiling = 2.0
    second.elevation = 5.0
    assert engine._world.map.sight_signal("第三码头", "废弃仓库", 1) == 0


def test_bearing_uses_coordinates(engine: Engine) -> None:
    first, second = _locations(engine)
    first.x, first.y = 0.0, 0.0
    second.x, second.y = 1.0, 0.0
    assert engine._world.map.in_cone("第三码头", "废弃仓库", "北", 90.0) is False
    assert engine._world.map.in_cone("第三码头", "废弃仓库", "东", 90.0) is True


def test_sight_signal_uses_cone(engine: Engine) -> None:
    first, second = _locations(engine)
    first.x, first.y = 0.0, 0.0
    second.x, second.y = 1.0, 0.0
    first.views = ["废弃仓库"]
    north = engine._world.map.sight_signal("第三码头", "废弃仓库", 1, facing="北", facing_enabled=True, fov=90.0)
    east = engine._world.map.sight_signal("第三码头", "废弃仓库", 1, facing="东", facing_enabled=True, fov=90.0)
    assert north == 0
    assert east == 1.0


def test_two_dimensional_fallback(engine: Engine) -> None:
    assert engine._world.map.sight_signal("第三码头", "废弃仓库", 1) == 1.0


def test_perception_uses_obstruction(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine.blackboard.set("characters.lao_zhou.current.status_effects", [])
    engine.blackboard.set("in_game_time.phase", "昼")
    engine.bundle.characters["lao_zhou"].perception = {
        "sight_range": 2,
        "hearing_range": 0,
        "scent_range": 0,
    }
    first, _ = _locations(engine)
    first.obstructions = {"废弃仓库": 3.0}
    event = {"type": "npc_action", "source": "heijiake", "location": "废弃仓库"}
    assert not engine._perception._visible("lao_zhou", event)
    first.obstructions = {}
    assert engine._perception._visible("lao_zhou", event)
