"""作者意图：主题、价值对立、母题复现与意象系统。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.config.schemas import AuthorialIntentConfig
from novel_engine.core.blackboard import Blackboard


class AuthorialIntentSystem:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard) -> None:
        self._intent = bundle.narrative.authorial_intent or AuthorialIntentConfig()
        self._blackboard = blackboard
        self._history: dict[str, list[int]] = {motif.id: [] for motif in self._intent.motifs}

    def get_intent(self) -> dict[str, Any]:
        return self._intent.model_dump()

    def get_motif_urgency(self, motif_id: str, chapter: int) -> float:
        motif = next((item for item in self._intent.motifs if item.id == motif_id), None)
        if motif is None:
            return 0.0
        history = self._history.get(motif_id, [])
        last = history[-1] if history else 0
        gap = chapter - last
        if gap <= motif.recurrence_interval:
            return 0.0
        return 1.0 + (gap - motif.recurrence_interval) / motif.recurrence_interval * 0.5

    def get_action_urgency(self, action_id: str, tags: list[str], chapter: int) -> float:
        urgency = 0.0
        for motif in self._intent.motifs:
            if action_id in motif.action_ids or any(tag in motif.tags for tag in tags):
                urgency = max(urgency, self.get_motif_urgency(motif.id, chapter))
        return urgency

    def record_action(self, action_id: str, tags: list[str], chapter: int) -> list[str]:
        recorded: list[str] = []
        for motif in self._intent.motifs:
            if action_id in motif.action_ids or any(tag in motif.tags for tag in tags):
                self._history.setdefault(motif.id, []).append(chapter)
                recorded.append(motif.id)
        if recorded:
            self._blackboard.set("motif_history", self._history)
        return recorded

    def record_motif(self, motif_id: str, chapter: int) -> None:
        self._history.setdefault(motif_id, []).append(chapter)
        self._blackboard.set("motif_history", self._history)

    def value_opposition(self) -> list[dict[str, str]]:
        return [item.model_dump() for item in self._intent.value_opposition]
