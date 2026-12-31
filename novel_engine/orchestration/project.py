"""书稿与检查点存储：索引、章节、评审分片保存，写入使用原子替换与文件锁。"""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path
from typing import Any

from filelock import FileLock

from novel_engine.core.models import Chapter, Checkpoint
from novel_engine.errors import ProjectError

PROJECT_FORMAT_VERSION = 1
CHECKPOINT_VERSION = 1
PROJECT_FILE = "project.json"
CHECKPOINT_FILE = "checkpoint.json"
CHAPTERS_DIR = "chapters"
REVIEWS_DIR = "reviews"
REPORTS_DIR = "reports"


class ProjectStore:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.current = self.root / "current"
        self._lock = FileLock(str(self.root / ".project.lock"), timeout=30)

    @property
    def exists(self) -> bool:
        return (self.current / PROJECT_FILE).exists()

    @property
    def tuning_log_path(self) -> Path:
        return self.current / "tuning.jsonl"

    @property
    def feedback_path(self) -> Path:
        return self.current / "feedback.jsonl"

    @property
    def run_log_path(self) -> Path:
        return self.current / "runs.jsonl"

    def report_path(self, number: int) -> Path:
        return self.current / REPORTS_DIR / f"{number:04d}.json"

    def assets_dir(self) -> Path:
        return self.current / "assets"

    def save_report(self, number: int, report: dict[str, Any]) -> None:
        with self._lock:
            self.current.mkdir(parents=True, exist_ok=True)
            self._write(str(Path(REPORTS_DIR) / f"{number:04d}.json"), report)

    def load_report(self, number: int) -> dict[str, Any] | None:
        path = self.report_path(number)
        if not path.exists():
            return None
        return self._read(str(Path(REPORTS_DIR) / f"{number:04d}.json"))

    def create(self, meta: dict[str, Any], state: dict[str, Any]) -> None:
        self.current.mkdir(parents=True, exist_ok=True)
        self.save(meta, state, [], [])

    def load(self) -> dict[str, Any]:
        with self._lock:
            return self._load()

    def save(
        self,
        meta: dict[str, Any],
        state: dict[str, Any],
        chapters: list[Chapter],
        critiques: list[dict[str, Any]],
    ) -> None:
        with self._lock:
            self._save(meta, state, chapters, critiques)

    def load_index(self) -> dict[str, Any]:
        with self._lock:
            return self._load_index()

    def load_chapter(self, number: int) -> Chapter:
        with self._lock:
            return self._load_chapter(number)

    def _load_index(self) -> dict[str, Any]:
        if not self.exists:
            raise ProjectError("当前没有书稿")
        data = self._read(PROJECT_FILE)
        version = data.get("version")
        if version != PROJECT_FORMAT_VERSION:
            raise ProjectError(f"书稿格式版本不受支持：{version}，当前版本为 {PROJECT_FORMAT_VERSION}")
        meta = data.get("meta")
        state = data.get("state")
        if not isinstance(meta, dict) or "stack_id" not in meta:
            raise ProjectError("书稿元数据缺失")
        if not isinstance(state, dict):
            raise ProjectError("书稿状态缺失")
        return {
            "meta": meta,
            "state": state,
            "chapters": data.get("chapters", []),
            "critiques": data.get("critiques", []),
        }

    def _load(self) -> dict[str, Any]:
        index = self._load_index()
        chapters = [
            self._load_chapter(int(item.get("number", 0) or 0)) for item in index["chapters"] if isinstance(item, dict)
        ]
        critiques = [
            self._read(self._review_name(int(number))) for number in index["critiques"] if isinstance(number, int)
        ]
        return {
            "meta": index["meta"],
            "state": index["state"],
            "chapters": chapters,
            "critiques": critiques,
        }

    def _load_chapter(self, number: int) -> Chapter:
        chapter = Chapter.from_dict(self._read(self._chapter_name(number)))
        review_path = self.current / self._review_name(number)
        if review_path.exists():
            chapter.evaluation = self._read(self._review_name(number))
        return chapter

    def _save(
        self,
        meta: dict[str, Any],
        state: dict[str, Any],
        chapters: list[Chapter],
        critiques: list[dict[str, Any]],
    ) -> None:
        self.current.mkdir(parents=True, exist_ok=True)
        numbers = [chapter.number for chapter in chapters]
        if len(numbers) != len(set(numbers)):
            raise ProjectError("章节编号重复")
        if any(number <= 0 for number in numbers):
            raise ProjectError("章节编号必须为正数")
        chapter_index = [
            {
                "number": chapter.number,
                "title": chapter.title,
                "word_count": chapter.word_count,
            }
            for chapter in chapters
        ]
        critique_index = [
            int(item.get("chapter_number", 0) or 0) for item in critiques if int(item.get("chapter_number", 0) or 0) > 0
        ]
        self._write(
            PROJECT_FILE,
            {
                "version": PROJECT_FORMAT_VERSION,
                "meta": meta,
                "state": state,
                "chapters": chapter_index,
                "critiques": critique_index,
            },
        )
        for chapter in chapters:
            data = chapter.to_dict()
            data["evaluation"] = None
            self._write(self._chapter_name(chapter.number), data)
        for item in critiques:
            number = int(item.get("chapter_number", 0) or 0)
            if number > 0:
                self._write(self._review_name(number), item)
        self._cleanup(CHAPTERS_DIR, {self._chapter_name(chapter.number) for chapter in chapters})
        self._cleanup(REVIEWS_DIR, {self._review_name(number) for number in critique_index})
        self._cleanup(REPORTS_DIR, {f"{chapter.number:04d}.json" for chapter in chapters})

    def save_checkpoint(self, checkpoint: Checkpoint) -> None:
        with self._lock:
            self.current.mkdir(parents=True, exist_ok=True)
            self._write(CHECKPOINT_FILE, checkpoint.to_dict())

    def load_checkpoint(self) -> Checkpoint | None:
        with self._lock:
            path = self.current / CHECKPOINT_FILE
            if not path.exists():
                return None
            return Checkpoint.from_dict(self._read(CHECKPOINT_FILE))

    def reset(self) -> None:
        with self._lock:
            if self.current.exists():
                shutil.rmtree(self.current)

    def export_path(self, name: str) -> Path:
        output = self.root.parent / "outputs"
        output.mkdir(parents=True, exist_ok=True)
        return output / name

    @staticmethod
    def _chapter_name(number: int) -> str:
        return f"{CHAPTERS_DIR}/{number:04d}.json"

    @staticmethod
    def _review_name(number: int) -> str:
        return f"{REVIEWS_DIR}/{number:04d}.json"

    def _cleanup(self, directory: str, expected: set[str]) -> None:
        path = self.current / directory
        if not path.exists():
            return
        expected_names = {Path(name).name for name in expected}
        for item in path.glob("*.json"):
            if item.name not in expected_names:
                item.unlink()

    def _read(self, name: str) -> Any:
        path = self.current / name
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError as exc:
            raise ProjectError(f"书稿文件缺失：{name}") from exc
        except json.JSONDecodeError as exc:
            backup = path.with_suffix(path.suffix + ".bak")
            hint = f"；可用备份 {backup.name} 恢复" if backup.exists() else ""
            raise ProjectError(f"书稿文件损坏：{name}{hint}") from exc

    def _write(self, name: str, data: Any) -> None:
        path = self.current / name
        path.parent.mkdir(parents=True, exist_ok=True)
        text = json.dumps(data, ensure_ascii=False, indent=2)
        if path.exists() and path.read_text(encoding="utf-8") == text:
            return
        if path.exists():
            shutil.copy2(path, path.with_suffix(path.suffix + ".bak"))
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(text, encoding="utf-8")
        os.replace(temporary, path)
