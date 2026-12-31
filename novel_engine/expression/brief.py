"""场景简报：把账本、时间与上一场结尾交给场景渲染。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class SceneBrief:
    time_marker: str = ""
    props: list[str] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    previous_tail: str = ""
    world_events: list[str] = field(default_factory=list)
    npc_voices: list[str] = field(default_factory=list)
    cognition: list[str] = field(default_factory=list)
    overheard: list[str] = field(default_factory=list)
    emotion: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def prompt_block(self) -> str:
        lines: list[str] = []
        if self.time_marker:
            lines.append(f"场景时钟：{self.time_marker}")
        if self.props:
            lines.append("道具状态：")
            lines.extend(f"- {item}" for item in self.props)
        if self.names:
            lines.append(f"本章允许出现的姓名：{'、'.join(self.names)}")
        if self.previous_tail:
            lines.append(f"上一场结尾：{self.previous_tail}")
        if self.world_events:
            lines.append("世界动态：")
            lines.extend(f"- {item}" for item in self.world_events)
        if self.npc_voices:
            lines.append("在场人物关系：")
            lines.extend(f"- {item}" for item in self.npc_voices)
        if self.cognition:
            lines.append("角色认知：")
            lines.extend(f"- {item}" for item in self.cognition)
        if self.overheard:
            lines.append("旁听对话：")
            lines.extend(f"- {item}" for item in self.overheard)
        if self.emotion:
            lines.append(f"章节情绪：{self.emotion}")
        return "\n".join(lines)


def build_brief(
    scene: Any,
    props: list[str],
    names: list[str],
    previous_tail: str,
    world_events: list[str],
    npc_voices: list[str],
    cognition: list[str],
    overheard: list[str],
    emotion: str,
    time_marker: str,
) -> SceneBrief:
    return SceneBrief(
        time_marker=time_marker,
        props=props,
        names=names,
        previous_tail=previous_tail,
        world_events=world_events,
        npc_voices=npc_voices,
        cognition=cognition,
        overheard=overheard,
        emotion=emotion,
    )
