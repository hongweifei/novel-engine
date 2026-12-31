"""运行时场景状态：从黑板与世界层重建动作执行所需的场景快照。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.world.layer import WorldLayer


def build_scene_state(
    bundle: ConfigBundle,
    blackboard: Blackboard,
    world: WorldLayer | None,
    protagonist: str,
) -> dict[str, Any]:
    current = blackboard.current(protagonist)
    location = str(current.get("location", ""))
    present = world.get_present_characters(location) if world else []
    participants = [blackboard.name(character_id) for character_id in present]
    scene = dict(blackboard.scene())
    target = str(scene.get("target", ""))
    scene.update(
        {
            "location": location,
            "location_type": world.map.get_type(location) if world else "",
            "present_count": len(present),
            "participants": participants,
            "character_state": list(current.get("status_effects", []) or []),
            "action_category": str(scene.get("action_category", "")),
            "text": str(scene.get("text", "")),
            "target": target,
            "cover": round(world.map.cover(protagonist, target), 4) if world and target else 0.0,
        }
    )
    return scene
