from __future__ import annotations

from novel_engine.config.schemas import ConflictConfig
from novel_engine.core.models import ActionResult
from novel_engine.orchestration.resolver import PlannedTurn, TurnResolver


def _turn(character_id: str, action: ActionResult, priority: int) -> PlannedTurn:
    return PlannedTurn(
        character_id=character_id,
        priority=priority,
        action=action,
        plan=None,
        arbitration=None,
        scene={},
    )


def test_resolver_allows_distinct_targets() -> None:
    resolver = TurnResolver(ConflictConfig(hostile_target="highest_priority"))
    turns = [
        _turn("a", ActionResult("strike", "a", category="combat", target_id="c"), 5),
        _turn("b", ActionResult("strike", "b", category="combat", target_id="d"), 5),
    ]
    result = resolver.resolve(turns)
    assert all(not turn.interrupted for turn in result)


def test_resolver_interrupts_lower_priority_target_claim() -> None:
    resolver = TurnResolver(ConflictConfig(hostile_target="highest_priority"))
    turns = [
        _turn("low", ActionResult("strike", "low", category="combat", target_id="victim"), 1),
        _turn("high", ActionResult("strike", "high", category="combat", target_id="victim"), 9),
    ]
    result = {turn.character_id: turn for turn in resolver.resolve(turns)}
    assert result["high"].interrupted is False
    assert result["low"].interrupted is True
    assert "high" in result["low"].reason


def test_resolver_enforces_movement_capacity() -> None:
    resolver = TurnResolver(ConflictConfig(movement_capacity=1))
    turns = [
        _turn("a", ActionResult("walk", "a", category="movement", params={"destination": "room"}), 5),
        _turn("b", ActionResult("walk", "b", category="movement", params={"destination": "room"}), 4),
    ]
    result = {turn.character_id: turn for turn in resolver.resolve(turns)}
    assert result["a"].interrupted is False
    assert result["b"].interrupted is True


def test_resolver_is_ordered_by_priority() -> None:
    resolver = TurnResolver(ConflictConfig())
    turns = [
        _turn("low", ActionResult("act", "low", category="action"), 1),
        _turn("high", ActionResult("act", "high", category="action"), 10),
    ]
    assert [turn.character_id for turn in resolver.resolve(turns)] == ["high", "low"]
