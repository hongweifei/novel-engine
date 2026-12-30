"""计划执行器：把当前计划步骤转换成具体动作。"""

from __future__ import annotations

from typing import Any

from novel_engine.agency.plan import Plan
from novel_engine.core.action_categories import is_movement
from novel_engine.decision.behavior_tree import BehaviorTreeEngine


class PlanExecutor:
    def __init__(
        self,
        bundle: Any,
        blackboard: Any,
        behavior: BehaviorTreeEngine,
        goals: Any,
        world_map: Any,
    ) -> None:
        self._bundle = bundle
        self._board = blackboard
        self._behavior = behavior
        self._goals = goals
        self._map = world_map

    def next_action(self, character_id: str, plan: Plan, dominant: Any = None) -> Any | None:
        step = plan.current_step()
        if step is None:
            return None
        location = self._board.location(character_id)
        profile = self._bundle.action(step.action_id)
        if is_movement(profile.category):
            if not step.location or step.location == location:
                plan.advance("已在目的地")
                return self.next_action(character_id, plan, dominant)
            action = self._behavior.run_action(
                step.action_id,
                character_id,
                self._dominant(character_id),
                [],
            )
            action.params["destination"] = step.location
            return action
        if profile.target and not self._present(profile.target, location):
            plan.skip(f"目标 {profile.target} 不在场")
            return self.next_action(character_id, plan, dominant)
        return self._behavior.run_action(
            step.action_id,
            character_id,
            dominant or self._dominant(character_id),
            [],
        )

    def _dominant(self, character_id: str) -> Any:
        return self._goals.arbitrate(character_id).dominant

    def _present(self, character_id: str, location: str) -> bool:
        return str(self._board.location(character_id)) == location
