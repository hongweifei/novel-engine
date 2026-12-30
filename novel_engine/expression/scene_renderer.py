"""场景渲染：在模板与大模型之间选择，并校验大模型输出。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.models import ActionResult, Goal, Scene
from novel_engine.core.text import repetition_ratio
from novel_engine.expression.consistency import ConsistencyChecker
from novel_engine.expression.llm_renderer import LLMRenderer, SceneRenderContext
from novel_engine.expression.revisit import is_revisit
from novel_engine.tuning.schemas import TuningConfig
from novel_engine.world.map import location_type as resolve_location_type

RenderSource = Literal["template", "llm"]

_PROP_LIMIT = 4

_GENERIC_BEATS = frozenset(
    {
        "停顿了一下",
        "停顿",
        "没有抬头",
        "没有回答",
        "没有解释",
        "沉默",
        "沉默了一会儿",
        "开口",
        "低声说",
        "叹气",
        "笑了一下",
        "摆摆手",
        "抿嘴",
    }
)


@dataclass
class SceneRenderResult:
    text: str
    source: RenderSource = "template"
    error: str | None = None
    warnings: list[str] = field(default_factory=list)
    repairs: list[str] = field(default_factory=list)


class SceneRenderer:
    def __init__(
        self,
        bundle: ConfigBundle,
        blackboard: Blackboard,
        consistency: ConsistencyChecker,
        llm: LLMRenderer | None,
        tuning: TuningConfig | None = None,
        props: Any = None,
        clock: Any = None,
        constraints: Any = None,
    ) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._consistency = consistency
        self._llm = llm
        self._tuning = tuning or TuningConfig()
        self._props = props
        self._clock = clock
        self._constraints = constraints

    @property
    def has_llm(self) -> bool:
        return self._llm is not None

    def render(
        self,
        scene: Scene,
        actions: list[ActionResult],
        paragraphs: list[str],
        style_name: str,
        constraints: list[Goal] | None = None,
        force: bool = False,
        recent_phrases: list[str] | None = None,
        frame: str = "",
        close: list[str] | None = None,
        diagnosis: list[dict] | None = None,
        reader_notes: list[str] | None = None,
        brief: Any = None,
    ) -> SceneRenderResult:
        close = close or []
        template_text = "\n\n".join(item for item in [frame, *paragraphs, *close] if item)
        if self._llm is None:
            return SceneRenderResult(template_text)
        context = self._context(
            scene, actions, paragraphs, style_name, recent_phrases, frame, close, reader_notes, brief
        )
        polish = self._tuning.llm.mode == "polish"
        result = self._llm.render(context, force=force, polish=polish, diagnosis=diagnosis)
        attempts = 0
        while result.error and attempts < self._tuning.llm.error_retry:
            result = self._llm.render(context, force=force, retry=True, polish=polish, diagnosis=diagnosis)
            attempts += 1
        if (
            self._tuning.llm.retry
            and result.text
            and repetition_ratio(result.text) > self._tuning.llm.retry_threshold
        ):
            result = self._llm.render(
                context,
                force=force,
                retry=True,
                polish=polish,
                diagnosis=diagnosis,
            )
        if result.error or not result.text:
            return SceneRenderResult(template_text, "template", result.error or "模型返回空内容")
        if repetition_ratio(result.text) > self._tuning.llm.fallback_threshold:
            return SceneRenderResult(template_text, "template", "改写重复度过高")
        validation = self._consistency.validate_scene(result.text, scene, actions, constraints)
        if validation.errors:
            return SceneRenderResult(template_text, "template", ";".join(validation.errors))
        text = validation.text
        repairs: list[str] = []
        if self._constraints is not None:
            text, repairs = self._constraints.repair(text, scene, actions)
        warnings: list[str] = []
        if self._clock is not None:
            scene_time = self._clock.now()
            warnings.extend(f"time:{item.token}" for item in self._clock.validate(text, scene_time))
        if self._props is not None:
            warnings.extend(item.message for item in self._props.check(text, scene, scene.protagonist))
        return SceneRenderResult(text, "llm", warnings=warnings, repairs=repairs)

    def compare(
        self,
        scene: Scene,
        actions: list[ActionResult],
        paragraphs: list[str],
        style_name: str,
        constraints: list[Goal] | None = None,
        recent_phrases: list[str] | None = None,
        frame: str = "",
        close: list[str] | None = None,
        brief: Any = None,
    ) -> dict[str, str]:
        close = close or []
        comparison = {"template": "\n\n".join(item for item in [frame, *paragraphs, *close] if item)}
        result = self.render(
            scene,
            actions,
            paragraphs,
            style_name,
            constraints,
            force=True,
            recent_phrases=recent_phrases,
            frame=frame,
            close=close,
            brief=brief,
        )
        if result.source == "llm":
            comparison["llm"] = result.text
        elif result.error:
            comparison["llm_error"] = result.error
        return comparison

    def _context(
        self,
        scene: Scene,
        actions: list[ActionResult],
        paragraphs: list[str],
        style_name: str,
        recent_phrases: list[str] | None,
        frame: str,
        close: list[str],
        reader_notes: list[str] | None = None,
        brief: Any = None,
    ) -> SceneRenderContext:
        character = self._bundle.character(scene.protagonist)
        current = self._blackboard.current(scene.protagonist)
        forbidden = self._forbidden_locations(scene)
        recent = [
            item
            for item in recent_phrases or []
            if not any(location in item for location in forbidden)
        ]
        return SceneRenderContext(
            scene=scene,
            actions=actions,
            paragraphs=paragraphs,
            style=self._bundle.style(style_name),
            protagonist=character.name,
            facts={
                "items": [str(item) for item in current.get("items", []) or []],
                "status_effects": [str(item) for item in current.get("status_effects", []) or []],
            },
            location_props=self._location_props(scene),
            forbidden_locations=forbidden,
            forbidden_props=self._forbidden_props(scene, forbidden, recent),
            participant_voices=self._participant_voices(scene),
            revisit=is_revisit(self._blackboard, scene),
            evidence_budget=self._bundle.narrative.scene_settings.clues_per_scene,
            reader_notes=list(reader_notes or []),
            draft="\n\n".join(item for item in [frame, *paragraphs, *close] if item),
            recent_phrases=recent,
            frame=frame,
            close=list(close),
        )

    def _participant_voices(self, scene: Scene) -> list[str]:
        result: list[str] = []
        for name in scene.participants:
            character = next(
                (item for item in self._bundle.characters.values() if item.name == name),
                None,
            )
            if character is None:
                continue
            profile = self._voice_profile(character)
            if profile:
                result.append(f"{name}：{profile}")
        return result

    @staticmethod
    def _voice_profile(character: Any) -> str:
        fingerprint = character.language_fingerprint or {}
        parts: list[str] = []
        rhythm = fingerprint.get("dialogue_rhythm") or {}
        if rhythm:
            pace = {"slow": "语速慢", "medium": "语速中等", "fast": "语速快"}.get(
                str(rhythm.get("pace", "")), ""
            )
            length = {"short": "句子短", "medium": "句子长短不一", "long": "句子长"}.get(
                str(rhythm.get("turn_length", "")), ""
            )
            interrupt = float(rhythm.get("interrupt_tendency", 0) or 0)
            habit = (
                "常打断别人"
                if interrupt >= 0.35
                else ("很少打断别人" if interrupt <= 0.15 else "偶尔打断别人")
            )
            parts.append("、".join(item for item in (pace, length, habit) if item))
        preference = fingerprint.get("sentence_preference") or {}
        favorite = "、".join(str(item) for item in preference.get("favorite_patterns") or [])
        avoid = "、".join(str(item) for item in preference.get("avoid_patterns") or [])
        if favorite:
            parts.append(f"用{favorite}的句式")
        if avoid:
            parts.append(f"不用{avoid}")
        phrases = "、".join(str(item) for item in fingerprint.get("signature_phrases") or [])
        if phrases:
            parts.append(f"口头禅是「{phrases}」")
        manner = str(fingerprint.get("manner") or "")
        if manner:
            parts.append(manner)
        if not parts:
            voice = character.voice
            speech = "、".join(item for item in voice.speech if item not in _GENERIC_BEATS)
            verbs = "、".join(item for item in voice.verbs if item not in _GENERIC_BEATS)
            descriptors = "、".join(item for item in voice.descriptors if item not in _GENERIC_BEATS)
            described = [
                item
                for item in (
                    speech and f"说话{speech}",
                    verbs and f"动作{verbs}",
                    descriptors and f"观察{descriptors}",
                )
                if item
            ]
            parts.append("、".join(described) or "按场景自然表达")
        return "，".join(parts)

    def _forbidden_locations(self, scene: Scene) -> list[str]:
        history = self._blackboard.get("scene_history", []) or []
        locations = {
            str(item.get("location", ""))
            for item in history
            if isinstance(item, dict)
            and int(item.get("chapter", 0) or 0) == scene.chapter
            and item.get("location")
        }
        locations.discard(scene.location)
        return sorted(locations)

    def _forbidden_props(
        self,
        scene: Scene,
        forbidden_locations: list[str],
        recent: list[str],
    ) -> list[str]:
        text = " ".join(recent)
        if not text:
            return []
        current_type = resolve_location_type(self._bundle, self._blackboard, scene.location)
        current_props = set(self._bundle.lexicon.get(f"place_props:{current_type}", []) or [])
        props: set[str] = set()
        for location in forbidden_locations:
            location_type = resolve_location_type(self._bundle, self._blackboard, location)
            props.update(self._bundle.lexicon.get(f"place_props:{location_type}", []) or [])
        props -= current_props
        return sorted(prop for prop in props if prop in text)

    def _location_props(self, scene: Scene) -> list[str]:
        location_type = resolve_location_type(self._bundle, self._blackboard, scene.location)
        props = self._bundle.lexicon.get(f"place_props:{location_type}")
        if not props:
            props = self._bundle.lexicon.get("place_props:default")
        ordered = [str(item) for item in props or []]
        if len(ordered) <= _PROP_LIMIT:
            return ordered
        start = sum(ord(char) for char in scene.scene_id) % len(ordered)
        rotated = ordered[start:] + ordered[:start]
        return rotated[:_PROP_LIMIT]


