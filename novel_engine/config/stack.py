"""配置堆叠：按层加载 JSON，并按声明策略合并。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from novel_engine.config.schemas import ConfigStack, MergeStrategy
from novel_engine.errors import ConfigStackError


@dataclass
class MergedConfig:
    stack_id: str
    name: str
    files: dict[str, Any]
    layers: list[str] = field(default_factory=list)
    layer_paths: list[Path] = field(default_factory=list)


class ConfigStackLoader:
    def __init__(self, stack_path: Path) -> None:
        self.stack_path = Path(stack_path)
        if not self.stack_path.exists():
            raise ConfigStackError(f"配置堆叠不存在：{self.stack_path}")

    def load(self) -> MergedConfig:
        try:
            raw = json.loads(self.stack_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ConfigStackError(f"配置堆叠 JSON 解析失败：{self.stack_path}") from exc
        stack = ConfigStack.model_validate(raw.get("config_stack", raw))
        merged: dict[str, Any] = {}
        layers: list[str] = []
        layer_paths: list[Path] = []
        for layer in stack.layers:
            layer_path = Path(layer.path)
            if not layer_path.is_absolute():
                layer_path = (self.stack_path.parent / layer_path).resolve()
            if not layer_path.exists():
                if layer.required:
                    raise ConfigStackError(f"配置层不存在：{layer.name} ({layer_path})")
                continue
            layers.append(layer.name)
            layer_paths.append(layer_path)
            for path, value in _load_layer(layer_path).items():
                if path in merged:
                    merged[path] = merge_value(merged[path], value, stack.merge_strategy)
                else:
                    merged[path] = value
        return MergedConfig(
            stack_id=self.stack_path.stem,
            name=raw.get("name", self.stack_path.stem),
            files=merged,
            layers=layers,
            layer_paths=layer_paths,
        )


def _load_layer(root: Path) -> dict[str, Any]:
    files: dict[str, Any] = {}
    for path in sorted(root.rglob("*.json")):
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        try:
            files[relative] = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ConfigStackError(f"配置 JSON 解析失败：{path}") from exc
    return files


def merge_value(base: Any, override: Any, strategy: MergeStrategy) -> Any:
    if isinstance(base, dict) and isinstance(override, dict):
        if strategy.objects == "override":
            return override
        result = dict(base)
        for key, value in override.items():
            if key in result:
                result[key] = merge_value(result[key], value, strategy)
            else:
                result[key] = value
        return result
    if isinstance(base, list) and isinstance(override, list):
        if strategy.arrays == "append":
            return [*base, *override]
        return override
    return override
