"""卷、伏笔与强制汇合。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.config.schemas import ArcConfig
from novel_engine.core.blackboard import Blackboard


class ArcManager:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._arcs = list(bundle.arcs.values())

    def get_current_arc(self) -> ArcConfig | None:
        if not self._arcs:
            return None
        current_id = self._blackboard.get("current_arc")
        for arc in self._arcs:
            if arc.id == current_id:
                return arc
        first = self._arcs[0]
        self._blackboard.set("current_arc", first.id)
        return first

    def get_arc_phase(self, arc_id: str | None = None) -> str:
        arc = self._bundle.arc(arc_id) if arc_id else self.get_current_arc()
        if arc is None:
            return "setup"
        chapter = int(self._blackboard.get("current_chapter", 1) or 1)
        for phase, ranges in arc.phases.items():
            if len(ranges) >= 2 and ranges[0] <= chapter <= ranges[1]:
                return phase
        return "setup"

    def get_arc_field(self, field_name: str) -> Any:
        arc = self.get_current_arc()
        if arc is None:
            return None
        if field_name == "phase":
            return self.get_arc_phase(arc.id)
        return getattr(arc, field_name, None)

    def advance_arc(self) -> ArcConfig | None:
        current = self.get_current_arc()
        if current is None:
            return None
        index = self._arcs.index(current)
        if index + 1 < len(self._arcs):
            next_arc = self._arcs[index + 1]
            self._blackboard.set("current_arc", next_arc.id)
            return next_arc
        return current


class ForeshadowingRegistry:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._entries: dict[str, dict[str, Any]] = {
            item.id: item.model_dump() for item in bundle.foreshadowing.values()
        }

    def plant(self, entry: dict[str, Any]) -> str:
        foreshadowing_id = str(entry.get("id") or entry.get("foreshadowing_id") or "")
        if not foreshadowing_id:
            raise ValueError("伏笔缺少 id")
        entry = {**entry, "id": foreshadowing_id, "status": entry.get("status", "pending")}
        self._entries[foreshadowing_id] = entry
        self._blackboard.set("foreshadowing_registry", list(self._entries.values()))
        return foreshadowing_id

    def mark_reaped(self, foreshadowing_id: str, chapter: int) -> None:
        entry = self._entries.get(foreshadowing_id)
        if entry is None:
            return
        entry["status"] = "reaped"
        entry["reaped_chapter"] = chapter
        self._blackboard.set("foreshadowing_registry", list(self._entries.values()))

    def get_pending(self) -> list[dict[str, Any]]:
        return [item for item in self._entries.values() if item.get("status") == "pending"]

    def get_overdue(self, chapter: int) -> list[dict[str, Any]]:
        result = []
        for item in self._entries.values():
            if item.get("status") == "pending" and int(item.get("deadline_chapter", 0) or 0) < chapter:
                item["status"] = "overdue"
                result.append(item)
        if result:
            self._blackboard.set("foreshadowing_registry", list(self._entries.values()))
        return result

    def auto_reap_score(self, entry: dict[str, Any], scene: dict[str, Any], chapter: int) -> float:
        score = 0.0
        if entry.get("content") and entry.get("content") in scene.get("text", ""):
            score += 30
        if entry.get("location") and entry.get("location") == scene.get("location"):
            score += 25
        if scene.get("action_category") in (entry.get("candidate_actions") or []):
            score += 20
        if self.get_arc_phase() in {"climax", "resolution"}:
            score += 15
        if int(entry.get("deadline_chapter", 0) or 0) - chapter <= 3:
            score += 10
        return score

    def get_arc_phase(self) -> str:
        return "setup"

    def snapshot(self) -> list[dict[str, Any]]:
        return list(self._entries.values())


class ConvergenceManager:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard, arcs: ArcManager) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._arcs = arcs

    def check(self) -> bool:
        arc = self._arcs.get_current_arc()
        if arc is None or arc.convergence is None:
            return False
        chapter = int(self._blackboard.get("current_chapter", 1) or 1)
        remaining = arc.convergence.by_chapter - chapter
        if remaining > 1:
            return False
        if remaining <= 0:
            self._blackboard.set("flags.forced_convergence", True)
            return True
        return False
