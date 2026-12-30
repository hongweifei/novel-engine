"""场景边界打分。把类别、地点、目标、张力与长度合成一个可配置分数。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.schemas import SceneSettingsConfig
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.models import ActionResult, Scene
from novel_engine.tuning.schemas import SceneTuning


class SceneBoundaryScorer:
    def __init__(self, tuning: SceneTuning, settings: SceneSettingsConfig) -> None:
        self._tuning = tuning
        self._settings = settings

    def features(self, scene: Scene, actions: list[ActionResult], blackboard: Blackboard) -> dict[str, float]:
        current_location = blackboard.location(scene.protagonist)
        current_goal = str(blackboard.get("arbitration.dominant.id", "") or "")
        category_change = (
            1.0
            if (len(actions) >= self._settings.category_change_after and actions[0].category != actions[-1].category)
            else 0.0
        )
        location_change = (
            1.0
            if (
                len(actions) >= self._settings.location_change_after
                and current_location
                and current_location != scene.location
            )
            else 0.0
        )
        goal_change = (
            1.0
            if (
                len(actions) >= self._tuning.goal_change_actions
                and scene.goal_id
                and current_goal
                and current_goal != scene.goal_id
            )
            else 0.0
        )
        tension = 1.0 if scene.tension_curve and scene.tension_curve[-1] >= 0.8 else 0.0
        length = len(actions) / max(1, self._settings.max_actions)
        clues = sum(1 for action in actions if action.category == "investigation")
        clue = min(1.0, clues / max(1, self._settings.clues_per_scene))
        return {
            "category": category_change,
            "location": location_change,
            "goal": goal_change,
            "tension": tension,
            "length": length,
            "clue": clue,
        }

    def score(self, features: dict[str, float]) -> float:
        return (
            features["category"] * self._tuning.category_weight
            + features["location"] * self._tuning.location_weight
            + features["goal"] * self._tuning.goal_weight
            + features["tension"] * self._tuning.tension_weight
            + features["length"] * self._tuning.length_weight
        )

    def complete(self, scene: Scene, actions: list[ActionResult], blackboard: Blackboard) -> bool:
        if not actions:
            return False
        if scene.status == "aborted":
            return True
        if len(actions) >= self._settings.max_actions:
            return True
        if (
            self._settings.completion_flag
            and blackboard.flag(self._settings.completion_flag)
            and actions[-1].action_id == self._settings.completion_action
        ):
            return True
        if len(actions) < self._tuning.min_actions:
            return False
        return self.score(self.features(scene, actions, blackboard)) >= self._tuning.threshold

    def describe(self, scene: Scene, actions: list[ActionResult], blackboard: Blackboard) -> dict[str, Any]:
        features = self.features(scene, actions, blackboard)
        return {"features": features, "score": self.score(features), "threshold": self._tuning.threshold}
