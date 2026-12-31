"""输出指定版本的变更日志段落，供发布说明使用。"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHANGELOG = ROOT / "CHANGELOG.md"
HEADING = re.compile(r"(?m)^## \[(?P<version>[^\]]+)\][^\n]*$")


def section(version: str) -> str:
    text = CHANGELOG.read_text(encoding="utf-8")
    matches = list(HEADING.finditer(text))
    for index, match in enumerate(matches):
        if match.group("version") != version:
            continue
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        return text[match.start() : end].strip() + "\n"
    raise SystemExit(f"CHANGELOG.md 没有 {version} 的记录")


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="输出某个版本的变更日志段落")
    parser.add_argument("version", help="版本号，例如 0.1.53")
    args = parser.parse_args()
    sys.stdout.write(section(args.version))


if __name__ == "__main__":
    main()
