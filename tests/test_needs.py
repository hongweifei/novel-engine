from __future__ import annotations

from novel_engine.orchestration.engine import Engine


def test_need_decay_and_urgent(engine: Engine) -> None:
    board = engine.blackboard
    board.set("characters.lin_mo.needs.need_truth.value", 20)
    engine._needs.tick("lin_mo", 1)
    assert float(board.get("characters.lin_mo.needs.need_truth.value")) < 20
    assert board.get("characters.lin_mo.needs.need_truth.urgent_applied") is True


def test_need_critical_forced_branch(engine: Engine) -> None:
    board = engine.blackboard
    board.set("characters.lin_mo.needs.need_truth.value", 10)
    engine._needs.tick("lin_mo", 1)
    assert board.get("characters.lin_mo.needs.need_truth.forced_branch") == "investigate"
    assert "investigate" in engine._needs.get_forced_branches("lin_mo")


def test_need_satisfy(engine: Engine) -> None:
    board = engine.blackboard
    board.set("characters.lin_mo.needs.need_truth.value", 20)
    engine._needs.satisfy("lin_mo", "investigate")
    assert float(board.get("characters.lin_mo.needs.need_truth.value")) > 20
