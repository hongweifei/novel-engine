from __future__ import annotations

from novel_engine.config.schemas import EffectConfig
from novel_engine.core.models import ActionResult
from novel_engine.orchestration.engine import Engine


def _run(engine: Engine, relation: float, **kwargs) -> ActionResult:
    engine._context.relations.set("lin_mo", "lao_zhou", relation, tick=0)
    engine.bundle.actions["interrogate"].completion_effects.append(
        EffectConfig(type="negotiate_rounds", target="lao_zhou", **kwargs)
    )
    action = ActionResult("interrogate", "lin_mo", category="dialogue", target_id="lao_zhou")
    engine._simulation._executor._apply_effects(action, "lin_mo")
    return action


def test_high_relation_accepts_in_first_round(engine: Engine) -> None:
    action = _run(
        engine,
        100,
        rounds=3,
        threshold=50,
        concession=0.15,
        delta=10,
        success_flag="deal_done",
    )
    negotiation = action.metadata["negotiations"][0]
    assert negotiation["success"]
    assert len(negotiation["rounds"]) == 1
    assert engine.blackboard.flag("deal_done")


def test_low_relation_rejects_all_rounds(engine: Engine) -> None:
    action = _run(
        engine,
        -60,
        rounds=3,
        threshold=50,
        concession=0.15,
        delta=10,
        failure_flag="deal_refused",
    )
    negotiation = action.metadata["negotiations"][0]
    assert not negotiation["success"]
    assert len(negotiation["rounds"]) == 3
    assert engine.blackboard.flag("deal_refused")


def test_resource_adds_leverage(engine: Engine) -> None:
    engine.blackboard.set("characters.lin_mo.persistent.resources", {"credits": 100})
    action = _run(
        engine,
        0,
        rounds=3,
        threshold=50,
        concession=0.0,
        delta=5,
        key="credits",
        leverage=1.0,
    )
    assert action.metadata["negotiations"][0]["success"]
