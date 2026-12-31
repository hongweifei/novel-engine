"""发布脚本的版本计算与变更日志分组。"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from scripts import release
from scripts.release_notes import section as release_section

ROOT = Path(__file__).resolve().parents[1]


def make(subject: str) -> release.Commit:
    return release.parse_commit(subject)


def test_parse_commit_reads_type_scope_and_breaking_flag() -> None:
    commit = make("feat(世界)!: 增加天气透过率")
    assert commit.type == "feat"
    assert commit.scope == "世界"
    assert commit.breaking is True
    assert commit.subject == "增加天气透过率"


def test_parse_commit_keeps_unknown_subjects() -> None:
    commit = make("随手改了一点")
    assert commit.type == "other"
    assert commit.breaking is False


def test_next_version_follows_commit_types() -> None:
    assert release.next_version("0.1.52", [make("fix: 修正偏移")], "auto") == "0.1.53"
    assert release.next_version("0.1.52", [make("feat: 增加目录")], "auto") == "0.2.0"
    assert release.next_version("0.1.52", [make("docs: 补充说明")], "auto") == "0.1.53"


def test_next_version_treats_breaking_change_as_minor_before_one() -> None:
    commits = [make("feat!: 重写装配接口")]
    assert release.next_version("0.1.52", commits, "auto") == "0.2.0"
    assert release.next_version("1.4.2", commits, "auto") == "2.0.0"


def test_next_version_honours_explicit_choice() -> None:
    commits = [make("feat: 增加目录")]
    assert release.next_version("0.1.52", commits, "patch") == "0.1.53"
    assert release.next_version("0.1.52", commits, "minor") == "0.2.0"
    assert release.next_version("0.1.52", commits, "major") == "1.0.0"


def test_changelog_section_groups_entries_and_skips_duplicates() -> None:
    commits = [
        make("feat(目录): 支持搜索"),
        make("feat(目录): 支持搜索"),
        make("fix: 修正滚动位置"),
        make("refactor: 收敛模块体积"),
        make("docs: 补充发布流程"),
        make("test: 覆盖发布脚本"),
        make("feat!: 调整接口"),
    ]
    section = release.changelog_section("0.2.0", commits, "2026-12-31")

    assert section.startswith("## [0.2.0] - 2026-12-31")
    assert "### 破坏性变更" in section
    assert "### 新增" in section
    assert "### 修复" in section
    assert "### 变更" in section
    assert "### 文档" in section
    assert "### 工程与测试" in section
    assert section.count("- 支持搜索（目录）") == 1
    assert "- 调整接口" in section


def test_release_commits_are_excluded() -> None:
    commits = [make("chore(release): v0.1.53"), make("fix: 修正偏移")]
    assert [commit.subject for commit in release.release_commits(commits)] == ["修正偏移"]


def test_release_notes_section_reads_changelog() -> None:
    assert release_section("0.1.52").startswith("## [0.1.52] - 2026-12-31")


def test_release_notes_reject_missing_version() -> None:
    try:
        release_section("0.0.0")
    except SystemExit as error:
        assert "0.0.0" in str(error)
    else:
        raise AssertionError("缺少版本时应当退出")


def test_version_numbers_are_consistent() -> None:
    result = subprocess.run(
        [sys.executable, "scripts/check_release.py", "--tag", ""],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, result.stdout + result.stderr
