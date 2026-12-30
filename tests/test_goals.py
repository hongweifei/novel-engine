from __future__ import annotations

from novel_engine.orchestration.engine import Engine


def test_goal_activation_and_arbitration(engine: Engine) -> None:
    board = engine.blackboard
    board.set("scene", {"ally_in_danger": True, "has_clue": True, "stranger_present": True})
    engine._goals.activate("lin_mo", board.scene())
    result = engine._goals.arbitrate("lin_mo")
    assert result.dominant is not None
    assert result.dominant.id == "goal_never_again"
    assert "fire_weapon" in result.forbidden_actions
    assert "seek_help" in result.forbidden_actions
    assert result.constraints


def test_goal_completion(engine: Engine) -> None:
    board = engine.blackboard
    board.set("scene", {"ally_in_danger": True, "has_clue": True, "stranger_present": True})
    engine._goals.activate("lin_mo", board.scene())
    engine._goals.arbitrate("lin_mo")
    engine._goals.complete("goal_never_again", "lin_mo")
    assert board.get("characters.lin_mo.goals.goal_never_again.state") == "latent"


def test_goal_urgency_adjustment(engine: Engine) -> None:
    board = engine.blackboard
    board.set("scene", {"ally_in_danger": True, "has_clue": True, "stranger_present": True})
    engine._goals.activate("lin_mo", board.scene())
    before = float(board.get("characters.lin_mo.goals.goal_find_truth.urgency", 0) or 0)
    engine._goals.adjust_urgency("goal_find_truth", 10, "lin_mo")
    after = float(board.get("characters.lin_mo.goals.goal_find_truth.urgency", 0) or 0)
    assert after == before + 10
