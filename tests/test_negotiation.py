from __future__ import annotations

from novel_engine.config.schemas import EffectConfig
from novel_engine.core.models import ActionResult
from novel_engine.orchestration.engine import Engine


def _run(engine: Engine, relation: float, flag_field: str, flag: str) -> dict:
    engine._context.relations.set("lin_mo", "lao_zhou", relation, tick=0)
    engine.bundle.actions["interrogate"].completion_effects.append(
        EffectConfig(
            type="negotiate",
            target="lao_zhou",
            threshold=50,
            delta=10,
            **{flag_field: flag},
        )
    )
    action = ActionResult("interrogate", "lin_mo", category="dialogue", target_id="lao_zhou")
    engine._simulation._executor._apply_effects(action, "lin_mo")
    return action


def test_negotiation_succeeds_with_high_relation(engine: Engine) -> None:
    action = _run(engine, 80, "success_flag", "deal_done")
    assert action.metadata["negotiations"][0]["success"]
    assert engine.blackboard.flag("deal_done")


def test_negotiation_fails_with_low_relation(engine: Engine) -> None:
    action = _run(engine, -60, "failure_flag", "deal_refused")
    assert not action.metadata["negotiations"][0]["success"]
    assert engine.blackboard.flag("deal_refused")
