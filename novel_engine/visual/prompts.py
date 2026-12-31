"""配图提示词：从章节与场景状态组装提示词，措辞全部来自配置。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.config.schemas import StyleProfile


def cover_prompt(bundle: ConfigBundle, style: StyleProfile, title: str) -> str:
    """书籍封面提示词。"""
    protagonist = bundle.characters.get(bundle.meta.protagonist)
    values = {
        "genre": bundle.name,
        "title": title,
        "tagline": bundle.world.tagline,
        "protagonist": protagonist.name if protagonist else "",
        "style": style.description,
        "medium": bundle.visual.medium,
    }
    return _fill(bundle, "cover", values)


def chapter_prompt(
    bundle: ConfigBundle,
    style: StyleProfile,
    chapter: int,
    arc: str,
    phase: str,
    location: str,
    mood: str,
) -> str:
    """章节题图提示词。"""
    values = {
        "genre": bundle.name,
        "chapter": str(chapter),
        "arc": arc,
        "phase": phase,
        "location": location,
        "mood": mood,
        "style": style.description,
        "medium": bundle.visual.medium,
    }
    return _fill(bundle, "chapter", values)


def scene_prompt(
    bundle: ConfigBundle,
    style: StyleProfile,
    scene: dict[str, Any],
    mood: str,
) -> str:
    """场景插图提示词。"""
    participants = scene.get("participants") or []
    values = {
        "genre": bundle.name,
        "location": str(scene.get("location", "")),
        "action": str(scene.get("goal", "")),
        "participants": "、".join(str(item) for item in participants),
        "mood": mood,
        "style": style.description,
        "medium": bundle.visual.medium,
    }
    return _fill(bundle, "scene", values)


def _fill(bundle: ConfigBundle, task: str, values: dict[str, str]) -> str:
    if bundle.visual.prompting == "tags":
        tagging = bundle.visual.tagging
        return tagging.separator.join(tagging.tags(task, values))
    template = bundle.visual.templates.get(task, "")
    if not template:
        raise KeyError(f"配图模板不存在：{task}")
    filled = {key: str(value) if value else bundle.visual.empty.get(key, "") for key, value in values.items()}
    text = template.format(**filled)
    if bundle.visual.suffix:
        text = f"{text}，{bundle.visual.suffix}"
    if bundle.visual.negative:
        text = f"{text}（避免：{bundle.visual.negative}）"
    return " ".join(text.split())
