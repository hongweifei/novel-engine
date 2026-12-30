from __future__ import annotations

from novel_engine.orchestration.engine import Engine


def _prepare(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine.blackboard.set("characters.lao_zhou.current.status_effects", [])
    engine.blackboard.set("in_game_time.phase", "昼")


def test_alertness_scales_ranges(engine: Engine) -> None:
    _prepare(engine)
    engine.blackboard.set("characters.lao_zhou.current.alertness", 0.0)
    event = {"type": "npc_action", "source": "heijiake", "location": "废弃仓库", "loudness": 3.0}
    assert not engine._perception._visible("lao_zhou", event)


def test_facing_filters_views(engine: Engine) -> None:
    engine.bundle.world.facing_enabled = True
    engine.bundle.world.world_map.locations["第三码头"].views = ["码头仓库", "废弃仓库"]
    engine.bundle.world.world_map.locations["第三码头"].view_directions = {
        "码头仓库": "北",
        "废弃仓库": "南",
    }
    assert engine._world.map.sight_signal("第三码头", "码头仓库", 1, facing="北", facing_enabled=True) > 0
    assert engine._world.map.sight_signal("第三码头", "废弃仓库", 1, facing="北", facing_enabled=True) == 0


def test_dynamic_occlusion_blocks_and_restores(engine: Engine) -> None:
    engine._world.block_path("第三码头", "废弃仓库")
    assert not engine._world.map.visible_between("第三码头", "废弃仓库")
    engine._world.open_path("第三码头", "废弃仓库")
    assert engine._world.map.visible_between("第三码头", "废弃仓库")
