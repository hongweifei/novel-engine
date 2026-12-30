"""关系网络：角色之间的有向边，记录类型、强度、债务与最后接触时间。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from novel_engine.core.blackboard import Blackboard
from novel_engine.core.listeners import ListenerScope

RELATION_TYPES = {
    "trust": 1.0,
    "love": 1.2,
    "debt": 0.8,
    "fear": -0.9,
    "hate": -1.2,
    "rivalry": -0.7,
    "alliance": 1.1,
}


@dataclass
class RelationEdge:
    source: str
    target: str
    relation_type: str = "trust"
    strength: float = 0.0
    bond: float = 0.0
    bond_set: bool = False
    debt: float = 0.0
    last_tick: int = 0
    history: list[dict[str, Any]] = field(default_factory=list)
    axes: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RelationEdge:
        strength = float(data.get("strength", 0.0) or 0.0)
        return cls(
            source=str(data.get("source", "")),
            target=str(data.get("target", "")),
            relation_type=str(data.get("relation_type", "trust")),
            strength=strength,
            bond=float(data.get("bond", strength) or 0.0),
            bond_set=bool(data.get("bond_set", True)),
            debt=float(data.get("debt", 0.0) or 0.0),
            last_tick=int(data.get("last_tick", 0) or 0),
            history=list(data.get("history", [])),
            axes={str(key): float(value) for key, value in (data.get("axes", {}) or {}).items()},
        )


class RelationGraph:
    def __init__(
        self,
        blackboard: Blackboard,
        edges: list[RelationEdge] | None = None,
        bond_follow: float = 0.25,
    ) -> None:
        self._blackboard = blackboard
        self._bond_follow = bond_follow
        self._edges: dict[tuple[str, str], RelationEdge] = {(edge.source, edge.target): edge for edge in edges or []}
        self._writing = False
        self._listeners = ListenerScope()
        self._listeners.watch(blackboard, "relations", self._on_relations, priority=90, force=True)

    def close(self) -> None:
        self._listeners.close()

    @classmethod
    def from_blackboard(
        cls,
        blackboard: Blackboard,
        characters: dict[str, Any],
        bond_follow: float = 0.25,
    ) -> RelationGraph:
        stored = blackboard.get("relations", []) or []
        edges = [RelationEdge.from_dict(item) for item in stored if isinstance(item, dict)]
        graph = cls(blackboard, edges, bond_follow)
        if not graph._edges:
            for character in characters.values():
                for target, value in (character.persistent.get("relationships", {}) or {}).items():
                    graph.set(
                        character.id,
                        str(target),
                        strength=float(value.get("value", 0) or 0),
                        relation_type=str(value.get("label", "trust")),
                    )
            graph.persist()
        return graph

    def persist(self) -> None:
        self._writing = True
        try:
            self._blackboard.set(
                "relations",
                [edge.to_dict() for edge in self._edges.values()],
            )
        finally:
            self._writing = False

    def _on_relations(self, value: Any = None) -> None:
        if not self._writing:
            self.reload()

    def reload(self) -> None:
        """按黑板重新载入关系边，用于隔离推演后恢复。"""
        stored = self._blackboard.get("relations", []) or []
        self._edges = {
            (edge.source, edge.target): edge
            for edge in (RelationEdge.from_dict(item) for item in stored if isinstance(item, dict))
        }

    def get(self, source: str, target: str) -> RelationEdge | None:
        return self._edges.get((source, target))

    def set(
        self,
        source: str,
        target: str,
        strength: float,
        relation_type: str = "trust",
        tick: int = 0,
        reason: str = "",
        bond: float | None = None,
    ) -> RelationEdge:
        edge = self._edges.get((source, target))
        if edge is None:
            edge = RelationEdge(source=source, target=target)
            self._edges[(source, target)] = edge
        edge.strength = max(-100.0, min(100.0, strength))
        edge.relation_type = relation_type
        edge.last_tick = tick
        if bond is not None:
            edge.bond = max(-100.0, min(100.0, bond))
            edge.bond_set = True
        elif not edge.bond_set:
            edge.bond = edge.strength
            edge.bond_set = True
        else:
            edge.bond = max(
                -100.0,
                min(100.0, edge.bond + (edge.strength - edge.bond) * self._bond_follow),
            )
        if reason:
            edge.history.append({"tick": tick, "reason": reason, "strength": edge.strength, "bond": edge.bond})
            edge.history = edge.history[-20:]
        self.persist()
        return edge

    def adjust(
        self,
        source: str,
        target: str,
        delta: float,
        tick: int,
        reason: str = "",
    ) -> RelationEdge:
        edge = self._edges.get((source, target)) or RelationEdge(source=source, target=target)
        self._edges[(source, target)] = edge
        return self.set(
            source,
            target,
            edge.strength + delta,
            edge.relation_type,
            tick,
            reason,
        )

    def strength(self, source: str, target: str) -> float:
        edge = self._edges.get((source, target))
        return edge.strength if edge else 0.0

    def axis(self, source: str, target: str, axis: str) -> float:
        edge = self._edges.get((source, target))
        return float(edge.axes.get(axis, 0.0)) if edge else 0.0

    def axes_of(self, source: str, target: str) -> dict[str, float]:
        edge = self._edges.get((source, target))
        return dict(edge.axes) if edge else {}

    def adjust_axis(
        self,
        source: str,
        target: str,
        axis: str,
        delta: float,
        tick: int,
        reason: str = "",
    ) -> float:
        edge = self._edges.get((source, target)) or RelationEdge(source=source, target=target)
        self._edges[(source, target)] = edge
        value = max(-100.0, min(100.0, float(edge.axes.get(axis, 0.0)) + delta))
        edge.axes[axis] = value
        edge.last_tick = tick
        if reason:
            edge.history.append({"tick": tick, "reason": reason, "axis": axis, "value": value})
            edge.history = edge.history[-20:]
        self.persist()
        return value

    def dominant_axis(self, source: str, target: str) -> str:
        edge = self._edges.get((source, target))
        if edge is None or not edge.axes:
            return ""
        return max(edge.axes, key=lambda key: abs(edge.axes[key]))

    def decay(self, settings: Any, tick: int, ticks: int) -> int:
        if settings is None or not settings.enabled:
            return 0
        changed = 0
        span = max(1, ticks)
        for edge in self._edges.values():
            if tick - edge.last_tick < settings.idle_ticks:
                continue
            before = (edge.strength, edge.bond)
            relax = min(1.0, settings.per_tick * span)
            if relax > 0:
                edge.strength = max(
                    -100.0,
                    min(100.0, edge.strength + (edge.bond - edge.strength) * relax),
                )
            if edge.bond and settings.bond_per_tick > 0:
                direction = 1.0 if edge.bond > 0 else -1.0
                edge.bond = max(
                    -100.0,
                    min(100.0, edge.bond - direction * min(abs(edge.bond), settings.bond_per_tick * span)),
                )
            if abs(edge.strength) <= settings.floor:
                edge.strength = 0.0
            if abs(edge.bond) <= settings.floor:
                edge.bond = 0.0
            if (edge.strength, edge.bond) != before:
                changed += 1
        if changed:
            self.persist()
        return changed

    def neighbors(self, source: str) -> list[RelationEdge]:
        return [edge for edge in self._edges.values() if edge.source == source]

    def strongest(self, source: str) -> RelationEdge | None:
        edges = self.neighbors(source)
        return max(edges, key=lambda item: item.strength) if edges else None

    def hostiles(self, source: str) -> list[RelationEdge]:
        return [edge for edge in self.neighbors(source) if edge.strength <= -40]

    def allies(self, source: str) -> list[RelationEdge]:
        return [edge for edge in self.neighbors(source) if edge.strength >= 40]

    def prompt_lines(self, character_id: str) -> list[str]:
        return [
            f"{edge.target}：{edge.relation_type} {edge.strength:.0f}，最后接触于 {edge.last_tick}"
            for edge in sorted(self.neighbors(character_id), key=lambda item: -abs(item.strength))[:6]
        ]
