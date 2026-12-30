"""关系化台词：把关系强度转换成称呼、语气与话题偏好。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class RelationVoice:
    target: str
    address: str
    tone: str
    topics: list[str]
    avoid: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def prompt_line(self) -> str:
        return (
            f"{self.target}：称呼「{self.address}」，语气{self.tone}，"
            f"谈「{'、'.join(self.topics)}」，避开「{'、'.join(self.avoid)}」"
        )


class DialogueProfiles:
    def __init__(self, bundle: Any, blackboard: Any, relations: Any, factions: Any = None) -> None:
        self._bundle = bundle
        self._board = blackboard
        self._relations = relations
        self._factions = factions

    def strength(self, source: str, target: str) -> float:
        edge = self._relations.get(source, target)
        value = edge.strength if edge else 0.0
        if self._factions is not None:
            value += self._factions.stance_between(source, target)
        return max(-100.0, min(100.0, value))

    def _axis_voice(self, character_id: str, participant: str) -> RelationVoice | None:
        dominant = self._relations.dominant_axis(character_id, participant) if self._relations else ""
        if not dominant:
            return None
        for config in self._bundle.world.relation_axes:
            if config.id != dominant or not config.tone:
                continue
            character = self._bundle.character(participant)
            return RelationVoice(
                target=character.name,
                address=character.address or character.name,
                tone=config.tone,
                topics=list(config.topics),
                avoid=list(config.avoid),
            )
        return None

    def profiles(self, character_id: str, participants: list[str]) -> list[RelationVoice]:
        result: list[RelationVoice] = []
        for participant in participants:
            if participant == character_id or participant not in self._bundle.characters:
                continue
            axis_voice = self._axis_voice(character_id, participant)
            if axis_voice is not None:
                result.append(axis_voice)
                continue
            strength = self.strength(character_id, participant)
            character = self._bundle.character(participant)
            name = character.name
            address = character.address or name
            if strength >= 40:
                result.append(
                    RelationVoice(
                        target=name,
                        address=name,
                        tone="放松，偶尔停顿",
                        topics=["过去的事", "下一步的安排"],
                        avoid=["客套话"],
                    )
                )
            elif strength <= -40:
                result.append(
                    RelationVoice(
                        target=name,
                        address="姓" + name[0],
                        tone="冷，句子短",
                        topics=["旧账", "眼前这一招"],
                        avoid=["解释", "求"],
                    )
                )
            else:
                result.append(
                    RelationVoice(
                        target=name,
                        address=address,
                        tone="客套，留半句",
                        topics=["眼前的交易", "彼此都认的规矩"],
                        avoid=["交底"],
                    )
                )
        return result
