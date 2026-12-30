"""对话管理器：轮次、潜台词、称呼与停顿。"""

from __future__ import annotations

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.models import ActionResult
from novel_engine.core.rng import Rng
from novel_engine.errors import ConfigError
from novel_engine.expression.lexicon import LexiconRegistry
from novel_engine.tuning.schemas import TuningConfig


class DialogueManager:
    def __init__(
        self,
        bundle: ConfigBundle,
        blackboard: Blackboard,
        lexicon: LexiconRegistry,
        rng: Rng | None = None,
        tuning: TuningConfig | None = None,
    ) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._lexicon = lexicon
        self._rng = rng or Rng()
        self._pause_chance = (tuning or TuningConfig()).dialogue.pause_chance
        self._factor = 1.0

    def set_factor(self, factor: float) -> None:
        self._factor = max(0.0, min(2.0, float(factor)))

    def render(self, action: ActionResult, text: str) -> str:
        if not action.triggers_dialogue_manager:
            return text
        subtext = str(action.params.get("subtext", "") or action.scene.get("subtext", ""))
        parts = [text]
        if subtext:
            parts.append(f"他没有说出口的是：{subtext}")
        if self._rng.chance(self._pause_chance * self._factor):
            try:
                pauses = self._lexicon.get_lexicon("dialogue_beats.pause")
            except ConfigError:
                pauses = []
            if pauses and not any(item in text for item in pauses):
                parts.append(self._rng.choice(pauses))
        return "".join(parts)
