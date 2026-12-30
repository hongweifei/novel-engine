"""检查仓库文档的相对链接，避免失效引用。"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\[[^\]]*\]\(([^)]+)\)")
SKIP_PREFIXES = ("http://", "https://", "mailto:", "#", "tel:")
DOCUMENTS = [
    ROOT / "README.md",
    ROOT / "CONTRIBUTING.md",
    ROOT / "SECURITY.md",
    ROOT / "CODE_OF_CONDUCT.md",
    ROOT / "CHANGELOG.md",
    *sorted((ROOT / "docs").glob("*.md")),
]


def targets(text: str) -> list[str]:
    result: list[str] = []
    for match in LINK.finditer(text):
        target = match.group(1).strip()
        if target.startswith("<") and target.endswith(">"):
            target = target[1:-1]
        target = target.split("#", 1)[0]
        if not target or target.startswith(SKIP_PREFIXES):
            continue
        result.append(target)
    return result


def main() -> int:
    broken: list[str] = []
    for document in DOCUMENTS:
        if not document.exists():
            continue
        text = document.read_text(encoding="utf-8")
        for target in targets(text):
            path = (document.parent / target).resolve()
            if not path.exists():
                broken.append(f"{document.relative_to(ROOT)} -> {target}")
    if broken:
        print("失效链接：")
        for item in broken:
            print(f"- {item}")
        return 1
    print(f"检查 {len(DOCUMENTS)} 份文档，链接全部有效")
    return 0


if __name__ == "__main__":
    sys.exit(main())
