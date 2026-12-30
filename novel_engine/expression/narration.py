"""叙述者可靠性：可靠、偏差与隐瞒。"""

from __future__ import annotations

from novel_engine.config.repository import ConfigBundle
from novel_engine.config.schemas import NarrationConfig
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.models import ActionResult


class Narrator:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard) -> None:
        self._config = bundle.narrative.narration or NarrationConfig()
        self._blackboard = blackboard

    def apply(self, text: str, action: ActionResult) -> str:
        if self._config.reliability == "withholding":
            for phrase in self._config.withhold:
                if phrase and phrase in text:
                    return ""
        if self._config.reliability == "biased":
            biased = self._biased_text(action)
            if biased:
                return biased
        return text

    def _biased_text(self, action: ActionResult) -> str:
        source = self._config.bias_source
        if not source:
            return ""
        memories = self._blackboard.get(f"characters.{action.character_id}.known.memory", []) or []
        for entry in memories:
            if not isinstance(entry, dict) or entry.get("memory_id") != source:
                continue
            if entry.get("triggered_chapter") is None:
                continue
            rendering = self._config.bias_rendering.get(source)
            if rendering:
                return rendering
        return ""
