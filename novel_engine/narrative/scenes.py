"""场景层：把动作序列组织为有目标、有阻碍、有转折、有出口的叙事单位。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.config.schemas import GoalConfig
from novel_engine.core.action_categories import is_movement
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.conditions import ConditionContext, evaluate
from novel_engine.core.models import ActionResult, Goal, Scene
from novel_engine.tuning.boundary import SceneBoundaryScorer
from novel_engine.tuning.schemas import TuningConfig


class SceneLayer:
    def __init__(
        self,
        bundle: ConfigBundle,
        blackboard: Blackboard,
        world: Any = None,
        tuning: TuningConfig | None = None,
    ) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._world = world
        self._settings = bundle.narrative.scene_settings
        self._text = bundle.narrative.scene_text
        self._tuning = tuning or TuningConfig()
        self._boundary = SceneBoundaryScorer(self._tuning.scene, self._settings)
        self._counter = 0

    def plan_scene(
        self,
        chapter: int,
        protagonist: str,
        dominant_goal: Goal | None,
        release: bool = False,
        beat: Any = None,
        situation: Any = None,
    ) -> Scene:
        self._counter += 1
        current = self._blackboard.current(protagonist)
        location = str(current.get("location", "") or "")
        scene = self._blackboard.scene()
        participants = self._world.get_present_characters(location) if self._world else []
        situation_goal = self._situation_text("situation_goals", situation, dominant_goal)
        if situation_goal:
            goal = situation_goal
        elif release:
            goal = self._release_text(self._text.release_goals, self._goal_text(protagonist, dominant_goal))
        elif beat is not None:
            goal = beat.goal
        else:
            goal = self._goal_text(protagonist, dominant_goal)
        obstacle = (
            self._situation_text("situation_obstacles", situation, dominant_goal)
            or (self._release_text(self._text.release_obstacles, "") if release else "")
            or self._obstacle(scene, participants)
        )
        if situation is not None:
            participants = sorted(set(participants) | set(situation.participants))
        tension = float(scene.get("tension", 0.5) or 0.5)
        return Scene(
            scene_id=f"scene_{chapter}_{self._counter}",
            chapter=chapter,
            protagonist=protagonist,
            goal=goal,
            obstacle=obstacle,
            location=location,
            participants=participants,
            tick_start=int(self._blackboard.get("sim_tick", 0) or 0),
            tick_end=int(self._blackboard.get("sim_tick", 0) or 0),
            tension_curve=[round(tension, 3)],
            status="running",
            goal_id=dominant_goal.id if dominant_goal else "",
            release=bool(beat.release) if beat is not None else release,
            beat_index=int(beat.index) if beat is not None else 0,
            primary_action=str(beat.primary_action) if beat is not None else "",
            situation=situation.to_dict() if situation is not None else {},
        )

    def _situation_text(self, pool_name: str, situation: Any, dominant_goal: Goal | None) -> str:
        if situation is None:
            return ""
        key = situation.kind if pool_name == "situation_goals" else situation.obstacle
        pools = getattr(self._text, pool_name)
        frames = pools.get(key) or pools.get("default") or []
        if not frames:
            return ""
        template = frames[self._counter % len(frames)]
        return template.format(
            actor=situation.actor_name or "对方",
            location=situation.location,
            event=situation.event,
            goal=situation.thread_goal or (dominant_goal.statement if dominant_goal else ""),
        )

    def _release_text(self, pool: list[str], fallback: str) -> str:
        return pool[self._counter % len(pool)] if pool else fallback

    def _goal_text(self, protagonist: str, dominant_goal: Goal | None) -> str:
        if dominant_goal is None:
            goals = self._text.default_goals
            return goals[self._counter % len(goals)] if goals else self._text.default_goal
        config = next(
            (item for item in self._bundle.character(protagonist).goals if item.id == dominant_goal.id),
            None,
        )
        if config and config.scene_goals:
            return self._located_goal(config, protagonist)
        return dominant_goal.scene_goal or dominant_goal.statement

    def _located_goal(self, config: GoalConfig, protagonist: str) -> str:
        location = str(self._blackboard.location(protagonist))
        location_type = self._world.map.get_type(location) if self._world else ""
        for key in (location_type, location):
            pool = config.scene_goals_by_location.get(key)
            if pool:
                return pool[self._counter % len(pool)]
        return config.scene_goals[self._counter % len(config.scene_goals)]

    def next_scene(
        self,
        chapter: int,
        protagonist: str,
        dominant_goal: Goal | None,
        release: bool = False,
    ) -> Scene:
        return self.plan_scene(chapter, protagonist, dominant_goal, release)

    def check_completion(self, scene: Scene, actions: list[ActionResult], blackboard: Blackboard) -> bool:
        if self._boundary.complete(scene, actions, blackboard):
            return True
        return len(actions) >= 2 and self.outcome(scene, actions) in {"success", "failure", "escape"}

    def outcome(self, scene: Scene, actions: list[ActionResult]) -> str:
        for action in actions:
            metadata = action.metadata or {}
            if metadata.get("rejected"):
                return "failure"
            negotiations = metadata.get("negotiations") or []
            if any(not item.get("success", True) for item in negotiations):
                return "failure"
            if any(item.get("success", False) for item in negotiations):
                return "success"
        threat = str(scene.situation.get("actor", "") or "")
        if threat and actions and is_movement(actions[-1].category):
            return "escape"
        return "neutral"

    def pick_turn(self, scene: Scene, actions: list[ActionResult], blackboard: Blackboard) -> str:
        if not actions:
            return ""
        last = actions[-1]
        note = str(last.metadata.get("twist_note", "") or "")
        if note:
            return note
        frame = self._outcome_text("situation_turns", self.outcome(scene, actions), scene)
        if frame:
            return frame
        if len(actions) >= 2 and actions[0].category != last.category:
            label = self._text.category_labels.get(last.category, last.category)
            value = self._text.turn_texts.get(last.category)
            if isinstance(value, list):
                return value[self._counter % len(value)]
            if value:
                return value
            return f"{label}改变了场景的走向。"
        if len(scene.tension_curve) >= 2 and scene.tension_curve[-1] >= 0.8:
            pool = self._text.turn_text_pool
            return pool[self._counter % len(pool)] if pool else self._text.turn_text
        return ""

    def write_exit(
        self,
        scene: Scene,
        actions: list[ActionResult],
        blackboard: Blackboard,
    ) -> None:
        scene.status = "completed"
        scene.action_ids = [action.action_id for action in actions]
        frame = self._outcome_text("situation_exits", self.outcome(scene, actions), scene)
        exits = self._text.exit_texts or [self._text.exit_text]
        scene.exit = frame or scene.turn or exits[self._counter % len(exits)]
        blackboard.set("last_scene_exit", scene.to_dict())
        history = list(blackboard.get("scene_history", []) or [])
        history.append(scene.to_dict())
        blackboard.set("scene_history", history[-20:])

    def _outcome_text(self, pool_name: str, outcome: str, scene: Scene) -> str:
        pools = getattr(self._text, pool_name)
        frames = pools.get(outcome) or pools.get("default") or []
        if not frames:
            return ""
        template = frames[self._counter % len(frames)]
        situation = scene.situation or {}
        return template.format(
            actor=situation.get("actor_name", "") or "对方",
            location=scene.location,
            event=situation.get("event", ""),
            goal=scene.goal,
        )

    def abort_scene(self, scene: Scene, reason: str, blackboard: Blackboard) -> None:
        scene.status = "aborted"
        scene.exit = reason
        blackboard.set("last_scene_exit", scene.to_dict())

    def _obstacle(self, scene: dict[str, Any], participants: list[str]) -> str:
        context = ConditionContext(blackboard=self._blackboard, scene=scene)
        matches = [rule for rule in self._text.obstacle_rules if evaluate(rule.condition, context)]
        if matches:
            rule = matches[self._counter % len(matches)]
            return rule.text.format(
                present_count=len(participants),
                location=scene.get("location", ""),
                tension=float(scene.get("tension", 0.0) or 0.0),
            )
        return self._text.default_obstacle
