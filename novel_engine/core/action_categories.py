"""动作类别：引擎保留的通用语义。配置可以选择保留类别，也可以自定义显示类别。"""

from __future__ import annotations

MOVEMENT = "movement"
COMBAT = "combat"
CONFRONTATION = "confrontation"
DIALOGUE = "dialogue"
INVESTIGATION = "investigation"
REST = "rest"
ACTION = "action"

HOSTILE = frozenset({COMBAT, CONFRONTATION})
PHYSICAL = frozenset({COMBAT})
SOCIAL = frozenset({DIALOGUE, CONFRONTATION})
VISIBLE = frozenset({COMBAT, CONFRONTATION, INVESTIGATION})
RESERVED = frozenset({MOVEMENT, COMBAT, CONFRONTATION, DIALOGUE, INVESTIGATION, REST, ACTION})


def is_movement(category: str) -> bool:
    return category == MOVEMENT


def is_hostile(category: str) -> bool:
    return category in HOSTILE


def is_physical(category: str) -> bool:
    return category in PHYSICAL


def is_social(category: str) -> bool:
    return category in SOCIAL


def is_visible(category: str) -> bool:
    return category in VISIBLE


def relation_tone(category: str) -> str:
    if category in HOSTILE:
        return "hostile"
    if category == DIALOGUE:
        return "friendly"
    return "neutral"
