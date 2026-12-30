from __future__ import annotations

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


def test_resolver_claims_item() -> None:
    resolver = TurnResolver()
    turns = [
        _turn(
            "low",
            ActionResult("grab", "low", category="action", params={"claim": {"kind": "item", "id": "ledger"}}),
            1,
        ),
        _turn(
            "high",
            ActionResult("grab", "high", category="action", params={"claim": {"kind": "item", "id": "ledger"}}),
            9,
        ),
    ]
    result = {turn.character_id: turn for turn in resolver.resolve(turns)}
    assert result["high"].interrupted is False
    assert result["low"].interrupted is True
    assert "ledger" in result["low"].reason


def test_resolver_allows_distinct_claims() -> None:
    resolver = TurnResolver()
    turns = [
        _turn(
            "a",
            ActionResult("grab", "a", category="action", params={"claim": {"kind": "item", "id": "knife"}}),
            5,
        ),
        _turn(
            "b",
            ActionResult("grab", "b", category="action", params={"claim": {"kind": "resource", "id": "ammo"}}),
            5,
        ),
    ]
    assert all(not turn.interrupted for turn in resolver.resolve(turns))
