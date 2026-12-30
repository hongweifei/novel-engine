"""阵营系统：成员归属、阵营关系、领地与个人声望。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.schemas import FactionConfig


def clamp(value: float, low: float = -100.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


class FactionSystem:
    REPUTATION_KEY = "faction_reputation"

    def __init__(self, bundle: Any, blackboard: Any) -> None:
        self._bundle = bundle
        self._board = blackboard
        self._config: dict[str, FactionConfig] = {item.id: item for item in bundle.world.factions}

    def ids(self) -> list[str]:
        return list(self._config)

    def get(self, faction_id: str) -> FactionConfig | None:
        return self._config.get(faction_id)

    def name(self, faction_id: str) -> str:
        config = self._config.get(faction_id)
        return (config.name or config.id) if config else faction_id

    def faction_of(self, character_id: str) -> str:
        runtime = str(self._board.get(f"characters.{character_id}.current.faction", "") or "")
        if runtime:
            return runtime
        character = self._bundle.characters.get(character_id)
        return character.faction if character else ""

    def members(self, faction_id: str) -> list[str]:
        return [character_id for character_id in self._bundle.characters if self.faction_of(character_id) == faction_id]

    def stance(self, source_faction: str, target_faction: str) -> float:
        if not source_faction or not target_faction or source_faction == target_faction:
            return 0.0
        config = self._config.get(source_faction)
        if config is not None and target_faction in config.stance:
            return clamp(float(config.stance[target_faction]))
        reverse = self._config.get(target_faction)
        if reverse is not None and source_faction in reverse.stance:
            return clamp(-float(reverse.stance[source_faction]))
        return 0.0

    def stance_between(self, source: str, target: str) -> float:
        return self.stance(self.faction_of(source), self.faction_of(target))

    def record(self, faction_id: str, character_id: str) -> dict[str, Any]:
        stored = self._board.get(f"{self.REPUTATION_KEY}.{faction_id}.{character_id}", None)
        if isinstance(stored, dict):
            return stored
        return {"value": float(stored or 0.0), "history": []}

    def reputation(self, faction_id: str, character_id: str) -> float:
        return float(self.record(faction_id, character_id).get("value", 0.0) or 0.0)

    def adjust_reputation(self, faction_id: str, character_id: str, delta: float, reason: str = "") -> float:
        record = self.record(faction_id, character_id)
        value = clamp(float(record.get("value", 0.0) or 0.0) + delta)
        record["value"] = value
        if reason:
            history = list(record.get("history", []) or [])
            history.append({"tick": self._board.sim_tick(), "reason": reason, "value": value})
            record["history"] = history[-20:]
        self._board.set(f"{self.REPUTATION_KEY}.{faction_id}.{character_id}", record)
        return value

    def territory(self, faction_id: str) -> list[str]:
        config = self._config.get(faction_id)
        return list(config.territory) if config else []

    def at(self, location: str) -> list[str]:
        return [faction_id for faction_id, config in self._config.items() if location in config.territory]

    def allies_of(self, faction_id: str) -> list[str]:
        return [other for other in self._config if self.stance(faction_id, other) >= 40]

    def hostiles_of(self, faction_id: str) -> list[str]:
        return [other for other in self._config if self.stance(faction_id, other) <= -40]

    def prompt_lines(self, character_id: str) -> list[str]:
        faction_id = self.faction_of(character_id)
        if not faction_id:
            return []
        config = self._config.get(faction_id)
        lines = [f"{self.name(faction_id)}（{config.kind}）" if config else faction_id]
        if config is not None:
            lines.extend(f"{self.name(other)}：{value:.0f}" for other, value in sorted(config.stance.items()))
        return lines
