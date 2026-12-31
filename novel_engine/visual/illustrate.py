"""内容插图：从章节正文与场景记录里挑选位置，按场景事实拼出提示词。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class Plan:
    scene_id: str
    after: int
    prompt: str
    caption: str


def paragraph_offsets(text: str) -> list[tuple[int, int]]:
    """正文中每段的起止偏移，按空行分段。"""
    spans: list[tuple[int, int]] = []
    cursor = 0
    for part in text.split("\n\n"):
        start = text.find(part, cursor)
        if start < 0:
            continue
        end = start + len(part)
        if part.strip():
            spans.append((start, end))
        cursor = end
    return spans


def paragraph_at(spans: list[tuple[int, int]], offset: int) -> int:
    """偏移落在第几段，越界时取最后一段。"""
    for index, (start, end) in enumerate(spans):
        if start <= offset <= end:
            return index
    return max(0, len(spans) - 1)


def plan(text: str, scenes: list[dict[str, Any]], limit: int, build_prompt) -> list[Plan]:
    """挑选插图位置。

    释放节拍所在的场景优先，其次取张力最高的场景；同分时按正文先后。插图放在该场景首段之后。
    """
    if limit <= 0 or not scenes:
        return []
    spans = paragraph_offsets(text)
    if not spans:
        return []
    ranked = sorted(
        scenes,
        key=lambda item: (
            -int(bool(item.get("release"))),
            -float(item.get("tension", 0) or 0),
            int(item.get("start", 0) or 0),
        ),
    )
    chosen = sorted(ranked[:limit], key=lambda item: int(item.get("start", 0) or 0))
    result: list[Plan] = []
    for scene in chosen:
        start = int(scene.get("start", 0) or 0)
        index = paragraph_at(spans, start) + 1
        scene_id = str(scene.get("scene_id", ""))
        prompt = build_prompt(scene)
        if not prompt:
            continue
        result.append(
            Plan(
                scene_id=scene_id,
                after=min(index, len(spans)),
                prompt=prompt,
                caption=str(scene.get("location", "")),
            )
        )
    return result
