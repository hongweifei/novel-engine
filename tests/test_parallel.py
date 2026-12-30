from __future__ import annotations

from novel_engine.core.models import ActionResult
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.phases import SimulationReport
from novel_engine.orchestration.resolver import PlannedTurn, TurnResolver, concurrent


def _turn(character_id: str, target: str, priority: int, start: int, end: int) -> PlannedTurn:
    action = ActionResult("strike", character_id, category="combat", target_id=target)
    action.actual_duration = end - start
    return PlannedTurn(
        character_id=character_id,
        priority=priority,
        action=action,
        plan=None,
        arbitration=None,
        scene={},
        start_tick=start,
        end_tick=end,
    )


def test_overlapping_intervals_conflict() -> None:
    low = _turn("low", "victim", 1, 0, 2)
    high = _turn("high", "victim", 9, 1, 3)
    resolved = {turn.character_id: turn for turn in TurnResolver().resolve([low, high])}
    assert resolved["high"].interrupted is False
    assert resolved["low"].interrupted is True


def test_non_overlapping_intervals_do_not_conflict() -> None:
    first = _turn("a", "victim", 1, 0, 1)
    second = _turn("b", "victim", 9, 2, 3)
    resolved = {turn.character_id: turn for turn in TurnResolver().resolve([first, second])}
    assert resolved["a"].interrupted is False
    assert resolved["b"].interrupted is False


def test_concurrent_counts_overlap() -> None:
    first = _turn("a", "x", 1, 0, 3)
    second = _turn("b", "y", 1, 1, 2)
    third = _turn("c", "z", 1, 5, 6)
    assert len(concurrent([first, second, third])) == 2


def test_report_has_parallel_field() -> None:
    assert SimulationReport().parallel == 0


def test_tick_counts_parallel_actions(engine: Engine) -> None:
    for character in ("lin_mo", "lao_zhou", "pharmacist"):
        engine.blackboard.set(f"characters.{character}.current.location", "第三码头")
    engine._simulation.tick(5)
    report = engine._simulation.report()
    assert report["parallel"] >= 2
