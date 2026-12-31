"""统一模型调用预算：按用途限流，记录延迟与失败。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


class BudgetExceeded(RuntimeError):
    """模型调用超过本章预算。"""


@dataclass
class BudgetLimits:
    render: int = 8
    dialogue: int = 8
    diagnosis: int = 8
    editorial: int = 1
    readers: int = 3
    decision: int = 4
    image: int = 4


@dataclass
class CallRecord:
    purpose: str
    model: str = ""
    ok: bool = True
    latency_ms: int = 0
    tokens: int = 0
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "purpose": self.purpose,
            "model": self.model,
            "ok": self.ok,
            "latency_ms": self.latency_ms,
            "tokens": self.tokens,
            "error": self.error,
        }


@dataclass
class BudgetTracker:
    limits: BudgetLimits = field(default_factory=BudgetLimits)
    used: dict[str, int] = field(default_factory=dict)
    calls: list[CallRecord] = field(default_factory=list)

    def reserve(self, purpose: str) -> None:
        limit = getattr(self.limits, purpose, 0)
        current = self.used.get(purpose, 0)
        if current >= limit:
            raise BudgetExceeded(f"{purpose} 超过本章预算：{limit}")
        self.used[purpose] = current + 1

    def record(
        self,
        purpose: str,
        model: str = "",
        ok: bool = True,
        latency_ms: int = 0,
        tokens: int = 0,
        error: str = "",
    ) -> None:
        self.calls.append(
            CallRecord(
                purpose=purpose,
                model=model,
                ok=ok,
                latency_ms=latency_ms,
                tokens=tokens,
                error=error,
            )
        )

    def usage(self, purpose: str) -> dict[str, Any]:
        calls = [record for record in self.calls if record.purpose == purpose]
        return {
            "limit": getattr(self.limits, purpose, 0),
            "used": self.used.get(purpose, 0),
            "calls": len(calls),
            "failures": sum(1 for record in calls if not record.ok),
            "latency_ms": sum(record.latency_ms for record in calls),
            "errors": [record.error for record in calls if record.error],
        }

    def reset(self) -> None:
        self.used.clear()
        self.calls.clear()

    def snapshot(self) -> dict[str, Any]:
        return {
            "limits": {
                "render": self.limits.render,
                "dialogue": self.limits.dialogue,
                "diagnosis": self.limits.diagnosis,
                "editorial": self.limits.editorial,
                "readers": self.limits.readers,
                "decision": self.limits.decision,
            },
            "used": dict(self.used),
            "usage": {
                purpose: self.usage(purpose)
                for purpose in ("render", "dialogue", "diagnosis", "editorial", "readers", "decision")
            },
            "calls": [record.to_dict() for record in self.calls],
        }
