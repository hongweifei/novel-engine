"""章节草稿：用块序列保存正文，块与动作解耦，场景改写不破坏后续段落。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

from novel_engine.core.models import ActionResult
from novel_engine.core.text import count_words

BlockKind = Literal["action", "scene", "note", "pov", "rendered"]


@dataclass
class DraftBlock:
    kind: BlockKind
    text: str
    category: str = ""
    action_index: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "text": self.text,
            "category": self.category,
            "action_index": self.action_index,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DraftBlock:
        return cls(
            kind=data.get("kind", "note"),
            text=str(data.get("text", "")),
            category=str(data.get("category", "")),
            action_index=data.get("action_index"),
        )


@dataclass
class ChapterDraft:
    blocks: list[DraftBlock] = field(default_factory=list)
    actions: list[ActionResult] = field(default_factory=list)
    memories: list[str] = field(default_factory=list)
    events: list[str] = field(default_factory=list)
    scenes: list[dict[str, Any]] = field(default_factory=list)
    duration: int = 0

    def add_action(self, action: ActionResult, text: str) -> None:
        index = len(self.actions)
        self.actions.append(action)
        if text:
            self.blocks.append(DraftBlock("action", text, action.category, index))

    def add_scene(self, text: str) -> None:
        if text:
            self.blocks.append(DraftBlock("scene", text))

    def add_note(self, text: str) -> None:
        if text:
            self.blocks.append(DraftBlock("note", text))

    def add_pov(self, text: str) -> None:
        if text:
            self.blocks.append(DraftBlock("pov", text))

    def replace_scene(self, start: int, text: str, notes: list[str]) -> None:
        """整场改写后替换场景块，保留注释块。"""
        blocks = [DraftBlock("rendered", text)]
        blocks.extend(DraftBlock("note", note) for note in notes if note)
        self.blocks = self.blocks[:start] + blocks

    def action_blocks(self, start: int = 0) -> list[DraftBlock]:
        return [block for block in self.blocks[start:] if block.kind == "action"]

    def word_count(self) -> int:
        return count_words("\n\n".join(block.text for block in self.blocks))

    def to_dict(self) -> dict[str, Any]:
        return {
            "blocks": [block.to_dict() for block in self.blocks],
            "actions": [action.to_dict() for action in self.actions],
            "memories": list(self.memories),
            "events": list(self.events),
            "scenes": list(self.scenes),
            "duration": self.duration,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChapterDraft:
        return cls(
            blocks=[DraftBlock.from_dict(item) for item in data.get("blocks", [])],
            actions=[ActionResult.from_dict(item) for item in data.get("actions", [])],
            memories=list(data.get("memories", [])),
            events=list(data.get("events", [])),
            scenes=list(data.get("scenes", [])),
            duration=int(data.get("duration", 0) or 0),
        )


def group_blocks(blocks: list[DraftBlock], max_group: int = 3) -> list[str]:
    """把相邻且同类动作合并为段落，场景、注释与视角块保持独立。"""
    paragraphs: list[str] = []
    run: list[DraftBlock] = []

    def flush() -> None:
        current: list[DraftBlock] = []
        for block in run:
            if current and (block.category != current[-1].category or len(current) >= max_group):
                paragraphs.append("".join(item.text for item in current))
                current = []
            current.append(block)
        if current:
            paragraphs.append("".join(item.text for item in current))
        run.clear()

    for block in blocks:
        if block.kind == "action":
            run.append(block)
        else:
            flush()
            if block.text:
                paragraphs.append(block.text)
    flush()
    return [item for item in paragraphs if item]
