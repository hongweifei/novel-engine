from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "novel_engine"

FORBIDDEN = {
    "world": {"agency", "expression", "review", "orchestration"},
    "state": {"world", "agency", "orchestration", "review"},
    "expression": {"world", "agency", "orchestration", "review"},
    "agency": {"world", "orchestration", "review"},
    "decision": {"world", "agency", "orchestration", "review"},
    "narrative": {"agency", "orchestration", "review"},
}


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    result: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            result.add(node.module.split(".", 2)[1] if node.module.startswith("novel_engine.") else "")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("novel_engine."):
                    result.add(alias.name.split(".", 2)[1])
    result.discard("")
    return result


def test_package_dependencies() -> None:
    violations: list[str] = []
    for package, forbidden in FORBIDDEN.items():
        package_root = ROOT / package
        for path in package_root.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            for imported in _imports(path):
                if imported in forbidden:
                    violations.append(f"{path.relative_to(ROOT)} -> {imported}")
    assert not violations, "\n".join(sorted(violations))
