"""计划规划器：按角色目标、地点与关系生成多步计划。"""

from __future__ import annotations

from typing import Any

from novel_engine.agency.plan import Plan, PlanStep

GOAL_PLANS: dict[str, list[tuple[str, str]]] = {
    "goal_silence": [
        ("确认知情者把证据交给了谁", "investigate"),
        ("赶到知情者最后出现的地方", "travel"),
        ("把知情者带离现场", "confront_with_information"),
    ],
    "goal_sell_sword": [
        ("把剑的来路说圆", "bluff"),
        ("赶到买家接应的地点", "travel"),
        ("稳住接手的人", "interrogate"),
    ],
    "goal_heal": [
        ("先止住伤者的血", "heal"),
        ("找出配药缺的那味材料", "investigate"),
        ("让伤者安定下来", "rest"),
    ],
    "goal_revive_sect": [
        ("核对现场留下的痕迹", "investigate"),
        ("赶到能对上线索的地点", "travel"),
        ("向知情人逼问名字", "interrogate"),
    ],
    "goal_protect_daughter": [
        ("确认女儿最后一次被看见的地方", "interrogate"),
        ("赶到她可能被带走的方向", "travel"),
        ("用钱换一条确切消息", "bribe"),
    ],
}


class PlanPlanner:
    def __init__(
        self,
        bundle: Any,
        blackboard: Any,
        world_map: Any,
        relations: Any,
        memory: Any = None,
    ) -> None:
        self._bundle = bundle
        self._board = blackboard
        self._map = world_map
        self._relations = relations
        self._memory = memory
        from novel_engine.agency.categories import GoalCategorizer

        self._categorizer = GoalCategorizer(bundle)

    def category(self, goal_id: str, character_id: str = "") -> str:
        return self._categorizer.categorize(goal_id, character_id)

    def plan(self, character_id: str, goal_id: str, tick: int) -> Plan:
        location = self._board.location(character_id)
        steps: list[PlanStep] = []
        for index, (goal, action_id) in enumerate(self._steps(goal_id)):
            target_location = location
            if action_id == "travel":
                target_location = self._destination(character_id, location, goal_id)
            steps.append(
                PlanStep(
                    index=index,
                    goal=goal,
                    action_id=action_id,
                    location=target_location,
                )
            )
        return Plan(
            character_id=character_id,
            goal_id=goal_id,
            steps=steps,
            created_tick=tick,
        )

    def _steps(self, goal_id: str) -> list[tuple[str, str]]:
        default = GOAL_PLANS.get(goal_id) or [
            ("看清现场还剩什么", "investigate"),
            ("赶到下一个可能的地方", "travel"),
            ("向知情人问出一个名字", "interrogate"),
        ]
        steps = [(goal, action_id) for goal, action_id in default if action_id in self._bundle.actions]
        if self._memory is None:
            return steps
        return self._memory.best_steps(
            goal_id,
            self.category(goal_id),
            steps,
            self._candidates(steps),
        )

    def _candidates(self, steps: list[tuple[str, str]]) -> list[str]:
        candidates: list[str] = []
        for _, action_id in steps:
            profile = self._bundle.action(action_id)
            if action_id == "travel":
                candidates.append("travel")
                continue
            for candidate_id, candidate in self._bundle.actions.items():
                if candidate.target or candidate.target_role:
                    continue
                if candidate.category == profile.category and candidate_id not in candidates:
                    candidates.append(candidate_id)
        return candidates

    def _destination(self, character_id: str, location: str, goal_id: str) -> str:
        neighbors = self._map.neighbors(location)
        if not neighbors:
            return location
        target = self._relations.strongest(character_id)
        candidates = [name for name in neighbors if name]
        if target is not None and target.strength >= 30:
            for name in candidates:
                if name == self._board.location(target.target):
                    return name
        return sorted(candidates, key=lambda item: (len(item), item))[0]
