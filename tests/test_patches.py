from __future__ import annotations

from novel_engine.orchestration.patches import DELETED, UNCHANGED, apply_diff, diff, merge


def test_diff_only_changed_paths() -> None:
    base = {"a": {"x": 1, "y": 2}, "b": 3}
    result = {"a": {"x": 9, "y": 2}, "b": 3}
    assert diff(base, result) == {"a": {"x": 9}}


def test_diff_unchanged() -> None:
    assert diff({"a": 1}, {"a": 1}) is UNCHANGED


def test_apply_diff_sets_and_deletes() -> None:
    base = {"a": {"x": 1, "y": 2}}
    patch = {"a": {"x": 9, "y": DELETED}}
    assert apply_diff(base, patch) == {"a": {"x": 9}}


def test_merge_later_wins() -> None:
    base = {"a": {"x": 1}}
    low = diff(base, {"a": {"x": 2}})
    high = diff(base, {"a": {"x": 3}})
    assert merge(base, [low, high])["a"]["x"] == 3


def test_merge_keeps_independent_paths() -> None:
    base = {"a": 1, "b": 1}
    left = diff(base, {"a": 2, "b": 1})
    right = diff(base, {"a": 1, "b": 2})
    assert merge(base, [left, right]) == {"a": 2, "b": 2}
