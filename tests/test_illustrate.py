from __future__ import annotations

from novel_engine.visual.illustrate import paragraph_at, paragraph_offsets, plan

TEXT = "第一段。\n\n第二段。\n\n第三段。"


def test_paragraph_offsets_cover_all_paragraphs() -> None:
    spans = paragraph_offsets(TEXT)
    assert [TEXT[start:end] for start, end in spans] == ["第一段。", "第二段。", "第三段。"]


def test_paragraph_at_maps_offset() -> None:
    spans = paragraph_offsets(TEXT)
    assert paragraph_at(spans, 0) == 0
    assert paragraph_at(spans, TEXT.index("第二段")) == 1
    assert paragraph_at(spans, len(TEXT) + 10) == 2


def test_plan_inserts_after_first_paragraph_of_scene() -> None:
    scenes = [{"scene_id": "a", "start": TEXT.index("第二段"), "tension": 10}]
    result = plan(TEXT, scenes, 2, lambda scene: "提示词")
    assert [item.after for item in result] == [2]


def test_plan_prefers_release_beats() -> None:
    scenes = [
        {"scene_id": "low", "start": TEXT.index("第一段"), "tension": 90},
        {"scene_id": "release", "start": TEXT.index("第三段"), "tension": 10, "release": True},
    ]
    result = plan(TEXT, scenes, 1, lambda scene: scene["scene_id"])
    assert [item.scene_id for item in result] == ["release"]


def test_plan_caps_and_keeps_document_order() -> None:
    scenes = [
        {"scene_id": "c", "start": TEXT.index("第三段"), "tension": 10},
        {"scene_id": "a", "start": TEXT.index("第一段"), "tension": 50},
        {"scene_id": "b", "start": TEXT.index("第二段"), "tension": 30},
    ]
    result = plan(TEXT, scenes, 2, lambda scene: scene["scene_id"])
    assert [item.scene_id for item in result] == ["a", "b"]


def test_plan_skips_scenes_without_prompt() -> None:
    scenes = [{"scene_id": "a", "start": 0, "tension": 10}]
    assert plan(TEXT, scenes, 2, lambda scene: "") == []


def test_plan_without_scenes_or_limit() -> None:
    assert plan(TEXT, [], 2, lambda scene: "x") == []
    assert plan(TEXT, [{"scene_id": "a", "start": 0}], 0, lambda scene: "x") == []
