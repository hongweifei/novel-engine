"""确定性调度器：按优先级分配每个角色的行动时刻，同优先级内用种子打乱，结果可复现。"""

from __future__ import annotations

from dataclasses import dataclass

from novel_engine.core.rng import Rng


@dataclass(frozen=True)
class AgentTicket:
    character_id: str
    frequency: int
    priority: int


class TickScheduler:
    def __init__(self, blackboard, seed: int | None = None) -> None:
        self._board = blackboard
        self._seed = int(seed or 0)

    def due(self, tickets: list[AgentTicket], ticks: int, tick: int) -> list[str]:
        ready: list[AgentTicket] = []
        for ticket in tickets:
            key = f"npc_ticks.{ticket.character_id}"
            value = float(self._board.get(key, 0.0) or 0.0) + max(1.0, float(ticks))
            frequency = max(1.0, float(ticket.frequency))
            if value >= frequency:
                self._board.set(key, 0.0)
                ready.append(ticket)
            else:
                self._board.set(key, value)
        rng = Rng(self._seed ^ (round(float(tick) * 1000) * 2654435761))
        rng.shuffle(ready)
        ready.sort(key=lambda item: -item.priority)
        return [item.character_id for item in ready]
