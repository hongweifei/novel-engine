"""按约定式提交计算版本号、生成变更日志、创建发布提交与标签。

版本号与变更日志由发布流程统一写入。发布时运行本脚本：它读取上一次标签之后的
提交，按提交类型计算下一个版本，写入变更日志与两处版本号，提交为 ``chore(release)``，
打附注标签，推送开发分支与标签，再把主干快进到发布提交。

用法：

    uv run python scripts/release.py                 # 按提交自动判断
    uv run python scripts/release.py patch           # 修订版本
    uv run python scripts/release.py minor           # 次版本
    uv run python scripts/release.py major           # 主版本
    uv run python scripts/release.py --dry-run       # 只看结果，不改动仓库
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHANGELOG = ROOT / "CHANGELOG.md"
PYPROJECT = ROOT / "pyproject.toml"
PACKAGE_INIT = ROOT / "novel_engine" / "__init__.py"

RELEASE_BRANCH = "develop"
MAIN_BRANCH = "main"
COMMIT_PATTERN = re.compile(r"^(?P<type>[a-z]+)(?:\((?P<scope>[^)]+)\))?(?P<breaking>!)?: (?P<subject>.+)$")
VERSION_LINE = re.compile(r'(?m)^version = "[^"]+"$')
INIT_VERSION_LINE = re.compile(r'(?m)^__version__ = "[^"]+"$')
CHANGELOG_HEADING = re.compile(r"(?m)^## \[")
SECTION_HEADING = re.compile(r"(?m)^## \[(?P<version>[^\]]+)\]")
GROUPS = [
    ("breaking", "破坏性变更"),
    ("feat", "新增"),
    ("fix", "修复"),
    ("change", "变更"),
    ("docs", "文档"),
    ("engineering", "工程与测试"),
]
TYPE_TO_GROUP = {
    "feat": "feat",
    "fix": "fix",
    "perf": "change",
    "refactor": "change",
    "style": "change",
    "revert": "change",
    "docs": "docs",
    "test": "engineering",
    "build": "engineering",
    "ci": "engineering",
    "chore": "engineering",
}


@dataclass(frozen=True)
class Commit:
    type: str
    scope: str
    breaking: bool
    subject: str


def run(*args: str) -> str:
    result = subprocess.run(args, cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8")
    return result.stdout.strip()


def git(*args: str) -> str:
    return run("git", *args)


def current_version() -> str:
    match = VERSION_LINE.search(PYPROJECT.read_text(encoding="utf-8"))
    if match is None:
        raise SystemExit("pyproject.toml 缺少 version 字段")
    return match.group(0).split('"')[1]


def parse_commit(subject: str) -> Commit:
    match = COMMIT_PATTERN.match(subject)
    if match is None:
        return Commit(type="other", scope="", breaking=False, subject=subject)
    return Commit(
        type=match.group("type"),
        scope=match.group("scope") or "",
        breaking=bool(match.group("breaking")),
        subject=match.group("subject"),
    )


def release_commits(commits: list[Commit]) -> list[Commit]:
    return [commit for commit in commits if not (commit.type == "chore" and commit.scope == "release")]


def next_version(version: str, commits: list[Commit], choice: str) -> str:
    major, minor, patch = (int(part) for part in version.split("."))
    if choice == "major":
        return f"{major + 1}.0.0"
    if choice == "minor":
        return f"{major}.{minor + 1}.0"
    if choice == "patch":
        return f"{major}.{minor}.{patch + 1}"
    if any(commit.breaking for commit in commits):
        return f"{major + 1}.0.0" if major else f"{major}.{minor + 1}.0"
    if any(commit.type == "feat" for commit in commits):
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def changelog_section(version: str, commits: list[Commit], day: str) -> str:
    buckets: dict[str, list[str]] = {key: [] for key, _ in GROUPS}
    for commit in commits:
        if commit.breaking:
            buckets["breaking"].append(format_entry(commit))
            continue
        buckets[TYPE_TO_GROUP.get(commit.type, "engineering")].append(format_entry(commit))
    lines = [f"## [{version}] - {day}", ""]
    for key, title in GROUPS:
        entries = list(dict.fromkeys(buckets[key]))
        if not entries:
            continue
        lines.append(f"### {title}")
        lines.append("")
        lines.extend(f"- {entry}" for entry in entries)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def format_entry(commit: Commit) -> str:
    scope = f"（{commit.scope}）" if commit.scope else ""
    return f"{commit.subject}{scope}"


def prepend_section(version: str, commits: list[Commit]) -> str:
    text = CHANGELOG.read_text(encoding="utf-8")
    section = changelog_section(version, commits, date.today().isoformat())
    match = CHANGELOG_HEADING.search(text)
    if match is None:
        return f"{text.rstrip()}\n\n{section}"
    return f"{text[: match.start()].rstrip()}\n\n{section}\n{text[match.start() :]}"


def bump_files(version: str) -> None:
    pyproject = PYPROJECT.read_text(encoding="utf-8")
    pyproject, count = VERSION_LINE.subn(f'version = "{version}"', pyproject, count=1)
    if count != 1:
        raise SystemExit("无法写入 pyproject.toml 的版本号")
    PYPROJECT.write_text(pyproject, encoding="utf-8")

    package_init = PACKAGE_INIT.read_text(encoding="utf-8")
    package_init, count = INIT_VERSION_LINE.subn(f'__version__ = "{version}"', package_init, count=1)
    if count != 1:
        raise SystemExit("无法写入 novel_engine/__init__.py 的版本号")
    PACKAGE_INIT.write_text(package_init, encoding="utf-8")


def ensure_clean_tree() -> None:
    if git("status", "--porcelain"):
        raise SystemExit("工作区存在未提交的改动，先提交或保存再发布。")


def ensure_branch() -> None:
    branch = git("rev-parse", "--abbrev-ref", "HEAD")
    if branch != RELEASE_BRANCH:
        raise SystemExit(f"发布必须在 {RELEASE_BRANCH} 分支进行，当前在 {branch}。")


def last_tag() -> str | None:
    result = subprocess.run(
        ["git", "describe", "--tags", "--abbrev=0", "--match", "v[0-9]*"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return result.stdout.strip() or None


def collect_commits(tag: str | None) -> list[Commit]:
    revision = f"{tag}..HEAD" if tag else "HEAD"
    output = git("log", "--no-merges", "--pretty=%s", revision)
    if not output:
        return []
    return release_commits([parse_commit(line) for line in output.splitlines() if line.strip()])


def run_checks() -> None:
    for command in (
        ("uv", "run", "ruff", "check", "novel_engine", "tests", "scripts"),
        ("uv", "run", "ruff", "format", "--check", "novel_engine", "tests", "scripts"),
        ("uv", "run", "pytest"),
        ("python", "scripts/check_docs.py"),
    ):
        subprocess.run(command, cwd=ROOT, check=True)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="创建发布提交与标签")
    parser.add_argument("choice", nargs="?", default="auto", choices=["auto", "patch", "minor", "major"])
    parser.add_argument("--dry-run", action="store_true", help="只显示结果，不修改仓库")
    parser.add_argument("--no-push", action="store_true", help="提交并打标签，但不推送")
    parser.add_argument("--skip-checks", action="store_true", help="跳过发布前的检查")
    args = parser.parse_args()

    ensure_branch()
    ensure_clean_tree()
    version = current_version()
    tag = last_tag()
    commits = collect_commits(tag)
    if not commits:
        raise SystemExit(f"自 {tag or '仓库起点'} 以来没有可发布的提交。")
    target = next_version(version, commits, args.choice)

    print(f"当前版本：{version}")
    print(f"上一个标签：{tag or '无'}")
    print(f"提交数量：{len(commits)}")
    print(f"目标版本：{target}")
    print()
    print(changelog_section(target, commits, date.today().isoformat()))

    if args.dry_run:
        return

    if not args.skip_checks:
        run_checks()

    CHANGELOG.write_text(prepend_section(target, commits), encoding="utf-8")
    bump_files(target)
    run("uv", "lock")

    git("add", "CHANGELOG.md", "pyproject.toml", "uv.lock", "novel_engine/__init__.py")
    git("commit", "--no-verify", "-m", f"chore(release): v{target}")
    git("tag", "-a", f"v{target}", "-m", f"发布 {target}")

    if args.no_push:
        print(f"已创建提交与标签 v{target}，尚未推送。")
        return

    git("push", "origin", RELEASE_BRANCH)
    git("push", "origin", f"refs/tags/v{target}")
    git("checkout", MAIN_BRANCH)
    git("merge", "--ff-only", RELEASE_BRANCH)
    git("push", "origin", MAIN_BRANCH)
    git("checkout", RELEASE_BRANCH)
    print(f"已发布 v{target}，主干与集成分支均已同步。")


if __name__ == "__main__":
    main()
