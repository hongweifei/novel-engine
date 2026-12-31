"""节拍记账：章节释放历史，供市场评估读取。"""

from __future__ import annotations

from typing import Any

from novel_engine.core.blackboard import Blackboard

HISTORY_KEY = "beats.history"
LAST_RELEASE_KEY = "beats.last_release"


class BeatLedger:
    def __init__(self, blackboard: Blackboard) -> None:
        self._blackboard = blackboard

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
