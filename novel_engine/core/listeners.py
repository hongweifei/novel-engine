"""监听作用域：集中保存注销句柄，系统销毁时一次注销。"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

Handle = Callable[[], None]


class ListenerScope:
    def __init__(self) -> None:
        self._handles: list[Handle] = []

    def watch(
        self,
        blackboard: Any,
        path: str,
        callback: Callable[[Any], None],
        priority: int = 0,
        force: bool = False,
    ) -> Callable[[Any], None]:
        self._handles.append(blackboard.watch(path, callback, priority, force))
        return callback

    def watch_all(
        self,
        blackboard: Any,
        callback: Callable[[Any], None],
        priority: int = 0,
        force: bool = False,
    ) -> Callable[[Any], None]:
        self._handles.append(blackboard.watch_all(callback, priority, force))
        return callback

    def close(self) -> None:
        while self._handles:
            self._handles.pop()()
