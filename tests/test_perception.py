from __future__ import annotations

from novel_engine.orchestration.engine import Engine


def _prepare(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.location", "老周修车铺")
    engine.blackboard.set("characters.lao_zhou.current.status_effects", [])
    engine.blackboard.set("in_game_time.phase", "昼")


def test_same_location_is_visible(engine: Engine) -> None:
    _prepare(engine)
    event = {"type": "npc_action", "source": "heijiake", "location": "老周修车铺", "loudness": 1.0}
    assert engine._perception._visible("lao_zhou", event)


def test_loudness_extends_hearing(engine: Engine) -> None:
    _prepare(engine)
    event = {"type": "npc_action", "source": "heijiake", "location": "废弃仓库", "loudness": 1.0}
    assert not engine._perception._visible("lao_zhou", event)
    event["loudness"] = 3.0
    assert engine._perception._visible("lao_zhou", event)


def test_sealed_location_blocks_sight_and_scent(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine.blackboard.set("characters.lao_zhou.current.status_effects", [])
    engine.blackboard.set("in_game_time.phase", "昼")
    engine.bundle.characters["lao_zhou"].perception = {"sight_range": 1, "hearing_range": 0, "scent_range": 2}
    engine.bundle.world.world_map.locations["废弃仓库"].sealed = True
    assert engine._world.map.sealed("废弃仓库")
    assert not engine._world.map.visible_between("第三码头", "废弃仓库")
    scent_event = {"type": "npc_action", "source": "heijiake", "location": "废弃仓库", "scent": "blood"}
    assert not engine._perception._visible("lao_zhou", scent_event)
    engine.bundle.world.world_map.locations["废弃仓库"].sealed = False
    assert engine._perception._visible("lao_zhou", scent_event)


def test_sealed_location_still_allows_voice(engine: Engine) -> None:
    _prepare(engine)
    engine.bundle.world.world_map.locations["废弃仓库"].sealed = True
    loud_event = {"type": "npc_action", "source": "heijiake", "location": "废弃仓库", "loudness": 3.0}
    assert engine._perception._visible("lao_zhou", loud_event)
