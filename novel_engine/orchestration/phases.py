"""世界模拟的阶段与报告：把一次推进拆成可观测的固定步骤。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum


class SimulationPhase(str, Enum):
    TIME = "time"
    SETTLE = "settle"
    DECISION = "decision"
    RESOLUTION = "resolution"
    APPLY = "apply"
    GOSSIP = "gossip"


@dataclass
class SimulationReport:
    ticks: float = 0.0
    due_agents: int = 0
    planned: int = 0
    interrupted: int = 0
    replanned: int = 0
    parallel: int = 0
    isolated: int = 0
    side_effects: int = 0
    applied: int = 0
    events: int = 0
    resource_alerts: int = 0
    phases: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)
