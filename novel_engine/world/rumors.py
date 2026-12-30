"""传闻传播：地点扩散、可信度衰减与变异。"""

from __future__ import annotations

import hashlib
from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.listeners import ListenerScope
from novel_engine.core.models import Rumor
from novel_engine.core.rng import Rng
from novel_engine.world.map import WorldMap


class RumorSystem:
    def __init__(
        self, bundle: ConfigBundle, blackboard: Blackboard, world_map: WorldMap, rng: Rng | None = None
    ) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._map = world_map
        self._rng = rng or Rng()
        self._settings = bundle.world.rumor_settings or {}
        self._listeners = ListenerScope()
        self._listeners.watch(blackboard, "config.revision", lambda _: self.reload())

    def close(self) -> None:
        self._listeners.close()

    def reload(self) -> None:
        """按当前配置重建传闻参数。"""
        self._settings = self._bundle.world.rumor_settings or {}

    def add_rumor(
        self, content: str, origin: dict[str, Any], reliability: float = 1.0, carriers: list[str] | None = None
    ) -> str:
        rumor_id = "r_" + hashlib.sha1(f"{content}:{origin.get('tick', 0)}".encode()).hexdigest()[:8]
        rumor = Rumor(
            rumor_id=rumor_id,
            content=content,
            origin=origin,
            path=[str(origin.get("location", ""))],
            current_reach=[str(origin.get("location", ""))],
            spread_radius=int(self._settings.get("spread_radius", 2) or 2),
            reliability=reliability,
            carriers=carriers or [],
        )
        rumors = list(self._blackboard.get("rumors", []) or [])
        rumors.append(rumor.to_dict())
        self._blackboard.set("rumors", rumors[-100:])
        return rumor_id

    def spread(self, tick: int) -> None:
        rumors = list(self._blackboard.get("rumors", []) or [])
        probabilities = self._settings.get("spread_probabilities", {})
        decay = self._settings.get("reliability_decay", [1.0, 0.9, 0.8, 0.6, 0.4, 0.2])
        base_mutation = float(self._settings.get("base_mutation_rate", 0.15) or 0.15)
        for rumor in rumors:
            reach = list(rumor.get("current_reach", []))
            for location in list(reach):
                for neighbor in self._map.neighbors(location):
                    if neighbor in reach:
                        continue
                    location_type = self._map.get_type(location)
                    probability = float(probabilities.get(location_type, 0.1) or 0.1)
                    if not self._rng.chance(probability):
                        continue
                    reach.append(neighbor)
                    path = list(rumor.get("path", []))
                    path.append(neighbor)
                    rumor["path"] = path
                    rumor["current_reach"] = reach
                    hop = max(0, len(path) - 1)
                    rumor["reliability"] = float(decay[min(hop, len(decay) - 1)])
                    if self._rng.chance(base_mutation * (1 - rumor["reliability"])):
                        rumor["mutations"].append({"type": "夸张", "tick": tick})
            if rumor.get("reliability", 1.0) < 0.1:
                rumor["status"] = "faded"
        self._blackboard.set("rumors", rumors)

    def get_rumors(self, location: str) -> list[dict[str, Any]]:
        rumors = self._blackboard.get("rumors", []) or []
        return [item for item in rumors if location in item.get("current_reach", [])]
