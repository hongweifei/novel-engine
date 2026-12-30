"""场景简报：把账本、节拍、时间与上一场结尾交给场景渲染。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from novel_engine.narrative.outline import Beat


@dataclass
class SceneBrief:
    time_marker: str = ""
    props: list[str] = field(default_factory=list)
    names: list[str] = field(default_factory=list)
    beat_goal: str = ""
    beat_decision: str = ""
    beat_cost: str = ""
    beat_evidence: str = ""
    previous_tail: str = ""
    remaining_beats: list[str] = field(default_factory=list)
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
        if self.beat_goal:
            lines.append(
                f"当前节拍：{self.beat_goal}；决策：{self.beat_decision or '未定'}；"
                f"代价：{self.beat_cost or '未定'}；证据变化：{self.beat_evidence or '未定'}"
            )
        if self.previous_tail:
            lines.append(f"上一场结尾：{self.previous_tail}")
        if self.remaining_beats:
            lines.append(f"本章剩余节拍：{'；'.join(self.remaining_beats)}")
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
    beat: Beat | None,
    props: list[str],
    names: list[str],
    previous_tail: str,
    remaining_beats: list[str],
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
        beat_goal=beat.goal if beat else scene.goal,
        beat_decision=beat.decision if beat else "",
        beat_cost=beat.cost if beat else "",
        beat_evidence=beat.evidence if beat else "",
        previous_tail=previous_tail,
        remaining_beats=remaining_beats,
        world_events=world_events,
        npc_voices=npc_voices,
        cognition=cognition,
        overheard=overheard,
        emotion=emotion,
    )
