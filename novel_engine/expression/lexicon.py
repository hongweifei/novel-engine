"""词库注册表：自由文件索引、标签筛选与均匀轮换。"""

from __future__ import annotations

import re
from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.errors import ConfigError

_INDEX = re.compile(r"^(?P<key>.+?)(?:@(?P<tag>[^[]+))?(?:\[(?P<index>\d+)\])?$")


class LexiconRegistry:
    def __init__(self, bundle: ConfigBundle) -> None:
        self._bundle = bundle
        self._usage: dict[str, int] = {}

    def get(self, key: str, tags: list[str] | None = None, index: int | None = None) -> str:
        values = self.get_lexicon(key, tags=tags)
        if not values:
            raise ConfigError(f"词库为空：{key}")
        return self.pick(values, key, index)

    def by_type(self, name: str, location_type: str) -> str:
        """按地点类型取词；类型缺失时用 default 池，两者都没有则报错。"""
        for key in (f"{name}.{location_type}", f"{name}.default"):
            if self.has(key):
                return self.get(key)
        raise ConfigError(f"词库既没有地点类型也没有默认池：{name}")

    def has(self, key: str) -> bool:
        try:
            self._resolve(key)
        except ConfigError:
            return False
        return True

    def pick(self, values: list[str], key: str = "", index: int | None = None) -> str:
        if not values:
            raise ConfigError(f"词库为空：{key}")
        if index is not None:
            return values[index % len(values)]
        candidates = [(value, self._usage.get(value, 0)) for value in values]
        minimum = min(count for _, count in candidates)
        pool = [value for value, count in candidates if count == minimum]
        chosen = pool[len(pool) // 2] if len(pool) == 1 else pool[hash(key) % len(pool)]
        self._usage[chosen] = self._usage.get(chosen, 0) + 1
        return chosen


    def get_lexicon(self, key: str, tags: list[str] | None = None) -> list[str]:
        match = _INDEX.match(key)
        if not match:
            raise ConfigError(f"词库索引非法：{key}")
        raw_key = match.group("key")
        tag = match.group("tag") or (tags[0] if tags else None)
        index = int(match.group("index")) if match.group("index") else None
        value = self._resolve(raw_key)
        if isinstance(value, dict):
            value = value.get(tag) if tag else next(iter(value.values()), [])
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, list):
            raise ConfigError(f"词库值必须是列表：{key}")
        words = [str(item) for item in value if isinstance(item, str)]
        if index is not None:
            return [words[index % len(words)]] if words else []
        return words

    def _resolve(self, key: str) -> Any:
        if key in self._bundle.lexicon:
            return self._bundle.lexicon[key]
        if ":" not in key and "." in key:
            file_name, category = key.split(".", 1)
            candidate = f"{file_name}:{category}"
            if candidate in self._bundle.lexicon:
                return self._bundle.lexicon[candidate]
        candidates = [item for item in self._bundle.lexicon if item.endswith(f":{key}")]
        if not candidates:
            raise ConfigError(f"词库不存在：{key}")
        value: Any = self._bundle.lexicon[candidates[0]]
        for part in key.split("."):
            if isinstance(value, dict) and part in value:
                value = value[part]
            else:
                break
        return value

    def usage(self) -> dict[str, int]:
        return dict(self._usage)
