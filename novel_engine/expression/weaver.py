"""编织器：只调整句间连接，不修改句子内容。"""

from __future__ import annotations

from novel_engine.config.schemas import StyleProfile
from novel_engine.core.action_categories import is_movement, is_physical, is_social
from novel_engine.core.models import ActionResult
from novel_engine.core.rng import Rng
from novel_engine.tuning.schemas import TuningConfig

_DEFAULT_CONNECTORS = {
    "CAUSE": ["", "于是", "因而"],
    "CONTRAST": ["", "然而", "但是"],
    "PROGRESS": ["", "紧接着"],
    "REVERSAL": ["", "没想到", "下一秒"],
    "PARALLEL": ["与此同时"],
    "CLIMAX": [""],
}


class Weaver:
    def __init__(self, rng: Rng | None = None, tuning: TuningConfig | None = None) -> None:
        self._rng = rng or Rng()
        self._climax_duration = (tuning or TuningConfig()).weaver.climax_duration
        self._last_connector = ""

    def weave(self, paragraphs: list[str], actions: list[ActionResult], style: StyleProfile) -> list[str]:
        if not paragraphs:
            return paragraphs
        result = [paragraphs[0]]
        for index in range(1, len(paragraphs)):
            relation = self.detect_relation(
                actions[index - 1] if index - 1 < len(actions) else None,
                actions[index] if index < len(actions) else None,
            )
            connector = self._pick_connector(relation, style)
            paragraph = paragraphs[index]
            if connector and not paragraph.startswith(connector):
                paragraph = f"{connector}{paragraph}"
            result.append(paragraph)
        return result

    def detect_relation(self, previous: ActionResult | None, current: ActionResult | None) -> str:
        if previous is None or current is None:
            return "CAUSE"
        if previous.category == current.category:
            return "PROGRESS"
        if is_physical(previous.category) and is_social(current.category):
            return "CONTRAST"
        if is_movement(current.category):
            return "PARALLEL"
        if current.actual_duration >= self._climax_duration:
            return "CLIMAX"
        return "CAUSE"

    def _pick_connector(self, relation: str, style: StyleProfile) -> str:
        connectors = style.weaver.connectors.get(relation) or _DEFAULT_CONNECTORS.get(relation, [""])
        if style.weaver.connector_style == "minimal":
            chosen = connectors[0] if connectors else ""
        elif style.weaver.connector_style == "explicit":
            chosen = connectors[-1] if connectors else ""
        else:
            chosen = self._rng.choice(connectors) if connectors else ""
        if chosen and chosen == self._last_connector:
            alternatives = [item for item in connectors if item and item != chosen]
            chosen = self._rng.choice(alternatives) if alternatives else ""
        if chosen:
            self._last_connector = chosen
        return chosen
