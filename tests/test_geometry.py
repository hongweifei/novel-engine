from __future__ import annotations

from novel_engine.orchestration.engine import Engine


def test_explicit_views_restrict_sight(engine: Engine) -> None:
    engine.bundle.world.world_map.locations["第三码头"].views = ["码头仓库"]
    assert engine._world.map.visible_between("第三码头", "码头仓库")
    assert not engine._world.map.visible_between("第三码头", "废弃仓库")


def test_empty_views_fall_back_to_neighbors(engine: Engine) -> None:
    assert engine._world.map.views("第三码头") == engine._world.map.neighbors("第三码头")


def test_sight_signal_stops_beyond_hops(engine: Engine) -> None:
    engine.bundle.world.sight_hops = 1
    assert engine._world.map.sight_signal("第三码头", "废弃仓库", 1) > 0
    assert engine._world.map.sight_signal("老周修车铺", "废弃仓库", 1) == 0


def test_media_attenuates_signal(engine: Engine) -> None:
    engine.bundle.world.world_map.locations["废弃仓库"].media = {"sight": 0.1}
    assert engine._world.map.sight_signal("第三码头", "废弃仓库", 1) == 0.1


def test_sealed_blocks_visual_signal(engine: Engine) -> None:
    engine.bundle.world.world_map.locations["废弃仓库"].sealed = True
    assert engine._world.map.sight_signal("第三码头", "废弃仓库", 1) == 0
