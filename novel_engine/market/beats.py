"""节拍记账：压抑与释放的跨章欠账。"""

from __future__ import annotations

from typing import Any

from novel_engine.core.blackboard import Blackboard
from novel_engine.market.recipe import GenreRecipe

HISTORY_KEY = "beats.history"
LAST_RELEASE_KEY = "beats.last_release"


class BeatLedger:
    def __init__(self, blackboard: Blackboard, recipe: GenreRecipe) -> None:
        self._blackboard = blackboard
        self._recipe = recipe

    def should_force_release(self, chapter: int) -> bool:
        last = int(self._blackboard.get(LAST_RELEASE_KEY, -self._recipe.beats.release_every) or 0)
        return chapter - last >= self._recipe.beats.release_every

    def released_in(self, chapter: int) -> bool:
        history = self.history()
        return any(int(item.get("chapter", 0) or 0) == chapter and item.get("release") for item in history)

    def record(self, chapter: int, release: bool) -> None:
        history = self.history()
        history.append({"chapter": chapter, "release": bool(release)})
        self._blackboard.set(HISTORY_KEY, history[-40:])
        if release:
            self._blackboard.set(LAST_RELEASE_KEY, chapter)

    def history(self) -> list[dict[str, Any]]:
        value = self._blackboard.get(HISTORY_KEY, [])
        return list(value) if isinstance(value, list) else []

    def repression(self, chapter: int) -> float:
        history = [item for item in self.history() if int(item.get("chapter", 0) or 0) < chapter]
        recent = history[-3:]
        if not recent:
            return 0.0
        return sum(1 for item in recent if not item.get("release")) / len(recent)
