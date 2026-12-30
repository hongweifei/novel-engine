"""计划记忆：记录计划结果，按历史成功率选择下一步动作。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class PlanOutcome:
    goal_id: str
    steps: list[str]
    success: bool
    category: str = ""
    reason: str = ""
    tick: int = 0
    chapter: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PlanOutcome:
        return cls(
            goal_id=str(data.get("goal_id", "")),
            steps=[str(item) for item in data.get("steps", [])],
            success=bool(data.get("success", False)),
            category=str(data.get("category", "")),
            reason=str(data.get("reason", "")),
            tick=int(data.get("tick", 0) or 0),
            chapter=int(data.get("chapter", 0) or 0),
        )


class PlanMemory:
    def __init__(self, blackboard: Any) -> None:
        self._board = blackboard

    def record(self, outcome: PlanOutcome) -> None:
        stored = self._board.get("plan_memory", []) or []
        self._board.set("plan_memory", (stored + [outcome.to_dict()])[-120:])

    def outcomes(self, goal_id: str) -> list[PlanOutcome]:
        stored = self._board.get("plan_memory", []) or []
        return [
            PlanOutcome.from_dict(item)
            for item in stored
            if isinstance(item, dict) and item.get("goal_id") == goal_id
        ]

    def success_rate(self, goal_id: str, position: int, action_id: str) -> float | None:
        outcomes = [
            item
            for item in self.outcomes(goal_id)
            if len(item.steps) > position and item.steps[position] == action_id
        ]
        if not outcomes:
            return None
        return sum(1 for item in outcomes if item.success) / len(outcomes)

    def best_steps(
        self,
        goal_id: str,
        category: str,
        default: list[tuple[str, str]],
        candidates: list[str] | None = None,
    ) -> list[tuple[str, str]]:
        if candidates is None:
            return default
        result: list[tuple[str, str]] = []
        for position, (label, fallback) in enumerate(default):
            scored: list[tuple[float, str]] = []
            for action_id in candidates:
                rate = self.weighted_rate(goal_id, category, position, action_id)
                if rate is not None:
                    scored.append((rate, action_id))
            if scored:
                rate, action_id = max(scored)
                result.append((label, action_id if rate >= 0.5 else fallback))
            else:
                result.append((label, fallback))
        return result

    def weighted_rate(
        self,
        goal_id: str,
        category: str,
        position: int,
        action_id: str,
    ) -> float | None:
        stored = self._board.get("plan_memory", []) or []
        total = 0.0
        wins = 0.0
        for item in stored:
            if not isinstance(item, dict):
                continue
            steps = item.get("steps", []) or []
            if len(steps) <= position or steps[position] != action_id:
                continue
            same_goal = item.get("goal_id") == goal_id
            same_category = item.get("category") == category
            if not same_goal and not same_category:
                continue
            weight = 1.0 if same_goal else 0.5
            total += weight
            if item.get("success"):
                wins += weight
        if total == 0:
            return None
        return wins / total
