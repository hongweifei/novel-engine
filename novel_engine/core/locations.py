"""地点类型解析：实例地图优先，世界地图其次。"""

from __future__ import annotations

from novel_engine.config.repository import ConfigBundle
from novel_engine.config.schemas import WorldMapLocation
from novel_engine.core.blackboard import Blackboard


def location_type(bundle: ConfigBundle, blackboard: Blackboard, location: str) -> str:
    overlay = blackboard.get("instance.locations", None)
    if isinstance(overlay, dict) and overlay:
        raw = overlay.get(location)
        if isinstance(raw, WorldMapLocation):
            return raw.type
        if isinstance(raw, dict) and raw.get("type"):
            return str(raw["type"])
    item = bundle.world.world_map.locations.get(location)
    return item.type if item else "unknown"
