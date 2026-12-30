"""条件表达式。支持结构化 path/op/value、all/any/not 与保留字前缀。"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from novel_engine.core.blackboard import Blackboard
from novel_engine.errors import ConditionError

_SIMPLE = re.compile(r"^\s*(.+?)\s+(==|!=|>=|<=|>|<|contains|not_contains|exists|not_exists)\s*(.*?)\s*$")


@dataclass
class ConditionContext:
    blackboard: Blackboard
    character_id: str = ""
    scene: dict[str, Any] = field(default_factory=dict)
    power_system: Any = None
    narrative: Any = None
    goals: Any = None
    needs: Any = None
    memory: Any = None
    action: Any = None


def evaluate(condition: Any, context: ConditionContext) -> bool:
    if condition is None:
        return True
    if isinstance(condition, bool):
        return condition
    if isinstance(condition, str):
        return _evaluate_string(condition, context)
    if not isinstance(condition, dict):
        raise ConditionError(f"条件格式非法：{condition!r}")
    if "all" in condition:
        return all(evaluate(item, context) for item in condition.get("all", []))
    if "any" in condition:
        return any(evaluate(item, context) for item in condition.get("any", []))
    if "not" in condition:
        return not evaluate(condition["not"], context)
    if "condition" in condition and "path" not in condition:
        return evaluate(condition["condition"], context)
    path = condition.get("path")
    if not path:
        raise ConditionError("条件缺少 path")
    op = condition.get("op", "==")
    expected = condition.get("value")
    actual = resolve_path(str(path), context)
    return _compare(actual, op, expected)


def resolve_path(path: str, context: ConditionContext) -> Any:
    path = path.replace("{char_id}", context.character_id).replace("{id}", context.character_id)
    count = False
    if path.endswith(" count"):
        count = True
        path = path[: -len(" count")]

    if path == "power_level":
        value = context.power_system.get_power_level(context.character_id) if context.power_system else 0
    elif path.startswith("goal."):
        parts = path.split(".")
        goal_id = parts[1] if len(parts) > 1 else ""
        field_name = parts[2] if len(parts) > 2 else "state"
        value = context.goals.get_field(goal_id, field_name) if context.goals else None
    elif path.startswith("need."):
        parts = path.split(".")
        need_id = parts[1] if len(parts) > 1 else ""
        field_name = parts[2] if len(parts) > 2 else "value"
        value = context.needs.get_field(need_id, field_name) if context.needs else None
    elif path.startswith("memory."):
        parts = path.split(".")
        memory_id = parts[1] if len(parts) > 1 else ""
        field_name = parts[2] if len(parts) > 2 else "triggered"
        value = context.memory.get_field(memory_id, field_name) if context.memory else None
    elif path.startswith("arc.current."):
        field_name = path[len("arc.current.") :]
        value = context.narrative.get_arc_field(field_name) if context.narrative else None
    elif path.startswith("action."):
        value = _resolve_action(path[len("action.") :], context.action)
    elif path.startswith("scene."):
        value = _get_nested(context.scene, path[len("scene.") :])
    else:
        value = context.blackboard.get(path)

    if count:
        try:
            return len(value or [])
        except TypeError:
            return 0
    return value


def _evaluate_string(expression: str, context: ConditionContext) -> bool:
    lowered = expression.strip()
    if lowered in {"true", "True"}:
        return True
    if lowered in {"false", "False"}:
        return False
    parts = re.split(r"\s+(and|or)\s+", lowered)
    if len(parts) > 1:
        result = _eval_simple(parts[0], context)
        index = 1
        while index < len(parts):
            operator = parts[index]
            right = _eval_simple(parts[index + 1], context)
            result = (result and right) if operator == "and" else (result or right)
            index += 2
        return result
    return _eval_simple(lowered, context)


def _eval_simple(expression: str, context: ConditionContext) -> bool:
    match = _SIMPLE.match(expression)
    if not match:
        raise ConditionError(f"条件表达式解析失败：{expression}")
    path, op, raw_value = match.groups()
    actual = resolve_path(path, context)
    expected = _parse_value(raw_value)
    return _compare(actual, op, expected)


def _parse_value(raw: str) -> Any:
    raw = raw.strip()
    if not raw:
        return None
    if raw in {"true", "True"}:
        return True
    if raw in {"false", "False"}:
        return False
    if raw in {"null", "None"}:
        return None
    if (raw.startswith('"') and raw.endswith('"')) or (raw.startswith("'") and raw.endswith("'")):
        return raw[1:-1]
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return raw


def _compare(actual: Any, op: str, expected: Any) -> bool:
    if op == "==":
        return actual == expected
    if op == "!=":
        return actual != expected
    if op == ">":
        return _comparable(actual, expected) and actual > expected
    if op == "<":
        return _comparable(actual, expected) and actual < expected
    if op == ">=":
        return _comparable(actual, expected) and actual >= expected
    if op == "<=":
        return _comparable(actual, expected) and actual <= expected
    if op == "contains":
        return expected in actual if actual is not None else False
    if op == "not_contains":
        return expected not in actual if actual is not None else True
    if op == "exists":
        return actual is not None
    if op == "not_exists":
        return actual is None
    raise ConditionError(f"未知条件运算符：{op}")


def _comparable(left: Any, right: Any) -> bool:
    if left is None or right is None:
        return False
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return True
    return isinstance(left, str) and isinstance(right, str)


def _get_nested(data: dict[str, Any], path: str) -> Any:
    current: Any = data
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


def _resolve_action(path: str, action: Any) -> Any:
    if action is None:
        return None
    if path == "action_id":
        return getattr(action, "action_id", None)
    if path == "category":
        return getattr(action, "category", None)
    if path == "character_id":
        return getattr(action, "character_id", None)
    if path.startswith("params."):
        return (getattr(action, "params", {}) or {}).get(path[len("params.") :])
    if path.startswith("metadata."):
        return (getattr(action, "metadata", {}) or {}).get(path[len("metadata.") :])
    return None
