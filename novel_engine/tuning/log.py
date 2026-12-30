"""算法调参日志。每章追加一行 JSON，供离线标定与分析。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from filelock import FileLock


class TuningLogger:
    def __init__(self, path: Path | None) -> None:
        self._path = path

    def record(self, data: dict[str, Any]) -> None:
        if self._path is None:
            return
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with (
            FileLock(str(self._path) + ".lock", timeout=30),
            self._path.open("a", encoding="utf-8") as handle,
        ):
            handle.write(json.dumps(data, ensure_ascii=False) + "\n")

    def recent(self, limit: int = 50) -> list[dict[str, Any]]:
        if self._path is None or not self._path.exists():
            return []
        lines = self._path.read_text(encoding="utf-8").splitlines()[-limit:]
        records: list[dict[str, Any]] = []
        for line in lines:
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return records
