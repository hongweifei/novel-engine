"""状态差异：比较两份黑板快照，按路径合并写入，冲突由调用方按优先级选择。"""

from __future__ import annotations

import copy
from typing import Any

UNCHANGED = object()
DELETED = object()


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


def apply_diff(base: Any, patch: Any) -> Any:
    """把差异应用到 base，返回新的状态。"""
    if patch is UNCHANGED:
        return copy.deepcopy(base)
    if not isinstance(patch, dict):
        return copy.deepcopy(patch)
    result = copy.deepcopy(base) if isinstance(base, dict) else {}
    for key, value in patch.items():
        if value is DELETED:
            result.pop(key, None)
        else:
            result[key] = apply_diff(result.get(key), value)
    return result


def merge(base: Any, patches: list[Any]) -> Any:
    """按给定顺序叠加差异，后写入的覆盖先写入的。"""
    result = copy.deepcopy(base)
    for patch in patches:
        result = apply_diff(result, patch)
    return result
