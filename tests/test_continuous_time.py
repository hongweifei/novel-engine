from __future__ import annotations

from novel_engine.core.models import ActionResult
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.resolver import PlannedTurn, TurnResolver


def _turn(character_id: str, action: ActionResult, priority: int, duration: int) -> PlannedTurn:
    action.actual_duration = duration
    return PlannedTurn(
        character_id=character_id,
        priority=priority,
        action=action,
        plan=None,
        arbitration=None,
        scene={},
    )


def test_timeline_orders_by_completion(engine: Engine) -> None:
    simulation = engine._simulation
    simulation._tuning.window = 1
    turns = [
        _turn("slow", ActionResult("strike", "slow", category="combat"), 1, 3),
        _turn("fast", ActionResult("strike", "fast", category="combat"), 2, 1),
    ]
    timeline = simulation._timeline(turns, start=0, span=5)
    assert [completion for completion, _ in timeline] == [1, 3]
    assert timeline[0][1][0].character_id == "fast"


def test_window_merges_completions(engine: Engine) -> None:
    simulation = engine._simulation
    simulation._tuning.window = 2
    turns = [
        _turn("a", ActionResult("strike", "a", category="combat"), 1, 1),
        _turn("b", ActionResult("strike", "b", category="combat"), 2, 2),
        _turn("c", ActionResult("strike", "c", category="combat"), 3, 3),
    ]
    timeline = simulation._timeline(turns, start=0, span=10)
    assert [completion for completion, _ in timeline] == [2, 4]
    assert len(timeline[0][1]) == 2


def test_same_window_merges_conflicts(engine: Engine) -> None:
    simulation = engine._simulation
    simulation._tuning.window = 3
    turns = [
        _turn("low", ActionResult("strike", "low", category="combat", target_id="victim"), 1, 1),
        _turn("high", ActionResult("strike", "high", category="combat", target_id="victim"), 9, 2),
    ]
    timeline = simulation._timeline(turns, start=0, span=5)
    assert len(timeline) == 1
    resolved = TurnResolver(engine.bundle.world.conflict).resolve(timeline[0][1])
    result = {turn.character_id: turn for turn in resolved}
    assert result["high"].interrupted is False
    assert result["low"].interrupted is True


def test_separate_windows_do_not_merge_conflicts(engine: Engine) -> None:
    simulation = engine._simulation
    simulation._tuning.window = 1
    turns = [
        _turn("low", ActionResult("strike", "low", category="combat", target_id="victim"), 1, 1),
        _turn("high", ActionResult("strike", "high", category="combat", target_id="victim"), 9, 2),
    ]
    timeline = simulation._timeline(turns, start=0, span=5)
    assert [completion for completion, _ in timeline] == [1, 2]
    assert all(len(group) == 1 for _, group in timeline)


def test_tick_advances_the_full_span(engine: Engine) -> None:
    before = engine.blackboard.sim_tick()
    events = engine._simulation.tick(5)
    assert engine.blackboard.sim_tick() == before + 5
    assert isinstance(events, list)


def test_exact_endpoints_without_window(engine: Engine) -> None:
    simulation = engine._simulation
    simulation._tuning.window = 0.0
    turns = [
        _turn("slow", ActionResult("strike", "slow", category="combat"), 1, 3),
        _turn("fast", ActionResult("strike", "fast", category="combat"), 2, 1),
        _turn("mid", ActionResult("strike", "mid", category="combat"), 3, 2.5),
    ]
    timeline = simulation._timeline(turns, start=0, span=10)
    assert [completion for completion, _ in timeline] == [1, 2.5, 3]


def test_same_instant_groups(engine: Engine) -> None:
    simulation = engine._simulation
    simulation._tuning.window = 0.0
    turns = [
        _turn("a", ActionResult("strike", "a", category="combat"), 1, 2),
        _turn("b", ActionResult("strike", "b", category="combat"), 2, 2),
    ]
    timeline = simulation._timeline(turns, start=0, span=10)
    assert len(timeline) == 1
    assert len(timeline[0][1]) == 2


def test_tick_accepts_fractional_span(engine: Engine) -> None:
    before = engine.blackboard.sim_tick()
    engine._simulation.tick(1.5)
    assert engine.blackboard.sim_tick() == before + 1.5
    assert engine._simulation.report()["ticks"] == 1.5
