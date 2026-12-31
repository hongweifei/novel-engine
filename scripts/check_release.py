"""检查版本号在发布提交、变更日志、锁定文件与标签之间保持一致。

持续集成在每次推送时运行本脚本；发布工作流在标签上额外核对标签名与版本号。
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYPROJECT = ROOT / "pyproject.toml"
PACKAGE_INIT = ROOT / "novel_engine" / "__init__.py"
UV_LOCK = ROOT / "uv.lock"
CHANGELOG = ROOT / "CHANGELOG.md"

VERSION_LINE = re.compile(r'(?m)^version = "([^"]+)"$')
INIT_VERSION_LINE = re.compile(r'(?m)^__version__ = "([^"]+)"$')
CHANGELOG_HEADING = re.compile(r"(?m)^## \[([^\]]+)\]")
LOCK_PACKAGE = re.compile(r'(?ms)^\[\[package\]\]\nname = "novel-engine"\nversion = "([^"]+)"')


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def project_version() -> str:
    match = VERSION_LINE.search(read(PYPROJECT))
    if match is None:
        raise SystemExit("pyproject.toml 缺少 version 字段")
    return match.group(1)


def check(name: str, actual: str, expected: str) -> list[str]:
    if actual == expected:
        return []
    return [f"{name} 为 {actual}，期望 {expected}"]


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="检查版本号一致性")
    default_tag = os.environ.get("GITHUB_REF_NAME", "") if os.environ.get("GITHUB_REF_TYPE") == "tag" else ""
    parser.add_argument("--tag", default=default_tag, help="发布标签，例如 v0.1.53")
    args = parser.parse_args()

    version = project_version()
    problems: list[str] = []

    init_match = INIT_VERSION_LINE.search(read(PACKAGE_INIT))
    problems.extend(check("novel_engine/__init__.py", init_match.group(1) if init_match else "缺失", version))

    lock_match = LOCK_PACKAGE.search(read(UV_LOCK))
    problems.extend(check("uv.lock", lock_match.group(1) if lock_match else "缺失", version))

    headings = CHANGELOG_HEADING.findall(read(CHANGELOG))
    problems.extend(check("CHANGELOG.md 最新条目", headings[0] if headings else "缺失", version))
    if headings.count(version) > 1:
        problems.append(f"CHANGELOG.md 重复记录 {version}")

    if args.tag:
        expected = f"v{version}"
        if args.tag != expected:
            problems.append(f"标签为 {args.tag}，期望 {expected}")

    if problems:
        for problem in problems:
            print(f"不一致：{problem}")
        sys.exit(1)

    print(f"版本号一致：{version}")


if __name__ == "__main__":
    main()
