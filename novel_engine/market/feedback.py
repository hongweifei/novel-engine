"""外部市场反馈：平台追读、章评或人工标注，按章节合并到市场分数。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from filelock import FileLock


@dataclass
class FeedbackEntry:
    chapter: int
    retention: float
    market_fit: float
    editorial_score: float | None = None
    reader_score: float | None = None
    source: str = ""
    comment: str = ""


class FeedbackSource(Protocol):
    def get(self, chapter: int) -> FeedbackEntry | None: ...


class EmptyFeedbackSource:
    def get(self, chapter: int) -> FeedbackEntry | None:
        return None


class JsonlFeedbackSource:
    def __init__(self, path: Path) -> None:
        self._path = Path(path)

    def get(self, chapter: int) -> FeedbackEntry | None:
        if not self._path.exists():
            return None
        for line in self._path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if int(payload.get("chapter", 0) or 0) != chapter:
                continue
            retention = payload.get("retention")
            market_fit = payload.get("market_fit")
            if not isinstance(retention, (int, float)) or not isinstance(market_fit, (int, float)):
                continue
            editorial = payload.get("editorial", payload.get("editorial_score"))
            reader = payload.get("reader", payload.get("reader_score"))
            return FeedbackEntry(
                chapter=chapter,
                retention=max(0.0, min(100.0, float(retention))),
                market_fit=max(0.0, min(100.0, float(market_fit))),
                editorial_score=_clamp(editorial),
                reader_score=_clamp(reader),
                source=str(payload.get("source", "")),
                comment=str(payload.get("comment", "")),
            )
        return None


def write_feedback(path: Path, rows: list[dict]) -> int:
    entries: list[dict] = []
    for row in rows:
        try:
            chapter = int(row.get("chapter", 0) or 0)
            retention = float(row.get("retention"))
            market_fit = float(row.get("market_fit"))
        except (TypeError, ValueError):
            continue
        if chapter <= 0:
            continue
        if not 0 <= retention <= 100 or not 0 <= market_fit <= 100:
            continue
        editorial = _clamp(row.get("editorial", row.get("editorial_score")))
        reader = _clamp(row.get("reader", row.get("reader_score")))
        entry = {
            "chapter": chapter,
            "retention": round(retention, 2),
            "market_fit": round(market_fit, 2),
            "source": str(row.get("source", "")),
            "comment": str(row.get("comment", "")),
        }
        if editorial is not None:
            entry["editorial"] = editorial
        if reader is not None:
            entry["reader"] = reader
        entries.append(entry)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join(json.dumps(item, ensure_ascii=False) for item in entries)
    with FileLock(str(path) + ".lock", timeout=30):
        path.write_text(text + ("\n" if text else ""), encoding="utf-8")
    return len(entries)


def _clamp(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, min(100.0, number))
