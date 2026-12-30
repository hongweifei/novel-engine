"""计划规划器：按角色目标、地点与关系生成多步计划。"""

from __future__ import annotations

from typing import Any

from novel_engine.agency.plan import Plan, PlanStep
from novel_engine.core.action_categories import is_movement
from novel_engine.core.conditions import ConditionContext, evaluate


class PlanPlanner:
    def __init__(
        self,
        bundle: Any,
        blackboard: Any,
        world_map: Any,
        relations: Any,
        memory: Any = None,
        beliefs: Any = None,
    ) -> None:
        self._bundle = bundle
        self._board = blackboard
        self._map = world_map
        self._relations = relations
        self._memory = memory
        self._beliefs = beliefs
        from novel_engine.agency.categories import GoalCategorizer

        self._categorizer = GoalCategorizer(bundle)

    def category(self, goal_id: str, character_id: str = "") -> str:
        return self._categorizer.categorize(goal_id, character_id)

    def plan(
        self,
        character_id: str,
        goal_id: str,
        tick: int,
        scene: dict | None = None,
        exclude: set[str] | None = None,
    ) -> Plan:
        location = self._board.location(character_id)
        steps: list[PlanStep] = []
        selected = self._steps(character_id, goal_id, scene, exclude)
        for index, (goal, action_id) in enumerate(selected):
            target_location = location
            if is_movement(self._bundle.action(action_id).category):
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

    def _steps(
        self,
        character_id: str,
        goal_id: str,
        scene: dict | None = None,
        exclude: set[str] | None = None,
    ) -> list[tuple[str, str]]:
        goal = self._find_goal(character_id, goal_id)
        if goal is not None and goal.plan_steps:
            context = ConditionContext(blackboard=self._board, character_id=character_id, scene=scene or {})
            steps: list[tuple[str, str]] = []
            for position, step in enumerate(goal.plan_steps):
                if step.when is not None and not evaluate(step.when, context):
                    continue
                candidates = [
                    candidate
                    for candidate in [step.action, *step.alternatives]
                    if candidate in self._bundle.actions and candidate not in (exclude or set())
                ]
                if not candidates:
                    continue
                action = self._choose_step(goal.id, character_id, position, candidates)
                steps.append((step.goal or goal.scene_goal or goal.statement, action))
            return steps
        default = [
            (label, action)
            for label, action in self._default_steps(character_id, goal)
            if action not in (exclude or set())
        ]
        if self._memory is None:
            return default
        return self._memory.best_steps(
            goal_id,
            self.category(goal_id, character_id),
            default,
            [item for item in self._candidates(default) if item not in (exclude or set())],
        )

    def _choose_step(self, goal_id: str, character_id: str, position: int, candidates: list[str]) -> str:
        if len(candidates) == 1 or self._memory is None:
            return candidates[0]
        category = self.category(goal_id, character_id)
        scored = [
            (float(self._memory.weighted_rate(goal_id, category, position, candidate) or 0.0), candidate)
            for candidate in candidates
        ]
        scored.sort(key=lambda item: item[0], reverse=True)
        best_rate, best_action = scored[0]
        return best_action if best_rate >= 0.5 else candidates[0]

    def _default_steps(self, character_id: str, goal: Any | None) -> list[tuple[str, str]]:
        if goal is None:
            return []
        goals = list(goal.scene_goals) or [goal.scene_goal or goal.statement]
        actions = self._affinity_actions(goal.id)
        if not actions:
            return []
        return [(goals[index % len(goals)], actions[index % len(actions)]) for index in range(3)]

    def _affinity_actions(self, goal_id: str) -> list[str]:
        scored = [
            (float(profile.goal_affinity.get(goal_id, 0.0)), action_id)
            for action_id, profile in self._bundle.actions.items()
            if profile.goal_affinity.get(goal_id, 0.0) > 0
        ]
        scored.sort(reverse=True)
        if scored:
            return [action_id for _, action_id in scored[:4]]
        generic = [
            action_id
            for action_id, profile in self._bundle.actions.items()
            if not profile.target and not profile.target_role
        ]
        return generic[:3]

    def _find_goal(self, character_id: str, goal_id: str) -> Any | None:
        candidates = []
        if character_id and character_id in self._bundle.characters:
            candidates.append(self._bundle.character(character_id))
        candidates.extend(self._bundle.characters.values())
        for character in candidates:
            for goal in character.goals:
                if goal.id == goal_id:
                    return goal
        return None

    def _candidates(self, steps: list[tuple[str, str]]) -> list[str]:
        candidates: list[str] = []
        for _, action_id in steps:
            profile = self._bundle.action(action_id)
            if is_movement(profile.category):
                candidates.append(action_id)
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
            believed = self._beliefs.value(character_id, f"location:{target.target}") if self._beliefs else None
            goal_location = believed or self._board.location(target.target)
            for name in candidates:
                if name == goal_location:
                    return name
        return sorted(candidates, key=lambda item: (len(item), item))[0]
