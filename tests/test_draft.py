from __future__ import annotations

from novel_engine.orchestration.draft import DraftBlock, group_blocks


def test_group_blocks_merges_adjacent_actions() -> None:
    blocks = [
        DraftBlock("action", "他推开门。", "investigation"),
        DraftBlock("action", "他查看地面。", "investigation"),
    ]
    assert group_blocks(blocks) == ["他推开门。他查看地面。"]


def test_group_blocks_keeps_rendered_scene() -> None:
    blocks = [
        DraftBlock("rendered", "场景改写。"),
        DraftBlock("action", "他推开门。", "investigation"),
        DraftBlock("action", "他查看地面。", "investigation"),
    ]
    assert group_blocks(blocks) == ["场景改写。", "他推开门。他查看地面。"]


def test_group_blocks_breaks_run_on_scene_block() -> None:
    blocks = [
        DraftBlock("action", "他推开门。", "investigation"),
        DraftBlock("scene", "夜，修车铺。"),
        DraftBlock("action", "他查看地面。", "investigation"),
    ]
    assert group_blocks(blocks) == ["他推开门。", "夜，修车铺。", "他查看地面。"]

