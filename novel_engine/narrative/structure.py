"""叙事结构门面：阶段、卷、伏笔、汇合、作者意图、情绪、跳跃、场景、陷阱与实例。"""

from __future__ import annotations

from typing import Any, ClassVar

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.conditions import ConditionContext
from novel_engine.core.models import ActionResult
from novel_engine.narrative.arcs import (
    ArcManager,
    ConvergenceManager,
    ForeshadowingRegistry,
)
from novel_engine.narrative.emotion import EmotionSystem
from novel_engine.narrative.instances import InstanceSystem
from novel_engine.narrative.intent import AuthorialIntentSystem
from novel_engine.narrative.phases import PhaseMachine
from novel_engine.narrative.scenes import SceneLayer
from novel_engine.narrative.skips import TimeSkipSystem
from novel_engine.narrative.traps import NarrativeTrapSystem
from novel_engine.tuning.schemas import TuningConfig


class NarrativeStructure:
    _ARC_INTENSITY: ClassVar[dict[str, float]] = {
        "setup": 0.3,
        "development": 0.5,
        "escalation": 0.7,
        "climax": 0.8,
        "resolution": 0.4,
    }

    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard, tuning: TuningConfig | None = None) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._tuning = tuning or TuningConfig()
        self.phases = PhaseMachine(bundle, blackboard)
        self.arcs = ArcManager(bundle, blackboard)
        self.foreshadowing = ForeshadowingRegistry(bundle, blackboard)
        self.convergence = ConvergenceManager(bundle, blackboard, self.arcs)
        self.intent = AuthorialIntentSystem(bundle, blackboard)
        self.emotion = EmotionSystem(bundle, blackboard, self._tuning)
        self.skips = TimeSkipSystem(bundle, blackboard)
        self.scenes = SceneLayer(bundle, blackboard, tuning=self._tuning)
        self.traps = NarrativeTrapSystem(bundle, blackboard)
        self.instances = InstanceSystem(bundle, blackboard)

    def bind_world(self, needs: Any, world: Any) -> None:
        self.skips = TimeSkipSystem(self._bundle, self._blackboard, needs, world)
        self.scenes = SceneLayer(self._bundle, self._blackboard, world, tuning=self._tuning)

    def get_phase(self) -> str:
        return self.phases.get_phase()

    def check_phase_transition(self, context: ConditionContext) -> str | None:
        return self.phases.check_transition(context)

    def get_current_arc(self):
        return self.arcs.get_current_arc()

    def get_arc_phase(self, arc_id: str | None = None) -> str:
        return self.arcs.get_arc_phase(arc_id)

    def get_arc_field(self, field_name: str) -> Any:
        return self.arcs.get_arc_field(field_name)

    def get_chapter_intensity(self) -> float:
        chapter = int(self._blackboard.get("current_chapter", 1) or 1)
        return self.emotion.get_intensity(chapter) * 100

    def get_emotion(self, chapter: int) -> dict[str, Any]:
        return self.emotion.get_chapter_emotion(chapter)

    def get_emotion_modifier(self, chapter: int) -> float:
        return self.emotion.get_modifier(chapter)

    def record_emotion(self, chapter: int, emotion: dict[str, Any]) -> None:
        self.emotion.record(chapter, emotion)

    def get_authorial_intent(self) -> dict[str, Any]:
        return self.intent.get_intent()

    def get_motif_urgency(self, motif_id: str, chapter: int) -> float:
        return self.intent.get_motif_urgency(motif_id, chapter)

    def get_action_motif_urgency(self, action_id: str, tags: list[str], chapter: int) -> float:
        return self.intent.get_action_urgency(action_id, tags, chapter)

    def record_motif_action(self, action_id: str, tags: list[str], chapter: int) -> list[str]:
        return self.intent.record_action(action_id, tags, chapter)

    def plan_time_skip(self, from_chapter: int, to_chapter: int) -> dict[str, Any] | None:
        return self.skips.plan(from_chapter, to_chapter)

    def sync_after_skip(self, span: dict[str, Any]) -> None:
        self.skips.sync_after_skip(span, self._blackboard)

    def render_time_skip(self, skip: dict[str, Any]) -> str:
        return self.skips.render(skip, self._blackboard)

    def check_twists(self, action: ActionResult) -> Any:
        return self.traps.check_twists(action, self._blackboard)

    def check_hidden_rules(self, character_id: str) -> list[dict[str, Any]]:
        return self.traps.check_hidden_rules(character_id, self._blackboard)

    def check_betrayals(self) -> list[dict[str, Any]]:
        return self.traps.check_betrayals(self._blackboard)

    def check_desperation(self, character_id: str) -> bool:
        return self.traps.check_desperation(character_id, self._blackboard)

    def resolve_desperation(self, character_id: str) -> list[dict[str, Any]]:
        return self.traps.resolve_desperation(character_id, self._blackboard)

    def apply_retroactive_foreshadowing(self, betrayal_id: str) -> list[dict[str, Any]]:
        return self.traps.apply_retroactive_foreshadowing(betrayal_id, self._blackboard)

    def generate_instance(self, difficulty: int, history: list[str]) -> dict[str, Any]:
        return self.instances.generate_instance(difficulty, history)

    def enter_instance(self, instance: dict[str, Any]) -> None:
        self.instances.enter_instance(instance, self._blackboard)

    def settle_instance(self, instance: dict[str, Any], result: str) -> dict[str, Any]:
        return self.instances.settle(instance, result, self._blackboard)

    def migrate_instance_state(self, transition: dict[str, Any]) -> None:
        self.instances.migrate_state(self._blackboard, transition)

    def next_instance_difficulty(self) -> int:
        return self.instances.next_difficulty(self._blackboard)

    def is_in_hub(self, character_id: str) -> bool:
        return self.instances.is_in_hub(character_id)

    def current_instance(self) -> dict[str, Any] | None:
        return self.instances.current_instance(self._blackboard)

    def is_instance_complete(self) -> bool:
        instance = self.current_instance()
        return self.instances.is_instance_complete(instance or {}, self._blackboard)

    def get_goal_phase_factor(self, phase: str) -> float:
        return self.phases.get_goal_phase_factor(phase)

    def get_pending_foreshadowing(self) -> list[dict[str, Any]]:
        return self.foreshadowing.get_pending()

    def get_overdue_foreshadowing(self) -> list[dict[str, Any]]:
        chapter = int(self._blackboard.get("current_chapter", 1) or 1)
        return self.foreshadowing.get_overdue(chapter)

    def plant_foreshadowing(self, entry: dict[str, Any]) -> str:
        return self.foreshadowing.plant(entry)

    def mark_reaped(self, foreshadowing_id: str, chapter: int) -> None:
        self.foreshadowing.mark_reaped(foreshadowing_id, chapter)

    def force_convergence(self, character_ids: list[str], chapter: int) -> None:
        self._blackboard.set("flags.forced_convergence", True)
        self._blackboard.set("convergence_chapter", chapter)
        self._blackboard.set("convergence_characters", character_ids)

    def check_convergence(self) -> bool:
        return self.convergence.check()
