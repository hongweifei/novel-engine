"""状态差异：比较两份黑板快照，按路径合并写入，冲突由调用方按优先级选择。"""

from __future__ import annotations

import copy
from typing import Any

UNCHANGED = object()
DELETED = object()

LIST_KEYS = {
    "world_events": lambda item: item.get("event_id"),
    "relations": lambda item: (item.get("source"), item.get("target")),
    "rumors": lambda item: item.get("rumor_id"),
    "occluders": lambda item: item.get("occluder_id"),
    "npc_dialogues": lambda item: (item.get("speaker"), item.get("listener"), item.get("tick")),
}
KEY_FIELDS = ("event_id", "rumor_id", "memory_id", "subject", "label", "id")


def _list_key(path: str, item: Any) -> Any:
    if not isinstance(item, dict):
        return None
    last = path.rsplit(".", 1)[-1] if path else ""
    if last in LIST_KEYS:
        return LIST_KEYS[last](item)
    for field in KEY_FIELDS:
        if field in item:
            return item[field]
    return None


def diff(base: Any, result: Any) -> Any:
    """返回从 base 到 result 的差异；没有变化时返回 UNCHANGED。"""
    if isinstance(base, dict) and isinstance(result, dict):
        patch: dict[str, Any] = {}
        for key in set(base) | set(result):
            if key not in result:
                patch[key] = DELETED
            elif key not in base:
                patch[key] = copy.deepcopy(result[key])
            else:
                child = diff(base[key], result[key])
                if child is not UNCHANGED:
                    patch[key] = child
        return patch if patch else UNCHANGED
    if base != result:
        return copy.deepcopy(result)
    return UNCHANGED


def _merge_lists(base: list[Any], patch: list[Any], path: str) -> list[Any]:
    sample = next((item for item in patch if isinstance(item, dict)), None)
    if sample is None:
        return copy.deepcopy(patch)
    key = _list_key(path, sample)
    if key is None:
        return copy.deepcopy(patch)
    merged: dict[Any, Any] = {}
    order: list[Any] = []
    for item in [*base, *patch]:
        item_key = _list_key(path, item)
        if item_key is None:
            continue
        if item_key not in merged:
            order.append(item_key)
        merged[item_key] = copy.deepcopy(item)
    return [merged[item_key] for item_key in order]


def apply_diff(base: Any, patch: Any, path: str = "") -> Any:
    """把差异应用到 base，返回新的状态。"""
    if patch is UNCHANGED:
        return copy.deepcopy(base)
    if isinstance(patch, list) and isinstance(base, list):
        return _merge_lists(base, patch, path)
    if not isinstance(patch, dict):
        return copy.deepcopy(patch)
    result = copy.deepcopy(base) if isinstance(base, dict) else {}
    for key, value in patch.items():
        if value is DELETED:
            result.pop(key, None)
        else:
            child_path = f"{path}.{key}" if path else key
            result[key] = apply_diff(result.get(key), value, child_path)
    return result


def merge(base: Any, patches: list[Any]) -> Any:
    """按给定顺序叠加差异，后写入的覆盖先写入的。"""
    result = copy.deepcopy(base)
    for patch in patches:
        result = apply_diff(result, patch)
    return result
