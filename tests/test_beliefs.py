from __future__ import annotations

from novel_engine.decision.beliefs import BeliefSet
from novel_engine.orchestration.engine import Engine


def test_belief_hold_and_query(engine: Engine) -> None:
    beliefs = BeliefSet(engine.blackboard)
    beliefs.hold("lin_mo", "location:heijiake", "废弃仓库", 1.0, source="lin_mo")
    assert beliefs.value("lin_mo", "location:heijiake") == "废弃仓库"
    assert beliefs.confidence("lin_mo", "location:heijiake") == 1.0


def test_belief_higher_confidence_wins(engine: Engine) -> None:
    beliefs = BeliefSet(engine.blackboard)
    beliefs.hold("lin_mo", "location:heijiake", "废弃仓库", 0.5, source="rumor")
    beliefs.hold("lin_mo", "location:heijiake", "警局", 0.9, source="witness")
    belief = beliefs.query("lin_mo", "location:heijiake")
    assert belief is not None
    assert belief.value == "警局"
    assert belief.contested


def test_belief_lower_confidence_does_not_overwrite(engine: Engine) -> None:
    beliefs = BeliefSet(engine.blackboard)
    beliefs.hold("lin_mo", "location:heijiake", "废弃仓库", 0.9, source="witness")
    beliefs.hold("lin_mo", "location:heijiake", "警局", 0.4, source="rumor")
    belief = beliefs.query("lin_mo", "location:heijiake")
    assert belief is not None
    assert belief.value == "废弃仓库"
    assert belief.contested
    assert belief.confidence < 0.9


def test_belief_expiry(engine: Engine) -> None:
    beliefs = BeliefSet(engine.blackboard)
    beliefs.hold("lin_mo", "location:heijiake", "废弃仓库", 1.0, tick=0, expires_tick=5)
    assert beliefs.value("lin_mo", "location:heijiake", tick=4) == "废弃仓库"
    assert beliefs.value("lin_mo", "location:heijiake", tick=5) is None


def test_belief_forget(engine: Engine) -> None:
    beliefs = BeliefSet(engine.blackboard)
    beliefs.hold("lin_mo", "location:heijiake", "废弃仓库", 1.0)
    beliefs.forget("lin_mo", "location:heijiake")
    assert beliefs.value("lin_mo", "location:heijiake") is None


def test_planner_uses_believed_location(engine: Engine) -> None:
    board = engine.blackboard
    planner = engine._simulation._planner
    board.set("characters.lin_mo.current.location", "第三码头")
    board.set("characters.heijiake.current.location", "老周修车铺")
    engine._relations.set("lin_mo", "heijiake", 90, tick=0)
    beliefs = engine._simulation._beliefs
    beliefs.forget("lin_mo", "location:heijiake")
    assert planner._destination("lin_mo", "第三码头", "goal") == "老周修车铺"
    beliefs.hold("lin_mo", "location:heijiake", "废弃仓库", 1.0, source="lin_mo")
    assert planner._destination("lin_mo", "第三码头", "goal") == "废弃仓库"
