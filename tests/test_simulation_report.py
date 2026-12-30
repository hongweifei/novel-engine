from __future__ import annotations

from novel_engine.orchestration.engine import Engine


def test_tick_report_tracks_phases(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine._simulation.tick(5)
    report = engine._simulation.report()
    assert report["ticks"] == 5
    assert "time" in report["phases"]
    assert "decision" in report["phases"]
    assert "gossip" in report["phases"]
    assert report["applied"] + report["interrupted"] == report["planned"]


def test_report_resets_each_tick(engine: Engine) -> None:
    engine._simulation.tick(1)
    first = engine._simulation.report()["ticks"]
    engine._simulation.tick(2)
    second = engine._simulation.report()["ticks"]
    assert first == 1
    assert second == 2
