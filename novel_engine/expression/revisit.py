"""判断场景是否是同一地点在本章的再次进入。"""

from __future__ import annotations

from novel_engine.core.blackboard import Blackboard
from novel_engine.core.models import Scene


def is_revisit(blackboard: Blackboard, scene: Scene) -> bool:
    history = blackboard.get("scene_history", []) or []
    return any(
        isinstance(item, dict)
        and item.get("location") == scene.location
        and str(item.get("scene_id") or "") != scene.scene_id
        for item in history
    )
