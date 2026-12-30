"""多主角视角编排：叙事优先级、切换时机与视角记录。"""

from __future__ import annotations

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard


class PovManager:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._protagonists = [
            character.id
            for character in bundle.characters.values()
            if character.role == "protagonist" or character.pov_weight > 0
        ]
        if bundle.meta.protagonist not in self._protagonists:
            self._protagonists.insert(0, bundle.meta.protagonist)
        modes = bundle.narrative.chapter_modes
        self._mode = modes.mode
        self._min_paragraphs = modes.min_pov_paragraphs
        self._marker = modes.pov_switch_marker

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def marker(self) -> str:
        return self._marker

    @property
    def min_paragraphs(self) -> int:
        return self._min_paragraphs

    def protagonists(self) -> list[str]:
        return list(self._protagonists)

    def is_multi(self) -> bool:
        return len(self._protagonists) > 1 and self._mode != "single"

    def select(self, chapter: int) -> str:
        blocks = self._blackboard.get(f"pov_blocks.{chapter}", {}) or {}
        scored = [
            (
                self.priority(character_id, chapter) / (1.0 + int(blocks.get(character_id, 0) or 0)),
                character_id,
            )
            for character_id in self._protagonists
        ]
        scored.sort(reverse=True)
        return scored[0][1]

    def priority(self, character_id: str, chapter: int) -> float:
        character = self._bundle.character(character_id)
        config = self._bundle.narrative.pov
        base = float((character.persistent or {}).get("narrative_weight", 0.0) or 0.0)
        if base <= 0:
            base = character.pov_weight or (
                config.base_weight if character_id == self._bundle.meta.protagonist else config.side_weight
            )
        phase = str(self._blackboard.get("narrative_phase", "setup") or "setup")
        phase_factor = float(config.phase_factors.get(phase, 1.0))
        hp = float(self._blackboard.get(f"characters.{character_id}.current.hp", 100) or 0)
        status_effects = self._blackboard.get(f"characters.{character_id}.current.status_effects", []) or []
        urgent = (
            2.0
            if hp < config.urgent_threshold or any(status in status_effects for status in config.urgent_statuses)
            else 1.0
        )
        last = int(self._blackboard.get(f"pov_history.{character_id}", 0) or 0)
        span = max(1.0, float(config.freshness_span))
        freshness = 1.0 + min(1.0, max(0, chapter - last) / span)
        return round(base * (0.4 * phase_factor + 0.3 * urgent + 0.3 * freshness), 4)

    def record(self, character_id: str, chapter: int) -> None:
        self._blackboard.set(f"pov_history.{character_id}", chapter)
        blocks = self._blackboard.get(f"pov_blocks.{chapter}", {}) or {}
        blocks[character_id] = int(blocks.get(character_id, 0) or 0) + 1
        self._blackboard.set(f"pov_blocks.{chapter}", blocks)

    def should_switch(self, current: str, candidate: str, chapter: int, paragraph_count: int) -> bool:
        if paragraph_count < self._min_paragraphs:
            return False
        if current == candidate:
            return False
        return self.priority(candidate, chapter) > self.priority(current, chapter) * 1.5
