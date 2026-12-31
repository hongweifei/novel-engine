from __future__ import annotations

from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.locate import clamp_images, locate_scenes, paragraph_count


def test_locate_scenes_matches_appended_text() -> None:
    text = "第一段。\n\n第二段。\n\n第三段。"
    scenes = [{"scene_id": "a", "text": "第一段。"}, {"scene_id": "b", "text": "第三段。"}]
    located = locate_scenes(text, scenes)
    assert [item["start"] for item in located] == [0, text.index("第三段")]
    assert [item["end"] for item in located] == [len("第一段。"), text.index("第三段") + len("第三段。")]


def test_locate_scenes_keeps_cursor_when_body_missing() -> None:
    text = "第一段。\n\n第二段。"
    located = locate_scenes(text, [{"scene_id": "a", "text": "不存在的内容"}])
    assert located[0]["start"] == located[0]["end"] == 0


def test_paragraph_count_ignores_blank_lines() -> None:
    assert paragraph_count("甲\n\n\n\n乙\n\n") == 2
    assert paragraph_count("") == 0


def test_clamp_images_limits_to_paragraphs() -> None:
    images = [{"after": 99}, {"after": -3}]
    clamped = clamp_images(images, "甲\n\n乙")
    assert [item["after"] for item in clamped] == [2, 0]


def test_editing_relocates_scenes(engine: Engine) -> None:
    chapter = engine.generate_chapter()
    assert chapter is not None
    first = chapter.scenes[0]
    engine.update_chapter(chapter.number, chapter.text + "\n\n新加的收尾段。")
    stored = next(item for item in engine.chapters if item.number == chapter.number)
    assert stored.scenes[0]["start"] == first["start"]
    assert stored.scenes[-1]["end"] <= len(stored.text)
    assert stored.text.endswith("新加的收尾段。")


def test_editing_clamps_image_anchors(engine: Engine) -> None:
    chapter = engine.generate_chapter()
    assert chapter is not None
    chapter.images = [{"asset_id": "x", "after": 999, "caption": "图", "scene_id": ""}]
    engine.update_chapter(chapter.number, "只剩一段。")
    stored = next(item for item in engine.chapters if item.number == chapter.number)
    assert stored.images[0]["after"] == 1
