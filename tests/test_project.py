from __future__ import annotations

import json
from pathlib import Path

import pytest

from novel_engine.errors import ProjectError
from novel_engine.orchestration.project import PROJECT_FILE, ProjectStore


def test_project_roundtrip(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path / "projects")
    store.create({"id": "current", "title": "测试书稿", "stack_id": "noir"}, {"current_chapter": 0})
    loaded = store.load()
    assert loaded["meta"]["title"] == "测试书稿"
    assert loaded["state"]["current_chapter"] == 0
    assert loaded["chapters"] == []
    assert loaded["critiques"] == []


def test_project_rejects_unknown_version(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path / "projects")
    store.current.mkdir(parents=True)
    (store.current / PROJECT_FILE).write_text(
        json.dumps({"version": 99, "meta": {}, "state": {}, "chapters": [], "critiques": []}),
        encoding="utf-8",
    )
    with pytest.raises(ProjectError):
        store.load()


def test_project_rejects_missing_metadata(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path / "projects")
    store.current.mkdir(parents=True)
    (store.current / PROJECT_FILE).write_text(
        json.dumps({"version": 1, "meta": {}, "state": {}}),
        encoding="utf-8",
    )
    with pytest.raises(ProjectError):
        store.load()


def test_project_shards_chapters_and_reviews(tmp_path: Path) -> None:
    from novel_engine.core.models import Chapter

    store = ProjectStore(tmp_path / "projects")
    store.create({"id": "current", "title": "分片书稿", "stack_id": "noir"}, {"current_chapter": 0})
    chapter = Chapter(
        number=1,
        title="第一章",
        text="正文。",
        word_count=2,
        phase="setup",
        arc="",
        intensity=0.5,
    )
    store.save(
        {"id": "current", "title": "分片书稿", "stack_id": "noir"},
        {"current_chapter": 1},
        [chapter],
        [{"chapter_number": 1, "scores": {"coherence": {"value": 80}}}],
    )
    assert (store.current / "chapters" / "0001.json").exists()
    assert (store.current / "reviews" / "0001.json").exists()
    loaded = store.load()
    assert loaded["chapters"][0].text == "正文。"
    assert loaded["critiques"][0]["chapter_number"] == 1


def test_project_load_index_and_chapter(tmp_path: Path) -> None:
    from novel_engine.core.models import Chapter

    store = ProjectStore(tmp_path / "projects")
    store.create({"id": "current", "title": "分片书稿", "stack_id": "noir"}, {"current_chapter": 0})
    chapters = [
        Chapter(number=1, title="第一章", text="一。", word_count=1, phase="", arc="", intensity=0.5),
        Chapter(number=2, title="第二章", text="二。", word_count=1, phase="", arc="", intensity=0.5),
    ]
    store.save(
        {"id": "current", "title": "分片书稿", "stack_id": "noir"},
        {"current_chapter": 2},
        chapters,
        [{"chapter_number": 2, "scores": {}}],
    )
    index = store.load_index()
    assert len(index["chapters"]) == 2
    assert index["critiques"] == [2]
    loaded = store.load_chapter(2)
    assert loaded.title == "第二章"
    assert loaded.evaluation == {"chapter_number": 2, "scores": {}}


def test_project_rejects_duplicate_chapters(tmp_path: Path) -> None:
    from novel_engine.core.models import Chapter

    store = ProjectStore(tmp_path / "projects")
    store.create({"id": "current", "title": "重复", "stack_id": "noir"}, {"current_chapter": 0})
    chapter = Chapter(number=1, title="一", text="一。", word_count=1, phase="", arc="", intensity=0.5)
    with pytest.raises(ProjectError):
        store.save(
            {"id": "current", "title": "重复", "stack_id": "noir"},
            {"current_chapter": 1},
            [chapter, chapter],
            [],
        )


def test_project_keeps_backup_and_reports_hint(tmp_path: Path) -> None:
    store = ProjectStore(tmp_path / "projects")
    store.create({"id": "current", "title": "备份", "stack_id": "noir"}, {"current_chapter": 0})
    store.save(
        {"id": "current", "title": "备份", "stack_id": "noir"},
        {"current_chapter": 1},
        [],
        [],
    )
    assert (store.current / "project.json.bak").exists()
    (store.current / "project.json").write_text("{bad json", encoding="utf-8")
    with pytest.raises(ProjectError, match="备份"):
        store.load()
