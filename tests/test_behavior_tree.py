from __future__ import annotations

import pytest

from novel_engine.errors import DecisionError
from novel_engine.orchestration.engine import Engine


def test_behavior_tree_respects_taboo(engine: Engine) -> None:
    board = engine.blackboard
    board.set("scene", {"ally_in_danger": True, "has_clue": True, "stranger_present": True, "target": "heijiake"})
    engine._goals.activate("lin_mo", board.scene())
    arbitration = engine._goals.arbitrate("lin_mo")
    actions = engine._behavior.run(
        "lin_mo_bt",
        "lin_mo",
        arbitration.dominant,
        arbitration.constraints,
        max_actions=1,
    )
    assert actions
    assert actions[0].category not in arbitration.forbidden_actions
    assert actions[0].action_id != "shoot"


def test_forced_action_raises_when_forbidden(engine: Engine) -> None:
    board = engine.blackboard
    board.set("scene", {"ally_in_danger": True, "has_clue": True, "stranger_present": True, "target": "heijiake"})
    engine._goals.activate("lin_mo", board.scene())
    arbitration = engine._goals.arbitrate("lin_mo")
    with pytest.raises(DecisionError):
        engine._behavior.run_action("shoot", "lin_mo", arbitration.dominant, arbitration.constraints)


def test_action_target_must_be_present(engine: Engine) -> None:
    engine.blackboard.set("characters.lin_mo.current.location", "第三码头")
    engine.blackboard.set("characters.lao_zhou.current.location", "老周修车铺")
    action = engine.behavior.run_action("interrogate", "lin_mo", None, [])
    assert action.target_id != "lao_zhou"
    assert action.params["target"] != "老周"
