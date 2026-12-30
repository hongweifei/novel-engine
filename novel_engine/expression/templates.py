"""模板注册表、变量解析与渲染。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.config.schemas import TemplateEntry, TemplateVariable
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.conditions import ConditionContext, evaluate
from novel_engine.core.models import ActionResult
from novel_engine.core.rng import Rng
from novel_engine.errors import TemplateError
from novel_engine.expression.lexicon import LexiconRegistry
from novel_engine.tuning.novelty import NoveltyScorer
from novel_engine.tuning.schemas import TuningConfig

_PLACEHOLDER = re.compile(r"\{([^{}]+)\}")


@dataclass
class TemplateContext:
    action: ActionResult
    blackboard: Blackboard
    character_id: str
    time_period: str = ""
    location_type: str = ""
    scene: dict[str, Any] = field(default_factory=dict)
    condition_context: ConditionContext | None = None


class TemplateRegistry:
    def __init__(
        self,
        bundle: ConfigBundle,
        lexicon: LexiconRegistry,
        rng: Rng | None = None,
        tuning: TuningConfig | None = None,
    ) -> None:
        self._bundle = bundle
        self._lexicon = lexicon
        self._rng = rng or Rng()
        self._tuning = tuning or TuningConfig()
        self._novelty = NoveltyScorer(self._tuning.novelty)
        self._last_used: dict[str, int] = {}
        self._recent: list[str] = []
        self._recent_window = self._tuning.novelty.window
        self._variant_usage: dict[str, int] = {}
        self._turn = 0

    def next_turn(self) -> None:
        self._turn += 1

    def set_recent_window(self, window: int) -> None:
        self._recent_window = max(0, int(window))
        self._novelty.set_window(self._recent_window)

    def select(self, pool: str, tags: list[str] | None = None, context: TemplateContext | None = None) -> TemplateEntry:
        candidates = self._bundle.template_pool(pool)
        if not candidates:
            raise TemplateError(f"模板池不存在：{pool}")
        novelty = self._tuning.novelty
        eligible: list[TemplateEntry] = []
        for entry in candidates:
            if (
                context
                and entry.conditions
                and not all(
                    evaluate(item, context.condition_context) for item in entry.conditions if context.condition_context
                )
            ):
                continue
            cooldown = entry.cooldown_turns
            last = self._last_used.get(entry.template_id, -999)
            if cooldown and self._turn - last < cooldown:
                continue
            if novelty.hard_window and self._novelty.is_recent(entry.template_id):
                continue
            eligible.append(entry)
        if not eligible:
            eligible = candidates
        weighted: list[tuple[TemplateEntry, float]] = []
        for entry in eligible:
            weight = entry.weight
            if tags and set(entry.tags) & set(tags):
                weight *= novelty.tag_boost
            weight *= (1.0 - novelty.penalty) + novelty.penalty * self._novelty.score(entry.template)
            weighted.append((entry, weight))
        chosen = self._rng.weighted_choice((item[0], item[1]) for item in weighted)
        self._last_used[chosen.template_id] = self._turn
        self._recent.append(chosen.template_id)
        if len(self._recent) > 64:
            self._recent = self._recent[-64:]
        return chosen

    def render(self, entry: TemplateEntry, context: TemplateContext) -> str:
        texts = [entry.template, *entry.variants]
        index = self._variant_usage.get(entry.template_id, 0)
        self._variant_usage[entry.template_id] = index + 1
        template = texts[index % len(texts)]
        values: dict[str, str] = {}
        for name, variable in entry.variables.items():
            value = self._resolve_variable(variable, context)
            if value is None or value == "":
                if variable.required:
                    raise TemplateError(f"模板 {entry.template_id} 的必填变量为空：{name}")
                value = variable.fallback or ""
            values[name] = str(value)

        def replace(match: re.Match[str]) -> str:
            key = match.group(1)
            if key not in values:
                raise TemplateError(f"模板 {entry.template_id} 缺少变量：{key}")
            return values[key]

        text = _PLACEHOLDER.sub(replace, template)
        if _PLACEHOLDER.search(text):
            raise TemplateError(f"模板 {entry.template_id} 仍包含未解析占位符")
        self._novelty.observe(text, entry.template_id)
        return text

    def _resolve_variable(self, variable: TemplateVariable, context: TemplateContext) -> Any:
        for source in str(variable.source).split("|"):
            source = source.strip()
            value = self._resolve_source(source, context)
            if value not in (None, ""):
                return value
        return None

    def _resolve_source(self, source: str, context: TemplateContext) -> Any:
        if source.startswith("literal:"):
            raw = source[len("literal:") :].strip()
            if (raw.startswith("'") and raw.endswith("'")) or (raw.startswith('"') and raw.endswith('"')):
                return raw[1:-1]
            return raw
        if source.startswith("lexicon:"):
            key = source[len("lexicon:") :].strip()
            return self._lexicon.get(key)
        if source.startswith("lexicon_by_type:"):
            name = source[len("lexicon_by_type:") :].strip()
            return self._lexicon.by_type(name, context.location_type)
        if source == "context.time_period":
            return context.time_period
        if source == "context.location_type":
            return context.location_type
        if source.startswith("voice."):
            field = source[len("voice.") :]
            voice = self._bundle.character(context.character_id).voice
            values = getattr(voice, field, [])
            return self._rng.choice(values) if values else None
        if source.startswith("target_voice."):
            field = source[len("target_voice.") :]
            target_id = getattr(context.action, "target_id", None)
            if target_id and target_id in self._bundle.characters:
                values = getattr(self._bundle.character(target_id).voice, field, [])
                return self._rng.choice(values) if values else None
            return None
        if source.startswith("action.params."):
            key = source[len("action.params.") :]
            return context.action.params.get(key)
        if source.startswith("blackboard.current_character."):
            key = source[len("blackboard.current_character.") :]
            return context.blackboard.get(f"characters.{context.character_id}.{key}")
        if source.startswith("blackboard."):
            return context.blackboard.get(source[len("blackboard.") :])
        return None
