"""记忆系统：条目、场景匹配、冷却、衰减与转述。"""

from __future__ import annotations

import hashlib
from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.models import MemoryEntry, MemoryHit
from novel_engine.errors import MemoryError
from novel_engine.tuning.schemas import TuningConfig


class MemorySystem:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard, tuning: TuningConfig | None = None) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._tuning = tuning or TuningConfig()

    def add(self, character_id: str, entry: dict[str, Any]) -> str:
        memories = list(self._blackboard.get(f"characters.{character_id}.known.memory", []) or [])
        content = str(entry.get("content", ""))
        for existing in memories:
            if content and existing.get("content") == content:
                return str(existing.get("memory_id", ""))
        memory_id = str(entry.get("memory_id") or self._make_id(character_id, entry))
        entry = {**entry, "memory_id": memory_id, "owner": character_id}
        memories = [item for item in memories if item.get("memory_id") != memory_id]
        memories.append(entry)
        self._blackboard.set(f"characters.{character_id}.known.memory", memories)
        return memory_id

    def match(self, character_id: str, scene: dict[str, Any]) -> list[MemoryHit]:
        entries = self._blackboard.get(f"characters.{character_id}.known.memory", []) or []
        chapter = int(self._blackboard.get("current_chapter", 1) or 1)
        hits: list[MemoryHit] = []
        for raw in entries:
            entry = MemoryEntry.from_dict(raw)
            score, reasons = self._score(entry, scene)
            keyword_hit = self._keyword_hit(entry, scene)
            participant_hit = self._participant_hit(entry, scene)
            location_hit = self._location_hit(entry, scene)
            if score < 0.6 and not (keyword_hit or participant_hit or location_hit):
                continue
            cooldown = self._cooldown(entry)
            if entry.triggered_chapter is not None and chapter - entry.triggered_chapter < cooldown:
                continue
            if keyword_hit:
                reasons.append("keywords")
            if participant_hit:
                reasons.append("participants")
            if location_hit:
                reasons.append("location")
            hits.append(MemoryHit(entry, round(score, 3), reasons))
        hits.sort(key=lambda item: item.score, reverse=True)
        return hits

    def recall(self, character_id: str, memory_id: str) -> dict[str, Any] | None:
        entries = list(self._blackboard.get(f"characters.{character_id}.known.memory", []) or [])
        for entry in entries:
            if entry.get("memory_id") == memory_id:
                entry["recall_count"] = int(entry.get("recall_count", 0) or 0) + 1
                entry["triggered_chapter"] = int(self._blackboard.get("current_chapter", 1) or 1)
                self._blackboard.set(f"characters.{character_id}.known.memory", entries)
                return entry
        return None

    def decay(self, character_id: str, ticks: int) -> None:
        entries = list(self._blackboard.get(f"characters.{character_id}.known.memory", []) or [])
        changed = False
        for entry in entries:
            importance = float(entry.get("importance", 50) or 0)
            decay = entry.get("decay", {}) or {}
            if decay.get("enabled") is False or importance >= 80:
                continue
            days = max(0, ticks) / 24.0
            if importance < 40 and days > 30 and not entry.get("summary"):
                entry["summary"] = str(entry.get("content", ""))[:40] + "…"
                changed = True
        if changed:
            self._blackboard.set(f"characters.{character_id}.known.memory", entries)

    def share(self, from_id: str, to_id: str, memory_id: str, reliability: float) -> str:
        source = self.get_memory(from_id, memory_id)
        if source is None:
            raise MemoryError(f"记忆不存在：{memory_id}")
        entry = {
            "memory_id": self._make_id(to_id, {"content": source.get("content", ""), "from": from_id}),
            "type": "hearsay",
            "tick": int(self._blackboard.get("sim_tick", 0) or 0),
            "location": source.get("location", ""),
            "participants": [from_id],
            "content": source.get("content", ""),
            "importance": float(source.get("importance", 50) or 50) * max(0.0, min(1.0, reliability)),
            "trigger": {},
            "effects": {},
            "decay": {"enabled": True},
        }
        return self.add(to_id, entry)

    def get_memory(self, character_id: str, memory_id: str) -> dict[str, Any] | None:
        entries = self._blackboard.get(f"characters.{character_id}.known.memory", []) or []
        for entry in entries:
            if entry.get("memory_id") == memory_id:
                return entry
        return None

    def get_field(self, memory_id: str, field_name: str) -> Any:
        owner = self._find_owner(memory_id)
        if owner is None:
            return None
        entry = self.get_memory(owner, memory_id)
        if entry is None:
            return None
        if field_name == "triggered":
            return entry.get("triggered_chapter") is not None
        return entry.get(field_name)

    def is_triggered(self, character_id: str, memory_id: str) -> bool:
        entry = self.get_memory(character_id, memory_id)
        return bool(entry and entry.get("triggered_chapter") is not None)

    def _score(self, entry: MemoryEntry, scene: dict[str, Any]) -> tuple[float, list[str]]:
        score = 0.0
        reasons: list[str] = []
        trigger = entry.trigger or {}
        location_type = trigger.get("location_type")
        if location_type and location_type == scene.get("location_type"):
            score += 0.3
            reasons.append("location_type")
        elif entry.location and entry.location == scene.get("location"):
            score += 0.3
            reasons.append("location")
        present_min = int(trigger.get("present_count", 0) or 0)
        if present_min and int(scene.get("present_count", 0) or 0) >= present_min:
            score += 0.2
            reasons.append("present_count")
        state_overlap = set(trigger.get("character_state", []) or []) & set(scene.get("character_state", []) or [])
        if state_overlap:
            score += 0.2
            reasons.append("character_state")
        action_categories = trigger.get("action_categories", []) or []
        if action_categories and scene.get("action_category") in action_categories:
            score += 0.3
            reasons.append("action_category")
        return score, reasons

    @staticmethod
    def _keyword_hit(entry: MemoryEntry, scene: dict[str, Any]) -> bool:
        keywords = (entry.trigger or {}).get("keywords", []) or []
        text = f"{scene.get('text', '')}{scene.get('location', '')}{scene.get('location_type', '')}"
        return any(keyword in text for keyword in keywords)

    @staticmethod
    def _participant_hit(entry: MemoryEntry, scene: dict[str, Any]) -> bool:
        participants = (entry.trigger or {}).get("participants", []) or []
        present = set(scene.get("participants", []) or [])
        return any(participant in present for participant in participants)

    @staticmethod
    def _location_hit(entry: MemoryEntry, scene: dict[str, Any]) -> bool:
        return bool(entry.location and entry.location == scene.get("location"))

    def _cooldown(self, entry: MemoryEntry) -> int:
        tuning = self._tuning.memory
        return max(1, int(tuning.cooldown_base - entry.importance / tuning.cooldown_importance_divisor))

    @staticmethod
    def _make_id(character_id: str, entry: dict[str, Any]) -> str:
        raw = f"{character_id}:{entry.get('content', '')}:{entry.get('tick', 0)}"
        return "mem_" + hashlib.sha1(raw.encode("utf-8")).hexdigest()[:10]

    def _find_owner(self, memory_id: str) -> str | None:
        for character in self._bundle.characters.values():
            if self.get_memory(character.id, memory_id) is not None:
                return character.id
        return None
