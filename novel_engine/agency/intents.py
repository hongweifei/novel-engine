"""意图推断：规则匹配与学习式预测共同给出角色意图。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from novel_engine.agency.intent_learning import IntentLearner
from novel_engine.config.schemas import IntentRuleConfig
from novel_engine.core.action_categories import is_hostile
from novel_engine.core.listeners import ListenerScope


@dataclass
class Intent:
    observer: str
    actor: str
    label: str
    confidence: float
    evidence: int
    hostile: bool
    fresh: bool
    tick: float
    source: str = "rule"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class IntentModel:
    def __init__(self, bundle: Any, blackboard: Any) -> None:
        self._bundle = bundle
        self._board = blackboard
        self._rules: list[IntentRuleConfig] = list(bundle.world.intent_rules)
        self._learner = IntentLearner(bundle, blackboard)
        self._deception = bundle.world.deception
        self._listeners = ListenerScope()
        self._listeners.watch(blackboard, "config.revision", lambda _: self.reload())

    def close(self) -> None:
        self._listeners.close()

    def reload(self) -> None:
        """按当前配置重建规则、情绪与学习参数。"""
        self._rules = list(self._bundle.world.intent_rules)
        self._deception = self._bundle.world.deception
        self._learner.reload()

    @property
    def learner(self) -> IntentLearner:
        return self._learner

    def infer(self, observer: str, actor: str, event: dict[str, Any]) -> list[Intent]:
        if observer == actor:
            return []
        data = event.get("data", {}) or {}
        category = str(data.get("category", ""))
        target = str(data.get("target", ""))
        action_id = str(data.get("action", ""))
        tags = set(self._tags(action_id))
        result: list[Intent] = []
        for rule in self._rules:
            if rule.categories and category not in rule.categories:
                continue
            if rule.tags and not (tags & set(rule.tags)):
                continue
            if rule.target_self and target != observer:
                continue
            if not rule.categories and not rule.tags and not rule.target_self:
                continue
            result.append(self._store(observer, actor, rule.intent, rule.confidence, rule.hostile, growth=0.05))
        if self._learner.enabled and category:
            learned = self._learner.predict(actor, category)
            if learned is not None:
                result.append(
                    self._store(
                        observer,
                        actor,
                        learned.label,
                        learned.confidence,
                        learned.hostile,
                        growth=0.0,
                        source="learned",
                    )
                )
        self._note_dissonance(observer, actor, category)
        return result

    def suspicion(self, observer: str, actor: str) -> float:
        if not self._deception.enabled:
            return 0.0
        stored = self._board.get(self._suspicion_path(observer, actor), None)
        if not isinstance(stored, dict):
            return 0.0
        value = float(stored.get("value", 0.0) or 0.0)
        age = max(0.0, self._board.sim_tick() - float(stored.get("tick", 0) or 0))
        return min(1.0, value * (self._deception.decay**age))

    def _note_dissonance(self, observer: str, actor: str, category: str) -> None:
        if not self._deception.enabled or not is_hostile(category):
            return
        top = self.top(observer, actor)
        if top is None or top.hostile:
            return
        path = self._suspicion_path(observer, actor)
        stored = self._board.get(path, None)
        evidence = int(stored.get("evidence", 0) or 0) + 1 if isinstance(stored, dict) else 1
        value = min(1.0, self.suspicion(observer, actor) + self._deception.dissonance)
        self._board.set(
            path,
            {"value": value, "evidence": evidence, "tick": self._board.sim_tick()},
        )

    def _suspicion_path(self, observer: str, actor: str) -> str:
        return f"suspicion.{observer}.{actor}"

    def _tags(self, action_id: str) -> list[str]:
        profile = self._bundle.actions.get(action_id) if action_id else None
        return list(profile.tags) if profile else []

    def _store(
        self,
        observer: str,
        actor: str,
        label: str,
        base_confidence: float,
        hostile: bool,
        growth: float = 0.05,
        source: str = "rule",
    ) -> Intent:
        tick = self._board.sim_tick()
        stored = self._board.get(f"intents.{observer}.{actor}", []) or []
        existing = next((item for item in stored if item.get("label") == label), None)
        evidence = int(existing.get("evidence", 0) or 0) + 1 if isinstance(existing, dict) else 1
        confidence = min(1.0, float(base_confidence) + growth * (evidence - 1))
        entry = {
            "label": label,
            "confidence": confidence,
            "evidence": evidence,
            "hostile": hostile,
            "source": source,
            "tick": tick,
        }
        stored = [item for item in stored if item.get("label") != label] + [entry]
        self._board.set(f"intents.{observer}.{actor}", stored)
        return Intent(
            observer=observer,
            actor=actor,
            label=label,
            confidence=confidence,
            evidence=evidence,
            hostile=hostile,
            fresh=evidence == 1,
            tick=tick,
            source=source,
        )

    def top(self, observer: str, actor: str) -> Intent | None:
        stored = self._board.get(f"intents.{observer}.{actor}", []) or []
        if not stored:
            return None
        entry = max(stored, key=lambda item: float(item.get("confidence", 0.0) or 0.0))
        return Intent(
            observer=observer,
            actor=actor,
            label=str(entry.get("label", "")),
            confidence=float(entry.get("confidence", 0.0) or 0.0),
            evidence=int(entry.get("evidence", 0) or 0),
            hostile=bool(entry.get("hostile", False)),
            fresh=False,
            tick=float(entry.get("tick", 0) or 0),
            source=str(entry.get("source", "rule")),
        )

    def snapshot(self, observer: str) -> list[Intent]:
        stored = self._board.get(f"intents.{observer}", {}) or {}
        result: list[Intent] = []
        for actor, entries in stored.items():
            for entry in entries:
                result.append(
                    Intent(
                        observer=observer,
                        actor=actor,
                        label=str(entry.get("label", "")),
                        confidence=float(entry.get("confidence", 0.0) or 0.0),
                        evidence=int(entry.get("evidence", 0) or 0),
                        hostile=bool(entry.get("hostile", False)),
                        fresh=False,
                        tick=float(entry.get("tick", 0) or 0),
                        source=str(entry.get("source", "rule")),
                    )
                )
        return result
