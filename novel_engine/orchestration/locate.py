"""场景定位与插图锚点：正文改动后重新对齐段落与偏移。"""

from __future__ import annotations

from typing import Any


def locate_scenes(text: str, scenes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按场景正文在文本中的位置重新计算起止偏移，找不到时落在游标处。"""
    result: list[dict[str, Any]] = []
    cursor = 0
    for scene in scenes:
        body = str(scene.get("text", ""))
        start = text.find(body, cursor) if body else -1
        if start < 0 and body:
            start = text.find(body[:24], cursor)
        if start < 0:
            start = end = cursor
        else:
            end = start + len(body)
        result.append({**scene, "start": start, "end": end})
        cursor = max(cursor, end)
    return result


def paragraph_count(text: str) -> int:
    """正文按空行分段后的段数。"""
    return len([item for item in text.split("\n\n") if item.strip()])


def clamp_images(images: list[dict[str, Any]], text: str) -> list[dict[str, Any]]:
    """把插图锚点收进正文范围内，超出末段的落回末段。"""
    total = paragraph_count(text)
    result: list[dict[str, Any]] = []
    for item in images:
        after = int(item.get("after", 0) or 0)
        result.append({**item, "after": max(0, min(after, total))})
    return result
