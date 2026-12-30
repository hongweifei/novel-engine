from __future__ import annotations

from novel_engine.orchestration.engine import Engine


def test_skip_advances_time_and_runs_simulation(engine: Engine) -> None:
    board = engine.blackboard
    board.set("sim_tick", 0)
    board.set("characters.lao_zhou.current.location", "第三码头")
    engine._narrative.skips.sync_after_skip({"ticks": 10}, board)
    assert board.sim_tick() >= 10
    assert board.get("npc_action_history")


def test_skip_ticks_are_converted(engine: Engine) -> None:
    from novel_engine.narrative.skips import TimeSkipSystem

    assert TimeSkipSystem.span_ticks({"days": 1}) == 24
    assert TimeSkipSystem.span_ticks({"months": 1}) == 720
    assert TimeSkipSystem.span_ticks({"years": 1}) == 8760
