"""承诺账本：登记主角定下的目标，场景结束时回收并写入结果。"""

from __future__ import annotations

from typing import Any

from novel_engine.core.blackboard import Blackboard
from novel_engine.core.models import Scene

OPEN = "open"
RESOLVED = "resolved"


def register(board: Blackboard, scene: Scene) -> dict[str, Any] | None:
    """把一场有局势的场景登记为承诺，平静场景与已登记的场跳过。"""
    situation = scene.situation or {}
    if str(situation.get("kind", "")) in {"", "calm"}:
        return None
    commitments = list(board.get("commitments", []) or [])
    if any(item.get("scene_id") == scene.scene_id for item in commitments):
        return None
    entry = {
        "id": f"cm_{scene.chapter}_{len(commitments) + 1}",
        "chapter": scene.chapter,
        "scene_id": scene.scene_id,
        "goal": scene.goal,
        "actor": str(situation.get("actor", "")),
        "actor_name": str(situation.get("actor_name", "")),
        "location": str(situation.get("location", "")),
        "created_tick": int(board.sim_tick()),
        "status": OPEN,
        "outcome": "",
        "resolved_tick": 0,
    }
    commitments.append(entry)
    board.set("commitments", commitments[-60:])
    return entry


def resolve(board: Blackboard, scene: Scene, outcome: str) -> dict[str, Any] | None:
    """把场景对应的承诺标记为已回收。"""
    commitments = list(board.get("commitments", []) or [])
    for entry in reversed(commitments):
        if entry.get("scene_id") != scene.scene_id or entry.get("status") != OPEN:
            continue
        entry["status"] = RESOLVED
        entry["outcome"] = outcome
        entry["resolved_tick"] = int(board.sim_tick())
        board.set("commitments", commitments)
        return entry
    return None


def pending(board: Blackboard, chapter: int = 0) -> list[dict[str, Any]]:
    """列出尚未回收的承诺。"""
    commitments = board.get("commitments", []) or []
    return [
        item
        for item in commitments
        if item.get("status") == OPEN and (not chapter or int(item.get("chapter", 0) or 0) == chapter)
    ]
