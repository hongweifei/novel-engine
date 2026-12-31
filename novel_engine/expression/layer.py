"""表达层门面：模板、对话、编织、风格过滤与一致性校验。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.conditions import ConditionContext
from novel_engine.core.models import ActionResult, Goal, Scene
from novel_engine.core.rng import Rng
from novel_engine.errors import ConfigError, ConsistencyError, TemplateError
from novel_engine.expression.consistency import ConsistencyChecker
from novel_engine.expression.dialogue import DialogueManager
from novel_engine.expression.lexicon import LexiconRegistry
from novel_engine.expression.llm_renderer import LLMRenderer
from novel_engine.expression.narration import Narrator
from novel_engine.expression.revisit import is_revisit
from novel_engine.expression.scene_renderer import SceneRenderer, SceneRenderResult
from novel_engine.expression.style import StyleContext, StyleFilter
from novel_engine.expression.templates import TemplateContext, TemplateRegistry
from novel_engine.expression.weaver import Weaver
from novel_engine.tuning.schemas import TuningConfig


class ExpressionLayer:
    def __init__(
        self,
        bundle: ConfigBundle,
        blackboard: Blackboard,
        lexicon: LexiconRegistry,
        goals: Any = None,
        needs: Any = None,
        memory: Any = None,
        power_system: Any = None,
        narrative: Any = None,
        world_map: Any = None,
        world_time: Any = None,
        rng: Rng | None = None,
        llm_renderer: LLMRenderer | None = None,
        tuning: TuningConfig | None = None,
        props: Any = None,
        clock: Any = None,
        constraints: Any = None,
    ) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._lexicon = lexicon
        self._goals = goals
        self._needs = needs
        self._memory = memory
        self._power_system = power_system
        self._narrative = narrative
        self._world_map = world_map
        self._world_time = world_time
        self._rng = rng or Rng()
        self._tuning = tuning or TuningConfig()
        self._templates = TemplateRegistry(bundle, lexicon, self._rng, self._tuning)
        self._dialogue = DialogueManager(bundle, blackboard, lexicon, self._rng, self._tuning)
        self._weaver = Weaver(self._rng, self._tuning)
        self._style = StyleFilter(lexicon, self._rng)
        self._consistency = ConsistencyChecker(bundle, blackboard, self._tuning)
        self._narrator = Narrator(bundle, blackboard)
        self._scene_renderer = SceneRenderer(
            bundle,
            blackboard,
            self._consistency,
            llm_renderer,
            self._tuning,
            props=props,
            clock=clock,
            constraints=constraints,
        )
        self._style_name = next(iter(bundle.styles), "default")
        self._emotion_modifier = 1.0
        self._guidance: dict[str, dict[str, Any]] = {}
        self._recent_details: list[str] = []
        self._recent_transitions: list[str] = []

    def render_interruption(self, character: str, reason: str) -> str:
        """把一次中断写成一句叙述，句式来自全局词库。"""
        pattern = self._lexicon.get("common.interruption")
        return pattern.format(character=self._blackboard.name(character), reason=reason)

    def render_fallback(self, location: str) -> str:
        """整章没有任何块时的兜底句，句式来自全局词库。"""
        protagonist = self._bundle.meta.protagonist
        pattern = self._lexicon.get("common.fallback")
        return pattern.format(character=self._blackboard.name(protagonist), location=location)

    def set_emotion(self, modifier: float) -> None:
        self._emotion_modifier = max(0.5, min(1.4, float(modifier)))

    def set_guidance(self, guidance: list[dict[str, Any]] | None) -> None:
        self._guidance = {str(item.get("type", "")): item for item in guidance or [] if isinstance(item, dict)}
        reduce = self._guidance.get("reduce_repetition", {})
        self._templates.set_recent_window(
            int(reduce.get("recent_window", self._tuning.evaluation.repetition_recent_window) or 24)
        )
        self._style.set_density_factor(
            self._tuning.evaluation.description_boost if "increase_description_density" in self._guidance else 1.0
        )
        self._dialogue.set_factor(0.55 if "slow_down_dialogue" in self._guidance else 1.0)

    def switch_style(self, profile_name: str) -> None:
        self._bundle.style(profile_name)
        self._style_name = profile_name

    @property
    def can_rewrite(self) -> bool:
        return self._scene_renderer.has_llm

    @property
    def reader_notes(self) -> list[str]:
        note = self._guidance.get("reader_note", {})
        text = str(note.get("text", "") or "")
        return [text] if text else []

    def scene_opening(self, location: str) -> str:
        category = self._location_category(location)
        try:
            return self._lexicon.get(f"scene_atmospheres.{category}")
        except ConfigError:
            return ""

    def scene_transition(self, location: str, time_period: str, origin: str = "") -> str:
        templates = self._bundle.narrative.scene_text.transition_templates
        if templates:
            recent = self._recent_transitions[-3:]
            candidates = [item for item in templates if item not in recent] or templates
            template = candidates[_stable_index(f"{origin}{location}{time_period}", len(candidates))]
            self._recent_transitions.append(template)
            return template.format(time=time_period, location=location, **{"from": origin})
        return f"……{time_period}，{location}。"

    def scene_frame(
        self,
        scene: Scene,
        time_period: str,
        revisit: bool | None = None,
        bare: bool = False,
    ) -> str:
        config = self._bundle.narrative.scene_text
        revisited = is_revisit(self._blackboard, scene) if revisit is None else revisit
        if bare:
            templates = config.continuation_frame_templates or config.frame_templates or [config.frame_template]
        else:
            templates = (
                config.revisit_frame_templates if revisited else (config.frame_templates or [config.frame_template])
            )
        templates = templates or [config.frame_template]
        template = templates[_stable_index(scene.scene_id, len(templates))]
        return template.format(
            time=time_period,
            location=scene.location,
            protagonist=self._bundle.character(scene.protagonist).name,
            goal=scene.goal.rstrip("。！？"),
            obstacle=scene.obstacle.rstrip("。！？"),
        )

    def scene_close(self, scene: Scene) -> list[str]:
        result: list[str] = []
        if scene.turn:
            result.append(scene.turn)
        if scene.exit and scene.exit != scene.turn:
            result.append(scene.exit)
        if scene.release:
            pool = self._bundle.narrative.scene_text.release_closes
            if pool:
                result.append(pool[_stable_index(scene.scene_id, len(pool))])
        return result

    def opening_hook(self, chapter: int, goal: str = "", obstacle: str = "") -> str:
        pool = self._bundle.narrative.scene_text.opening_hooks
        if not pool:
            return ""
        if goal:
            grams = {goal[index : index + 2] for index in range(max(0, len(goal) - 1))}
            scored = [
                (len(grams & {item[index : index + 2] for index in range(max(0, len(item) - 1))}), item)
                for item in pool
            ]
            score, best = max(scored, key=lambda item: item[0])
            if score >= 2:
                return best
        return pool[(chapter - 1) % len(pool)]

    def chapter_hook(self, chapter: int) -> str:
        pool = self._bundle.narrative.scene_text.closing_hooks
        return pool[(chapter - 1) % len(pool)] if pool else ""

    def render_scene(
        self,
        scene: Scene,
        actions: list[ActionResult],
        paragraphs: list[str],
        constraints: list[Goal] | None = None,
        recent_phrases: list[str] | None = None,
        frame: str = "",
        close: list[str] | None = None,
        diagnosis: list[dict] | None = None,
        brief: Any = None,
    ) -> SceneRenderResult:
        return self._scene_renderer.render(
            scene,
            actions,
            paragraphs,
            self._style_name,
            constraints,
            recent_phrases=recent_phrases,
            frame=frame,
            close=close,
            diagnosis=diagnosis,
            reader_notes=self.reader_notes,
            brief=brief,
        )

    def compare_scene(
        self,
        scene: Scene,
        actions: list[ActionResult],
        paragraphs: list[str],
        constraints: list[Goal] | None = None,
        recent_phrases: list[str] | None = None,
        frame: str = "",
        close: list[str] | None = None,
        brief: Any = None,
    ) -> dict[str, str]:
        return self._scene_renderer.compare(
            scene,
            actions,
            paragraphs,
            self._style_name,
            constraints,
            recent_phrases=recent_phrases,
            frame=frame,
            close=close,
            brief=brief,
        )

    def weave(self, paragraphs: list[str], actions: list[ActionResult]) -> list[str]:
        return self._weaver.weave(paragraphs, actions, self._bundle.style(self._style_name))

    def _location_category(self, location: str) -> str:
        location_type = self._world_map.get_type(location) if self._world_map else ""
        return self._bundle.world.location_lexicon.get(
            location_type,
            self._bundle.world.default_location_lexicon,
        )

    def render_action(
        self,
        action: ActionResult,
        blackboard: Blackboard | None = None,
        constraints: list[Goal] | None = None,
    ) -> str:
        board = blackboard or self._blackboard
        style = self._bundle.style(self._style_name)
        pool = self._bundle.action(action.action_id).default_template_pool
        if not pool:
            raise TemplateError(f"动作 {action.action_id} 没有模板池")
        condition_context = ConditionContext(
            blackboard=board,
            character_id=action.character_id,
            scene=action.scene,
            power_system=self._power_system,
            narrative=self._narrative,
            goals=self._goals,
            needs=self._needs,
            memory=self._memory,
        )
        location = str(board.get(f"characters.{action.character_id}.current.location", ""))
        location_type = self._world_map.get_type(location) if self._world_map else ""
        time_period = self._world_time.time_period() if self._world_time else ""
        template_context = TemplateContext(
            action=action,
            blackboard=board,
            character_id=action.character_id,
            time_period=time_period,
            location_type=location_type,
            scene=action.scene,
            condition_context=condition_context,
        )
        self._templates.next_turn()
        entry = self._templates.select(pool, action.style_tags, template_context)
        action.metadata["template_id"] = entry.template_id
        text = self._templates.render(entry, template_context)
        text = self._dialogue.render(action, text)
        text = self._style.apply(
            text,
            style,
            StyleContext(
                location=location,
                tension=float(action.scene.get("tension", 0.5) or 0.5),
                emotion_modifier=self._emotion_modifier,
            ),
        )
        text = self._apply_detail(text, style, location_type)
        validation = self._consistency.validate(text, action.character_id, action, constraints)
        if validation.errors:
            raise ConsistencyError(";".join(validation.errors))
        return self._narrator.apply(validation.text, action)

    def _apply_detail(self, text: str, style: Any, location_type: str) -> str:
        chance = style.detail_chance
        if "increase_description_density" in self._guidance:
            chance *= self._tuning.evaluation.description_boost
        if not self._rng.chance(max(0.0, min(1.0, chance))):
            return text
        detail = ""
        for key in (f"details.{location_type}", "details.default"):
            try:
                detail = self._lexicon.get(key)
                break
            except ConfigError:
                continue
        if not detail or detail in text or detail in self._recent_details[-4:]:
            return text
        self._recent_details.append(detail)
        if len(self._recent_details) > 24:
            self._recent_details = self._recent_details[-24:]
        return f"{text}{detail}"


def _stable_index(text: str, length: int) -> int:
    return sum(ord(char) for char in text) % max(1, length)
