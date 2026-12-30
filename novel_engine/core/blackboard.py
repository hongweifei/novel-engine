"""黑板：运行时共享状态。按全局、事件、历史、角色槽位组织，支持监听与检查点。"""

from __future__ import annotations

import copy
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

from novel_engine.errors import BlackboardError

Watcher = Callable[[Any], None]


@dataclass
class _Listener:
    priority: int
    order: int
    callback: Watcher
    force: bool = False
    timeouts: int = 0
    disabled: bool = False


class Blackboard:
    def __init__(self, data: dict[str, Any] | None = None) -> None:
        self._data: dict[str, Any] = copy.deepcopy(data) if data else {}
        self._lock = threading.RLock()
        self._watchers: dict[str, list[_Listener]] = {}
        self._global_watchers: list[_Listener] = []
        self._next_order = 0
        self._version = 0
        self._listener_timeout: float | None = None
        self._listener_budget: float | None = None
        self._listener_disable_after = 0
        self._listener_timeouts = 0
        self._listener_forced = 0
        self._listener_skipped = 0
        self._listener_errors = 0

    def set_listener_budget(
        self,
        timeout: float | None = None,
        budget: float | None = None,
        disable_after: int = 0,
    ) -> None:
        """设置单个监听的时间预算、单次写入总预算与连续超时后的停用阈值。"""
        self._listener_timeout = timeout if timeout and timeout > 0 else None
        self._listener_budget = budget if budget and budget > 0 else None
        self._listener_disable_after = max(0, int(disable_after))

    def listener_stats(self) -> dict[str, int]:
        return {
            "timeouts": self._listener_timeouts,
            "forced": self._listener_forced,
            "skipped": self._listener_skipped,
            "errors": self._listener_errors,
        }

    @staticmethod
    def _ordered(watchers: list[_Listener]) -> list[_Listener]:
        return sorted(watchers, key=lambda item: (-item.priority, item.order))

    def _run_one(self, listener: _Listener, value: Any) -> None:
        if self._listener_timeout is not None and listener.force:
            outcome: dict[str, BaseException] = {}

            def run() -> None:
                try:
                    listener.callback(copy.deepcopy(value))
                except BaseException as error:
                    outcome["error"] = error

            thread = threading.Thread(target=run, daemon=True)
            thread.start()
            thread.join(self._listener_timeout)
            if thread.is_alive():
                listener.timeouts += 1
                self._listener_timeouts += 1
                self._listener_forced += 1
                if self._listener_disable_after and listener.timeouts >= self._listener_disable_after:
                    listener.disabled = True
                return
            if "error" in outcome:
                self._listener_errors += 1
            return
        call_started = time.perf_counter()
        try:
            listener.callback(copy.deepcopy(value))
        except Exception:
            self._listener_errors += 1
            return
        elapsed = time.perf_counter() - call_started
        if self._listener_timeout is not None and elapsed > self._listener_timeout:
            listener.timeouts += 1
            self._listener_timeouts += 1
            if self._listener_disable_after and listener.timeouts >= self._listener_disable_after:
                listener.disabled = True

    def _run_all(self, groups: list[tuple[list[_Listener], Any]]) -> None:
        started = time.perf_counter()
        for watchers, value in groups:
            for listener in watchers:
                if listener.disabled:
                    self._listener_skipped += 1
                    continue
                if self._listener_budget is not None and time.perf_counter() - started > self._listener_budget:
                    self._listener_skipped += 1
                    continue
                self._run_one(listener, value)

    def _next_listener(self, callback: Watcher, priority: int, force: bool = False) -> _Listener:
        listener = _Listener(priority, self._next_order, callback, force)
        self._next_order += 1
        return listener

    @property
    def version(self) -> int:
        with self._lock:
            return self._version

    def get(self, path: str = "", default: Any = None) -> Any:
        with self._lock:
            if not path:
                return copy.deepcopy(self._data)
            current: Any = self._data
            for part in path.split("."):
                if isinstance(current, dict) and part in current:
                    current = current[part]
                else:
                    return default
            if isinstance(current, dict):
                return dict(current)
            if isinstance(current, list):
                return list(current)
            return current

    def set(self, path: str, value: Any) -> None:
        if not path:
            raise BlackboardError("黑板路径不能为空")
        with self._lock:
            parts = path.split(".")
            current: dict[str, Any] = self._data
            for part in parts[:-1]:
                child = current.get(part)
                if not isinstance(child, dict):
                    child = {}
                    current[part] = child
                current = child
            current[parts[-1]] = value
            self._version += 1
            groups = [
                (self._ordered(self._watchers.get(path, [])), value),
                (self._ordered(self._global_watchers), value),
            ]
        self._run_all(groups)

    def update(self, path: str, values: dict[str, Any]) -> None:
        for key, value in values.items():
            self.set(f"{path}.{key}" if path else key, value)

    def delete(self, path: str) -> None:
        with self._lock:
            parts = path.split(".")
            current: Any = self._data
            for part in parts[:-1]:
                if not isinstance(current, dict) or part not in current:
                    return
                current = current[part]
            if isinstance(current, dict):
                current.pop(parts[-1], None)
                self._version += 1

    def watch(
        self,
        path: str,
        callback: Watcher,
        priority: int = 0,
        force: bool = False,
    ) -> Callable[[], None]:
        with self._lock:
            self._watchers.setdefault(path, []).append(self._next_listener(callback, priority, force))
        return lambda: self.unwatch(path, callback)

    def watch_all(
        self,
        callback: Watcher,
        priority: int = 0,
        force: bool = False,
    ) -> Callable[[], None]:
        with self._lock:
            self._global_watchers.append(self._next_listener(callback, priority, force))
        return lambda: self.unwatch_all(callback)

    def unwatch(self, path: str, callback: Watcher) -> None:
        with self._lock:
            watchers = self._watchers.get(path, [])
            self._watchers[path] = [item for item in watchers if item.callback is not callback]

    def unwatch_all(self, callback: Watcher) -> None:
        with self._lock:
            self._global_watchers = [item for item in self._global_watchers if item.callback is not callback]

    def listener_count(self, path: str | None = None) -> int:
        with self._lock:
            if path is not None:
                return len(self._watchers.get(path, []))
            return sum(len(items) for items in self._watchers.values()) + len(self._global_watchers)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self._data)

    def replace(self, data: dict[str, Any]) -> None:
        with self._lock:
            self._data = copy.deepcopy(data)
            self._version += 1
            groups = [
                (self._ordered(watchers), copy.deepcopy(self.get(path))) for path, watchers in self._watchers.items()
            ]
            groups.append((self._ordered(self._global_watchers), copy.deepcopy(self._data)))
        self._run_all(groups)

    def keys(self) -> Iterator[str]:
        with self._lock:
            return iter(list(self._data.keys()))

    def character(self, character_id: str) -> dict[str, Any]:
        value = self.get(f"characters.{character_id}")
        if not isinstance(value, dict):
            raise BlackboardError(f"角色不存在：{character_id}")
        return value

    def character_ids(self) -> list[str]:
        characters = self.get("characters", {})
        return list(characters.keys()) if isinstance(characters, dict) else []

    def current(self, character_id: str) -> dict[str, Any]:
        value = self.get(f"characters.{character_id}.current", {})
        return value if isinstance(value, dict) else {}

    def persistent(self, character_id: str) -> dict[str, Any]:
        value = self.get(f"characters.{character_id}.persistent", {})
        return value if isinstance(value, dict) else {}

    def known(self, character_id: str) -> dict[str, Any]:
        value = self.get(f"characters.{character_id}.known", {})
        return value if isinstance(value, dict) else {}

    def goals(self, character_id: str) -> dict[str, Any]:
        value = self.get(f"characters.{character_id}.goals", {})
        return value if isinstance(value, dict) else {}

    def needs(self, character_id: str) -> dict[str, Any]:
        value = self.get(f"characters.{character_id}.needs", {})
        return value if isinstance(value, dict) else {}

    def scene(self) -> dict[str, Any]:
        value = self.get("scene", {})
        return value if isinstance(value, dict) else {}

    def flag(self, name: str, default: Any = False) -> Any:
        return self.get(f"flags.{name}", default)

    def set_flag(self, name: str, value: Any = True) -> None:
        self.set(f"flags.{name}", value)

    def name(self, character_id: str, default: str = "") -> str:
        return str(self.get(f"characters.{character_id}.name", default or character_id))

    def location(self, character_id: str) -> str:
        return str(self.current(character_id).get("location", ""))

    def items(self, character_id: str) -> list[str]:
        return [str(item) for item in self.current(character_id).get("items", []) or []]

    def is_dead(self, character_id: str) -> bool:
        return bool(self.current(character_id).get("dead", False))

    def sim_tick(self) -> float:
        return float(self.get("sim_tick", 0.0) or 0.0)

    def current_chapter(self) -> int:
        return int(self.get("current_chapter", 0) or 0)

    def apply_state_transition(
        self,
        character_id: str,
        clear: list[str] | None = None,
        keep: list[str] | None = None,
        migrate: list[str] | None = None,
    ) -> None:
        """实例切换时按动作配置的槽位规则迁移角色状态。"""
        current = self.current(character_id)
        persistent = self.persistent(character_id)
        keep_set = {path.split(".", 1)[-1] for path in keep or []}
        for path in clear or []:
            key = path.split(".", 1)[-1]
            if key in keep_set:
                continue
            if path.startswith("current."):
                current.pop(path.split(".", 1)[1], None)
        for path in migrate or []:
            key = path.split(".", 1)[-1]
            if key in keep_set:
                continue
            if key in current:
                persistent[key] = current.pop(key)
        self.set(f"characters.{character_id}.current", current)
        self.set(f"characters.{character_id}.persistent", persistent)

    def checkpoint(self) -> dict[str, Any]:
        return self.snapshot()

    def restore_checkpoint(self, data: dict[str, Any]) -> None:
        self.replace(data)
