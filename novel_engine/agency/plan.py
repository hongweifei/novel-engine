"""非玩家角色计划：把目标拆成多步意图，按顺序推进。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

STEP_PENDING = "pending"
STEP_RUNNING = "running"
STEP_DONE = "done"
STEP_FAILED = "failed"


@dataclass
class PlanStep:
    index: int
    goal: str
    action_id: str
    location: str = ""
    status: str = STEP_PENDING
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PlanStep:
        return cls(
            index=int(data.get("index", 0) or 0),
            goal=str(data.get("goal", "")),
            action_id=str(data.get("action_id", "")),
            location=str(data.get("location", "")),
            status=str(data.get("status", STEP_PENDING)),
            reason=str(data.get("reason", "")),
        )


@dataclass
class Plan:
    character_id: str
    goal_id: str
    steps: list[PlanStep] = field(default_factory=list)
    created_tick: int = 0
    status: str = "active"

    def current_step(self) -> PlanStep | None:
        for step in self.steps:
            if step.status in {STEP_PENDING, STEP_RUNNING}:
                return step
        return None

    def advance(self, reason: str = "") -> None:
        step = self.current_step()
        if step is None:
            self.status = "completed"
            return
        step.status = STEP_DONE
        step.reason = reason
        if self.current_step() is None:
            self.status = "completed"

    def fail(self, reason: str) -> None:
        step = self.current_step()
        if step is None:
            return
        step.status = STEP_FAILED
        step.reason = reason
        if self.current_step() is None:
            self.status = "completed"

    def skip(self, reason: str) -> None:
        self.fail(reason)

    @property
    def success(self) -> bool:
        if self.status != "completed" or not self.steps:
            return False
        if any(step.status == STEP_FAILED for step in self.steps):
            return False
        return all(step.status == STEP_DONE for step in self.steps)

    def to_dict(self) -> dict[str, Any]:
        return {
            "character_id": self.character_id,
            "goal_id": self.goal_id,
            "created_tick": self.created_tick,
            "status": self.status,
            "steps": [step.to_dict() for step in self.steps],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Plan:
        return cls(
            character_id=str(data.get("character_id", "")),
            goal_id=str(data.get("goal_id", "")),
            created_tick=int(data.get("created_tick", 0) or 0),
            status=str(data.get("status", "active")),
            steps=[PlanStep.from_dict(item) for item in data.get("steps", [])],
        )
