from __future__ import annotations

from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.scheduler import AgentTicket, TickScheduler


def test_scheduler_respects_priority() -> None:
    from novel_engine.core.blackboard import Blackboard

    board = Blackboard()
    scheduler = TickScheduler(board, seed=1)
    tickets = [
        AgentTicket("low", 1, 1),
        AgentTicket("high", 1, 10),
        AgentTicket("mid", 1, 5),
    ]
    order = scheduler.due(tickets, 1, 0)
    assert order[0] == "high"
    assert order[1] == "mid"


def test_scheduler_gates_by_frequency() -> None:
    from novel_engine.core.blackboard import Blackboard

    board = Blackboard()
    scheduler = TickScheduler(board, seed=1)
    tickets = [AgentTicket("a", 3, 1), AgentTicket("b", 1, 1)]
    first = scheduler.due(tickets, 1, 0)
    assert "b" in first
    assert "a" not in first
    second = scheduler.due(tickets, 2, 1)
    assert "a" in second


def test_scheduler_is_deterministic() -> None:
    from novel_engine.core.blackboard import Blackboard

    def run(seed: int) -> list[str]:
        board = Blackboard()
        scheduler = TickScheduler(board, seed=seed)
        tickets = [AgentTicket(name, 1, 1) for name in ("a", "b", "c", "d")]
        return scheduler.due(tickets, 1, 0)

    assert run(7) == run(7)


def test_scheduler_uses_seed() -> None:
    from novel_engine.core.blackboard import Blackboard

    def run(seed: int) -> list[str]:
        board = Blackboard()
        scheduler = TickScheduler(board, seed=seed)
        tickets = [AgentTicket(name, 1, 1) for name in ("a", "b", "c", "d")]
        return scheduler.due(tickets, 1, 0)

    assert run(1) != run(2)


def test_simulation_uses_scheduler(engine: Engine) -> None:
    simulation = engine._simulation
    assert simulation._scheduler is not None
    assert simulation._scheduler._seed == engine.bundle.meta.seed or engine.bundle.meta.seed is None
