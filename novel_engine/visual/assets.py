"""配图资产：清单、落盘与查询。"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

IMAGE_SUFFIX = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


@dataclass
class Asset:
    asset_id: str
    task: str
    prompt: str
    model: str
    provider: str
    size: str
    file: str
    created_at: str
    chapter: int | None = None
    scene_id: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AssetLibrary:
    root: Path
    assets: list[Asset] = field(default_factory=list)

    @classmethod
    def load(cls, root: Path) -> AssetLibrary:
        manifest = root / "manifest.json"
        if not manifest.exists():
            return cls(root=root)
        data = json.loads(manifest.read_text(encoding="utf-8"))
        items = data.get("assets") or []
        return cls(root=root, assets=[Asset(**item) for item in items if isinstance(item, dict)])

    def save(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "manifest.json").write_text(
            json.dumps({"assets": [item.to_dict() for item in self.assets]}, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

    def add(self, asset: Asset) -> None:
        self.assets = [item for item in self.assets if item.asset_id != asset.asset_id]
        self.assets.append(asset)
        self.save()

    def find(self, asset_id: str) -> Asset | None:
        for item in self.assets:
            if item.asset_id == asset_id:
                return item
        return None

    def query(self, task: str = "", chapter: int | None = None, scene_id: str = "") -> list[Asset]:
        return [
            item
            for item in self.assets
            if (not task or item.task == task)
            and (chapter is None or item.chapter == chapter)
            and (not scene_id or item.scene_id == scene_id)
        ]

    def path(self, asset: Asset) -> Path:
        return self.root / asset.file


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def public(asset: Asset) -> dict[str, Any]:
    data = asset.to_dict()
    data["url"] = f"/api/assets/{asset.asset_id}"
    return data
