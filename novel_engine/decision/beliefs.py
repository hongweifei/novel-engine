"""信念系统：角色对世界的事实持有置信度、来源与有效期，并随时间修正。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

DEFAULT_CONFIDENCE = 0.8


def clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


@dataclass
class Belief:
    subject: str
    value: Any
    confidence: float = DEFAULT_CONFIDENCE
    source: str = ""
    tick: float = 0.0
    expires_tick: float | None = None
    contested: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Belief:
        return cls(
            subject=str(data.get("subject", "")),
            value=data.get("value"),
            confidence=float(data.get("confidence", DEFAULT_CONFIDENCE) or 0.0),
            source=str(data.get("source", "")),
            tick=float(data.get("tick", 0) or 0),
            expires_tick=data.get("expires_tick"),
            contested=bool(data.get("contested", False)),
        )


class BeliefSet:
    def __init__(self, blackboard: Any) -> None:
        self._board = blackboard

    def hold(
        self,
        character_id: str,
        subject: str,
        value: Any,
        confidence: float = DEFAULT_CONFIDENCE,
        source: str = "",
        tick: float | None = None,
        expires_tick: float | None = None,
    ) -> Belief:
        tick = self._board.sim_tick() if tick is None else tick
        beliefs = self._index(character_id)
        existing = beliefs.get(subject)
        if existing is None:
            belief = Belief(
                subject=subject,
                value=value,
                confidence=clamp01(confidence),
                source=source,
                tick=tick,
                expires_tick=expires_tick,
            )
        elif value == existing.value:
            belief = existing
            belief.confidence = clamp01(max(existing.confidence, confidence))
            belief.tick = max(existing.tick, tick)
            belief.source = source or existing.source
            if expires_tick is not None:
                belief.expires_tick = expires_tick
        elif confidence >= existing.confidence:
            belief = Belief(
                subject=subject,
                value=value,
                confidence=clamp01(confidence),
                source=source,
                tick=tick,
                expires_tick=expires_tick,
                contested=True,
            )
        else:
            belief = existing
            belief.contested = True
            belief.confidence = clamp01(existing.confidence * 0.9)
        beliefs[subject] = belief
        self._save(character_id, beliefs)
        return belief

    def query(self, character_id: str, subject: str, tick: float | None = None) -> Belief | None:
        belief = self._index(character_id).get(subject)
        if belief is None or self._expired(belief, tick):
            return None
        return belief

    def value(self, character_id: str, subject: str, default: Any = None, tick: float | None = None) -> Any:
        belief = self.query(character_id, subject, tick)
        return belief.value if belief is not None else default

    def confidence(self, character_id: str, subject: str, tick: float | None = None) -> float:
        belief = self.query(character_id, subject, tick)
        return belief.confidence if belief is not None else 0.0

    def all(self, character_id: str, tick: float | None = None) -> list[Belief]:
        return [belief for belief in self._index(character_id).values() if not self._expired(belief, tick)]

    def forget(self, character_id: str, subject: str) -> None:
        beliefs = self._index(character_id)
        beliefs.pop(subject, None)
        self._save(character_id, beliefs)

    def drop_expired(self, character_id: str, tick: float | None = None) -> None:
        tick = self._board.sim_tick() if tick is None else tick
        beliefs = {key: value for key, value in self._index(character_id).items() if not self._expired(value, tick)}
        self._save(character_id, beliefs)

    def _index(self, character_id: str) -> dict[str, Belief]:
        stored = self._board.get(f"beliefs.{character_id}", []) or []
        result: dict[str, Belief] = {}
        for item in stored:
            if isinstance(item, dict):
                belief = Belief.from_dict(item)
                result[belief.subject] = belief
        return result

    def _save(self, character_id: str, beliefs: dict[str, Belief]) -> None:
        self._board.set(f"beliefs.{character_id}", [belief.to_dict() for belief in beliefs.values()])

    def _expired(self, belief: Belief, tick: float | None) -> bool:
        return belief.expires_tick is not None and tick is not None and tick >= belief.expires_tick
