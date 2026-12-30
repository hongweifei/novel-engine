"""学习式意图：从历史行为估计动作类别与目标类别的关联，预测下一次意图。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

EVIDENCE_PATH = "intent_evidence.{actor}"


@dataclass
class LearnedIntent:
    actor: str
    action_category: str
    goal_category: str
    label: str
    confidence: float
    hostile: bool
    urgency: float
    relation_delta: float
    support: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class IntentLearner:
    def __init__(self, bundle: Any, blackboard: Any) -> None:
        self._bundle = bundle
        self._board = blackboard
        self._config = bundle.world.intent_learning

    def reload(self) -> None:
        """按当前配置重建学习参数。"""
        self._config = self._bundle.world.intent_learning

    @property
    def enabled(self) -> bool:
        return bool(self._config.enabled)

    def record(
        self,
        actor: str,
        action_categories: list[str],
        goal_category: str,
        success: bool,
        tick: int,
    ) -> None:
        if not self.enabled or not goal_category:
            return
        stored = list(self._board.get(EVIDENCE_PATH.format(actor=actor), []) or [])
        stored.append(
            {
                "categories": [str(item) for item in action_categories if item],
                "goal_category": goal_category,
                "success": bool(success),
                "tick": int(tick),
            }
        )
        window = int(self._config.window)
        self._board.set(EVIDENCE_PATH.format(actor=actor), stored[-window:])

    def predict(self, actor: str, action_category: str) -> LearnedIntent | None:
        if not self.enabled or not action_category:
            return None
        stored = list(self._board.get(EVIDENCE_PATH.format(actor=actor), []) or [])
        now = self._board.sim_tick()
        decay = float(self._config.decay)
        scores: dict[str, float] = {}
        support: dict[str, int] = {}
        for entry in stored:
            if not isinstance(entry, dict):
                continue
            if action_category not in (entry.get("categories", []) or []):
                continue
            goal_category = str(entry.get("goal_category", ""))
            if not goal_category:
                continue
            age = max(0.0, now - float(entry.get("tick", 0) or 0))
            weight = (1.0 if entry.get("success") else 0.4) * (decay**age)
            scores[goal_category] = scores.get(goal_category, 0.0) + weight
            support[goal_category] = support.get(goal_category, 0) + 1
        if not scores:
            return None
        goal_category = max(scores, key=lambda key: scores[key])
        if support.get(goal_category, 0) < int(self._config.min_evidence):
            return None
        total = sum(scores.values()) or 1.0
        label_config = self._config.labels.get(goal_category)
        return LearnedIntent(
            actor=actor,
            action_category=action_category,
            goal_category=goal_category,
            label=label_config.label if label_config else goal_category,
            confidence=scores[goal_category] / total,
            hostile=bool(label_config.hostile) if label_config else False,
            urgency=float(label_config.urgency) if label_config else 0.0,
            relation_delta=float(label_config.relation_delta) if label_config else 0.0,
            support=support[goal_category],
        )

    def stats(self, actor: str) -> dict[str, Any]:
        stored = list(self._board.get(EVIDENCE_PATH.format(actor=actor), []) or [])
        return {"evidence": len(stored), "window": int(self._config.window), "enabled": self.enabled}
