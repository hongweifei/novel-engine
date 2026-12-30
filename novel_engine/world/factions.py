"""阵营系统：成员归属、阵营关系、领地与个人声望。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.schemas import FactionConfig
from novel_engine.core.listeners import ListenerScope

STANCE_PATH = "faction_stance.{source}.{target}"
REPUTATION_PATH = "faction_reputation.{faction}.{character}"
FEEDBACK_PATH = "faction_feedback.{faction}.{character}"
CONTROL_PATH = "faction_control.{location}"


def clamp(value: float, low: float = -100.0, high: float = 100.0) -> float:
    return max(low, min(high, value))


class FactionSystem:
    REPUTATION_KEY = "faction_reputation"

    def __init__(self, bundle: Any, blackboard: Any) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._config: dict[str, FactionConfig] = {item.id: item for item in bundle.world.factions}
        self._listeners = ListenerScope()
        self._listeners.watch(blackboard, "config.revision", lambda _: self.reload())

    def close(self) -> None:
        self._listeners.close()

    def reload(self) -> None:
        """按当前配置重建阵营索引。"""
        self._config = {item.id: item for item in self._bundle.world.factions}

    def ids(self) -> list[str]:
        return list(self._config)

    def get(self, faction_id: str) -> FactionConfig | None:
        return self._config.get(faction_id)

    def name(self, faction_id: str) -> str:
        config = self._config.get(faction_id)
        return (config.name or config.id) if config else faction_id

    def faction_of(self, character_id: str) -> str:
        runtime = str(self._blackboard.get(f"characters.{character_id}.current.faction", "") or "")
        if runtime:
            return runtime
        character = self._bundle.characters.get(character_id)
        return character.faction if character else ""

    def members(self, faction_id: str) -> list[str]:
        return [character_id for character_id in self._bundle.characters if self.faction_of(character_id) == faction_id]

    def _stance_record(self, source_faction: str, target_faction: str) -> dict[str, Any]:
        stored = self._blackboard.get(STANCE_PATH.format(source=source_faction, target=target_faction), None)
        if isinstance(stored, dict):
            return stored
        if stored is not None:
            return {"value": float(stored), "history": []}
        return {"value": 0.0, "history": [], "runtime": False}

    def stance(self, source_faction: str, target_faction: str) -> float:
        if not source_faction or not target_faction or source_faction == target_faction:
            return 0.0
        stored = self._blackboard.get(STANCE_PATH.format(source=source_faction, target=target_faction), None)
        if isinstance(stored, dict) and stored.get("runtime"):
            return clamp(float(stored.get("value", 0.0) or 0.0))
        config = self._config.get(source_faction)
        if config is not None and target_faction in config.stance:
            return clamp(float(config.stance[target_faction]))
        reverse = self._config.get(target_faction)
        if reverse is not None and source_faction in reverse.stance:
            return clamp(-float(reverse.stance[source_faction]))
        return 0.0

    def adjust_stance(self, source_faction: str, target_faction: str, delta: float, reason: str = "") -> float:
        if not source_faction or not target_faction or source_faction == target_faction:
            return 0.0
        value = clamp(self.stance(source_faction, target_faction) + delta)
        self._write_stance(source_faction, target_faction, value, reason)
        self._write_stance(target_faction, source_faction, -value, reason)
        return value

    def _write_stance(self, source_faction: str, target_faction: str, value: float, reason: str) -> None:
        record = self._stance_record(source_faction, target_faction)
        record["value"] = value
        record["runtime"] = True
        if reason:
            history = list(record.get("history", []) or [])
            history.append({"tick": self._blackboard.sim_tick(), "reason": reason, "value": value})
            record["history"] = history[-20:]
        self._blackboard.set(STANCE_PATH.format(source=source_faction, target=target_faction), record)

    def stance_between(self, source: str, target: str) -> float:
        return self.stance(self.faction_of(source), self.faction_of(target))

    def attitude(self, source: str, target: str) -> float:
        value = self.stance_between(source, target)
        target_faction = self.faction_of(target)
        if not target_faction:
            return clamp(value)
        config = self._config.get(target_faction)
        weight = config.dynamics.reputation_weight if config else 0.0
        return clamp(value + self.reputation(target_faction, source) * weight)

    def join(self, faction_id: str, character_id: str) -> bool:
        config = self._config.get(faction_id)
        if config is None or not config.dynamics.join_enabled:
            return False
        self._blackboard.set(f"characters.{character_id}.current.faction", faction_id)
        return True

    def try_recruit(self, character_id: str) -> str:
        if self.faction_of(character_id):
            return self.faction_of(character_id)
        best = ""
        best_reputation = -100.0
        for faction_id, config in self._config.items():
            if not config.dynamics.recruit_enabled:
                continue
            reputation = self.reputation(faction_id, character_id)
            if reputation >= config.dynamics.recruit_threshold and reputation > best_reputation:
                best = faction_id
                best_reputation = reputation
        if best:
            self.join(best, character_id)
        return best

    def leave(self, character_id: str) -> bool:
        faction_id = self.faction_of(character_id)
        config = self._config.get(faction_id)
        if config is None or not config.dynamics.leave_enabled:
            return False
        self._blackboard.delete(f"characters.{character_id}.current.faction")
        return True

    def record(self, faction_id: str, character_id: str) -> dict[str, Any]:
        stored = self._blackboard.get(REPUTATION_PATH.format(faction=faction_id, character=character_id), None)
        if isinstance(stored, dict):
            return stored
        return {"value": float(stored or 0.0), "history": []}

    def reputation(self, faction_id: str, character_id: str) -> float:
        return float(self.record(faction_id, character_id).get("value", 0.0) or 0.0)

    def adjust_reputation(
        self,
        faction_id: str,
        character_id: str,
        delta: float,
        reason: str = "",
        feedback: bool = True,
    ) -> float:
        record = self.record(faction_id, character_id)
        value = clamp(float(record.get("value", 0.0) or 0.0) + delta)
        record["value"] = value
        if reason:
            history = list(record.get("history", []) or [])
            history.append({"tick": self._blackboard.sim_tick(), "reason": reason, "value": value})
            record["history"] = history[-20:]
        self._blackboard.set(REPUTATION_PATH.format(faction=faction_id, character=character_id), record)
        if feedback:
            self.apply_feedback(faction_id, character_id)
        return value

    def apply_feedback(self, faction_id: str, character_id: str) -> float:
        config = self._config.get(faction_id)
        if config is None or config.dynamics.reputation_to_stance <= 0:
            return 0.0
        other = self.faction_of(character_id)
        if not other or other == faction_id:
            return 0.0
        reputation = self.reputation(faction_id, character_id)
        threshold = config.dynamics.reputation_threshold
        if abs(reputation) < threshold:
            return 0.0
        direction = 1 if reputation > 0 else -1
        key = FEEDBACK_PATH.format(faction=faction_id, character=character_id)
        if int(self._blackboard.get(key, 0) or 0) == direction:
            return 0.0
        self._blackboard.set(key, direction)
        return self.adjust_stance(
            faction_id,
            other,
            direction * config.dynamics.reputation_to_stance,
            f"reputation:{character_id}",
        )

    def controller(self, location: str) -> str:
        stored = str(self._blackboard.get(CONTROL_PATH.format(location=location), "") or "")
        if stored:
            return stored
        for faction_id, config in self._config.items():
            if location in config.territory:
                return faction_id
        return ""

    def update_control(self, location: str) -> str:
        members = [
            character_id
            for character_id in self._bundle.characters
            if self._blackboard.location(character_id) == location and self.faction_of(character_id)
        ]
        if not members:
            return self.controller(location)
        scores: dict[str, float] = {}
        for character_id in members:
            faction_id = self.faction_of(character_id)
            scores[faction_id] = (
                scores.get(faction_id, 0.0) + 1.0 + max(0.0, self.reputation(faction_id, character_id)) / 100.0
            )
        winner = max(scores, key=lambda key: scores[key])
        self._blackboard.set(CONTROL_PATH.format(location=location), winner)
        return winner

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
            lines.extend(f"{self.name(other)}：{self.stance(faction_id, other):.0f}" for other in sorted(config.stance))
        return lines
