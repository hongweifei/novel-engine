"""全书阶段机。阶段转换按优先级选择，条件使用统一条件表达式。"""

from __future__ import annotations

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.conditions import ConditionContext, evaluate


class PhaseMachine:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._phases = {phase.id: phase for phase in bundle.meta.phases}
        if not self._phases:
            self._phases = {phase.id: phase for phase in bundle.narrative.phases}
        self._transitions = bundle.meta.phase_transitions or bundle.narrative.phase_transitions

    def get_phase(self) -> str:
        phase = self._blackboard.get("narrative_phase")
        if phase in self._phases:
            return str(phase)
        first = next(iter(self._phases), "setup")
        self._blackboard.set("narrative_phase", first)
        return first

    def set_phase(self, phase: str) -> None:
        if phase not in self._phases:
            raise ValueError(f"叙事阶段不存在：{phase}")
        self._blackboard.set("narrative_phase", phase)

    def check_transition(self, context: ConditionContext) -> str | None:
        current = self.get_phase()
        candidates = [item for item in self._transitions if item.from_phase == current]
        candidates.sort(key=lambda item: item.priority, reverse=True)
        for transition in candidates:
            if evaluate(transition.condition, context):
                self.set_phase(transition.to)
                return transition.to
        return None

    def get_goal_phase_factor(self, phase: str) -> float:
        item = self._phases.get(phase)
        return float(item.goal_factor) if item else 1.0

    def get_phase_name(self, phase: str) -> str:
        item = self._phases.get(phase)
        return item.name if item else phase

    def get_phase_description(self, phase: str) -> str:
        item = self._phases.get(phase)
        return item.description if item else ""
