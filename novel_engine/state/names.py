"""姓名登记：校验并修正正文里的角色姓名。"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any

PERSON_VERBS = (
    "说",
    "问",
    "答",
    "道",
    "走",
    "站",
    "看",
    "听",
    "伸",
    "拔",
    "收",
    "转",
    "低",
    "抬",
    "笑",
    "叹",
    "沉默",
    "开口",
    "回应",
    "点头",
    "摇头",
    "按住",
    "盯着",
    "走近",
    "退开",
    "停下",
    "转身",
    "起身",
    "坐下",
    "伸手",
    "皱眉",
    "把脉",
)


@dataclass
class NameConflict:
    token: str
    canonical: str
    position: int
    reason: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class NameRegistry:
    def __init__(self, characters: dict[str, Any]) -> None:
        self._names = {character_id: str(character.name) for character_id, character in characters.items()}
        self._aliases: dict[str, set[str]] = {}
        self._forbidden: dict[str, set[str]] = {}
        for character_id, character in characters.items():
            fingerprint = character.language_fingerprint or {}
            self._aliases[character_id] = {str(item) for item in fingerprint.get("aliases", []) if item}
            self._forbidden[character_id] = {
                str(item) for item in fingerprint.get("forbidden_names", []) if item
            }

    def name(self, character_id: str) -> str:
        return self._names.get(character_id, "")

    def id_of(self, name: str) -> str:
        for character_id, value in self._names.items():
            if value == name or name in self._aliases.get(character_id, set()):
                return character_id
        return ""

    def all_names(self) -> list[str]:
        result: list[str] = []
        for character_id, value in self._names.items():
            result.append(value)
            result.extend(sorted(self._aliases.get(character_id, set())))
        return sorted(set(result), key=len, reverse=True)

    def check(self, text: str, protagonist: str) -> list[NameConflict]:
        canonical = self._names.get(protagonist, "")
        if not canonical:
            return []
        conflicts: list[NameConflict] = []
        for token in sorted(self._forbidden.get(protagonist, set()), key=len, reverse=True):
            position = text.find(token)
            while position != -1:
                conflicts.append(NameConflict(token, canonical, position, "forbidden_name"))
                position = text.find(token, position + len(token))
        aliases = self._aliases.get(protagonist, set())
        for match in re.finditer(r"[\u4e00-\u9fff]{2}", text):
            token = match.group(0)
            if token == canonical or token in aliases or token in self._forbidden.get(protagonist, set()):
                continue
            if not token.endswith(canonical[-1]):
                continue
            tail = text[match.end() : match.end() + 3]
            if not any(tail.startswith(verb) for verb in PERSON_VERBS):
                continue
            conflicts.append(NameConflict(token, canonical, match.start(), "near_name"))
        return conflicts

    def repair(self, text: str, protagonist: str) -> tuple[str, list[NameConflict]]:
        conflicts = self.check(text, protagonist)
        if not conflicts:
            return text, []
        repaired = text
        for conflict in sorted(conflicts, key=lambda item: item.position, reverse=True):
            start = conflict.position
            end = start + len(conflict.token)
            if repaired[start:end] == conflict.token:
                repaired = repaired[:start] + conflict.canonical + repaired[end:]
        return repaired, conflicts
