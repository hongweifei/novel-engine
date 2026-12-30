"""仓库级约束：包说明、调试输出、未完成标记、裸捕获、模块体积与类型标记。"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "novel_engine"
MODULE_SIZE_LIMIT = 1200
TODO_MARKER = re.compile(r"\b(TODO|FIXME|XXX|HACK)\b")
BARE_EXCEPT = re.compile(r"except\s*:")


def _sources() -> list[Path]:
    return [path for path in PACKAGE.rglob("*.py") if "__pycache__" not in path.parts]


def test_every_package_has_docstring() -> None:
    missing = [
        str(path.relative_to(ROOT))
        for path in PACKAGE.rglob("__init__.py")
        if "__pycache__" not in path.parts and not path.read_text(encoding="utf-8").lstrip().startswith('"""')
    ]
    assert not missing, missing


def test_no_debug_prints_outside_cli() -> None:
    offenders = [
        str(path.relative_to(ROOT))
        for path in _sources()
        if path.name != "cli.py" and "print(" in path.read_text(encoding="utf-8")
    ]
    assert not offenders, offenders


def test_no_unfinished_markers() -> None:
    offenders = [
        str(path.relative_to(ROOT)) for path in _sources() if TODO_MARKER.search(path.read_text(encoding="utf-8"))
    ]
    assert not offenders, offenders


def test_no_bare_except() -> None:
    offenders = [
        str(path.relative_to(ROOT)) for path in _sources() if BARE_EXCEPT.search(path.read_text(encoding="utf-8"))
    ]
    assert not offenders, offenders


def test_module_size_budget() -> None:
    oversized = {
        str(path.relative_to(ROOT)): len(path.read_text(encoding="utf-8").splitlines())
        for path in _sources()
        if len(path.read_text(encoding="utf-8").splitlines()) > MODULE_SIZE_LIMIT
    }
    assert not oversized, oversized


def test_typed_marker_present() -> None:
    assert (PACKAGE / "py.typed").exists()
