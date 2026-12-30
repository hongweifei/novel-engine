"""谈判情绪状态机：按轮次更新耐心、压力与让步，决定继续、让步或退出。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

PATH = "negotiations.{actor}.{target}"

ACTIVE = "active"
SUCCESS = "success"
FAILURE = "failure"
WALKAWAY = "walkaway"


@dataclass
class NegotiationState:
    actor: str
    target: str
    round: int = 0
    patience: float = 100.0
    pressure: float = 0.0
    concession: float = 0.0
    status: str = ACTIVE
    tick: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> NegotiationState:
        return cls(
            actor=str(data.get("actor", "")),
            target=str(data.get("target", "")),
            round=int(data.get("round", 0) or 0),
            patience=float(data.get("patience", 100.0) or 0.0),
            pressure=float(data.get("pressure", 0.0) or 0.0),
            concession=float(data.get("concession", 0.0) or 0.0),
            status=str(data.get("status", ACTIVE)),
            tick=int(data.get("tick", 0) or 0),
        )


class NegotiationTracker:
    def __init__(self, blackboard: Any) -> None:
        self._board = blackboard

    def begin(self, actor: str, target: str, patience: float) -> NegotiationState:
        state = NegotiationState(
            actor=actor,
            target=target,
            patience=patience,
            tick=self._board.sim_tick(),
        )
        self.save(state)
        return state

    def load(self, actor: str, target: str) -> NegotiationState:
        stored = self._board.get(PATH.format(actor=actor, target=target), None)
        if isinstance(stored, dict):
            return NegotiationState.from_dict(stored)
        return NegotiationState(actor=actor, target=target)

    def save(self, state: NegotiationState) -> None:
        state.tick = self._board.sim_tick()
        self._board.set(PATH.format(actor=state.actor, target=state.target), state.to_dict())
