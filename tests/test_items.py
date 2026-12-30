from __future__ import annotations

from novel_engine.core.models import ActionResult
from novel_engine.orchestration.engine import Engine


def test_missing_required_item_rejects_action(engine: Engine) -> None:
    engine.bundle.actions["search_place"].required_items = ["key"]
    engine.blackboard.set("characters.lin_mo.current.items", [])
    action = ActionResult("search_place", "lin_mo", category="investigation")
    engine._simulation._executor._apply_effects(action, "lin_mo")
    assert action.metadata["rejected"] == ["key"]


def test_required_item_allows_action(engine: Engine) -> None:
    engine.bundle.actions["search_place"].required_items = ["key"]
    engine.blackboard.set("characters.lin_mo.current.items", ["key"])
    action = ActionResult("search_place", "lin_mo", category="investigation")
    engine._simulation._executor._apply_effects(action, "lin_mo")
    assert "rejected" not in action.metadata


def test_consumed_item_is_removed(engine: Engine) -> None:
    engine.bundle.actions["search_place"].consumes_items = ["key"]
    engine.blackboard.set("characters.lin_mo.current.items", ["key", "coin"])
    action = ActionResult("search_place", "lin_mo", category="investigation")
    engine._simulation._executor._apply_effects(action, "lin_mo")
    assert engine.blackboard.items("lin_mo") == ["coin"]
