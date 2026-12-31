"""目标系统：激活、仲裁、禁忌与生命周期。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.conditions import ConditionContext, evaluate
from novel_engine.core.models import ArbitrationResult, Goal
from novel_engine.errors import GoalError


class GoalSystem:
    def __init__(
        self,
        bundle: ConfigBundle,
        blackboard: Blackboard,
        narrative: Any = None,
        needs: Any = None,
        memory: Any = None,
        power_system: Any = None,
    ) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._narrative = narrative
        self._needs = needs
        self._memory = memory
        self._power_system = power_system

    def bind(self, needs: Any = None, memory: Any = None) -> None:
        self._needs = needs
        self._memory = memory

    def _context(self, character_id: str, scene: dict[str, Any]) -> ConditionContext:
        return ConditionContext(
            blackboard=self._blackboard,
            character_id=character_id,
            scene=scene,
            power_system=self._power_system,
            narrative=self._narrative,
            goals=self,
            needs=self._needs,
            memory=self._memory,
        )

    def activate(self, character_id: str, scene: dict[str, Any], blackboard: Blackboard | None = None) -> None:
        board = blackboard or self._blackboard
        character = self._bundle.character(character_id)
        context = self._context(character_id, scene)
        for config in character.goals:
            activation = config.activation or {}
            condition = activation.get("condition")
            active = evaluate(condition, context) if condition is not None else True
            state = "active" if active else "latent"
            urgency = 0.0
            if active:
                urgency = float(activation.get("base_urgency", 50))
                for factor in activation.get("scene_factors", []):
                    if evaluate(factor.get("condition"), context):
                        urgency *= float(factor.get("multiplier", 1.0))
                for link in activation.get("need_links", []):
                    need_id = link.get("need_id")
                    if self._needs and self._needs.is_urgent(character_id, need_id):
                        urgency += float(link.get("delta", 0))
                if self._memory and config.origin:
                    memory_id = config.origin.get("memory_id")
                    if memory_id and self._memory.is_triggered(character_id, memory_id):
                        urgency += float(activation.get("memory_delta", 0))
                urgency = min(200.0, urgency)
            board.set(
                f"characters.{character_id}.goals.{config.id}",
                {
                    "state": state,
                    "urgency": round(urgency, 2),
                    "progress": board.get(f"characters.{character_id}.goals.{config.id}.progress", 0.0),
                    "last_dominant_chapter": int(
                        board.get(f"characters.{character_id}.goals.{config.id}.last_dominant_chapter", -999) or -999
                    ),
                    "completed_at": board.get(f"characters.{character_id}.goals.{config.id}.completed_at"),
                },
            )

    def arbitrate(self, character_id: str, blackboard: Blackboard | None = None) -> ArbitrationResult:
        board = blackboard or self._blackboard
        character = self._bundle.character(character_id)
        chapter = int(board.get("current_chapter", 1) or 1)
        phase = str(board.get("narrative_phase", "setup"))
        phase_factor = self._narrative.get_goal_phase_factor(phase) if self._narrative else 1.0
        scored: list[tuple[float, Goal]] = []
        for config in character.goals:
            state = board.get(f"characters.{character_id}.goals.{config.id}.state", "latent")
            if state not in {"active", "dominant", "constraining"}:
                continue
            urgency = float(board.get(f"characters.{character_id}.goals.{config.id}.urgency", 0) or 0)
            last = int(board.get(f"characters.{character_id}.goals.{config.id}.last_dominant_chapter", -999) or -999)
            freshness = 1.0 + min(0.8, max(0, chapter - last) / 10.0)
            weight = config.priority * urgency / 100.0 * phase_factor * freshness
            goal = Goal(
                id=config.id,
                owner=config.owner or character_id,
                priority=config.priority,
                lifetime=config.lifetime,
                statement=config.statement,
                scene_goal=config.scene_goal,
                activation=config.activation,
                completion=config.completion,
                origin=config.origin,
                taboo=list(config.taboo),
                state=state,
                urgency=urgency,
                last_dominant_chapter=last,
            )
            scored.append((weight, goal))
        scored.sort(key=lambda item: item[0], reverse=True)
        if not scored:
            return ArbitrationResult(None, [], set(), [], [], [])
        dominant = scored[0][1]
        constraints = [goal for _, goal in scored[1:]]
        forbidden: set[str] = set(dominant.taboo)
        tone_limits: list[str] = []
        avoid_topics: list[str] = []
        avoid_register: list[str] = []
        for goal in constraints:
            forbidden.update(goal.taboo)
            extra = self._bundle.character(character_id).goals
            config = next((item for item in extra if item.id == goal.id), None)
            if config is not None:
                extras = config.model_extra or {}
                tone_limits.extend(extras.get("tone_limits", []))
                avoid_topics.extend(extras.get("avoid_topics", []))
                avoid_register.extend(extras.get("avoid_register", []))
        for goal in [dominant, *constraints]:
            board.set(
                f"characters.{character_id}.goals.{goal.id}.state", "dominant" if goal is dominant else "constraining"
            )
        board.set(f"characters.{character_id}.goals.{dominant.id}.last_dominant_chapter", chapter)
        return ArbitrationResult(dominant, constraints, forbidden, tone_limits, avoid_topics, avoid_register)

    def adjust_urgency(self, goal_id: str, delta: float, character_id: str | None = None) -> None:
        target = character_id or self._find_owner(goal_id)
        if target is None:
            raise GoalError(f"目标不存在：{goal_id}")
        current = float(self._blackboard.get(f"characters.{target}.goals.{goal_id}.urgency", 0) or 0)
        self._blackboard.set(f"characters.{target}.goals.{goal_id}.urgency", max(0.0, current + delta))

    def complete(self, goal_id: str, character_id: str | None = None) -> None:
        target = character_id or self._find_owner(goal_id)
        if target is None:
            raise GoalError(f"目标不存在：{goal_id}")
        config = next((item for item in self._bundle.character(target).goals if item.id == goal_id), None)
        if config is None:
            raise GoalError(f"目标不存在：{goal_id}")
        on_complete = (config.completion or {}).get("on_complete", "keep")
        chapter = int(self._blackboard.get("current_chapter", 1) or 1)
        if on_complete == "retire":
            self._blackboard.delete(f"characters.{target}.goals.{goal_id}")
            return
        state = "latent" if on_complete == "keep" else "completed"
        self._blackboard.set(f"characters.{target}.goals.{goal_id}.state", state)
        self._blackboard.set(f"characters.{target}.goals.{goal_id}.completed_at", chapter)

    def get_active_goals(self, character_id: str) -> list[Goal]:
        character = self._bundle.character(character_id)
        result: list[Goal] = []
        for config in character.goals:
            state = self._blackboard.get(f"characters.{character_id}.goals.{config.id}.state", "latent")
            if state in {"active", "dominant", "constraining"}:
                result.append(
                    Goal(
                        id=config.id,
                        owner=config.owner or character_id,
                        priority=config.priority,
                        lifetime=config.lifetime,
                        statement=config.statement,
                        scene_goal=config.scene_goal,
                        activation=config.activation,
                        completion=config.completion,
                        origin=config.origin,
                        taboo=list(config.taboo),
                        state=state,
                        urgency=float(
                            self._blackboard.get(f"characters.{character_id}.goals.{config.id}.urgency", 0) or 0
                        ),
                    )
                )
        return result

    def has(self, goal_id: str) -> bool:
        return self._find_owner(goal_id) is not None

    def get_field(self, goal_id: str, field_name: str) -> Any:
        owner = self._find_owner(goal_id)
        if owner is None:
            return None
        return self._blackboard.get(f"characters.{owner}.goals.{goal_id}.{field_name}")

    def get_state(self, goal_id: str) -> str | None:
        return self.get_field(goal_id, "state")

    def add_progress(self, character_id: str, goal_id: str, amount: float) -> float:
        key = f"characters.{character_id}.goals.{goal_id}.progress"
        current = float(self._blackboard.get(key, 0) or 0)
        value = round(current + max(0.0, float(amount)), 2)
        self._blackboard.set(key, value)
        return value

    def progress(self, character_id: str, goal_id: str) -> float:
        return float(self._blackboard.get(f"characters.{character_id}.goals.{goal_id}.progress", 0) or 0)

    def target(self, goal_id: str) -> float:
        owner = self._find_owner(goal_id)
        if owner is None:
            return 0.0
        config = next((item for item in self._bundle.character(owner).goals if item.id == goal_id), None)
        if config is None:
            return 0.0
        return float((config.completion or {}).get("target", 4))

    def milestone(self, character_id: str, goal_id: str) -> bool:
        target = self.target(goal_id)
        return target > 0 and self.progress(character_id, goal_id) >= target

    def _find_owner(self, goal_id: str) -> str | None:
        for character in self._bundle.characters.values():
            if any(goal.id == goal_id for goal in character.goals):
                return character.id
        return None
