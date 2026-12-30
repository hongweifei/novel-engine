from __future__ import annotations

from novel_engine.config.schemas import EffectConfig
from novel_engine.core.models import ActionResult
from novel_engine.orchestration.engine import Engine


def _run(engine: Engine, **kwargs) -> dict:
    relation = float(kwargs.pop("relation", 0.0))
    engine._context.relations.set("lin_mo", "lao_zhou", relation, tick=0)
    engine.bundle.actions["interrogate"].completion_effects.append(
        EffectConfig(type="negotiate_rounds", target="lao_zhou", **kwargs)
    )
    action = ActionResult("interrogate", "lin_mo", category="dialogue", target_id="lao_zhou")
    engine._simulation._executor._apply_effects(action, "lin_mo")
    return action.metadata["negotiations"][0]


def test_patience_causes_walkaway(engine: Engine) -> None:
    result = _run(
        engine,
        rounds=5,
        threshold=100,
        concession=0,
        patience=25,
        patience_decay=15,
    )
    assert result["state"]["status"] == "walkaway"
    assert len(result["rounds"]) == 2
    assert result["decisions"][-1] == "exit"


def test_pressure_causes_walkaway(engine: Engine) -> None:
    result = _run(
        engine,
        rounds=5,
        threshold=100,
        concession=0,
        pressure_gain=60,
        walkaway_pressure=90,
        concede_relief=0,
    )
    assert result["state"]["status"] == "walkaway"
    assert len(result["rounds"]) == 2


def test_concession_curve_leads_to_success(engine: Engine) -> None:
    result = _run(
        engine,
        relation=10,
        rounds=3,
        threshold=60,
        concession_curve=[0.6, 0.6, 0.6],
        gain=5,
    )
    assert result["success"]
    assert result["decisions"][-1] == "accept"
    assert result["state"]["concession"] == 1.0


def test_concede_reduces_pressure(engine: Engine) -> None:
    result = _run(
        engine,
        rounds=2,
        threshold=100,
        concession=0,
        pressure_gain=50,
        concede_relief=60,
    )
    assert result["decisions"] == ["concede", "failure"]
    assert result["state"]["pressure"] == 50


def test_state_is_persisted(engine: Engine) -> None:
    _run(engine, rounds=2, threshold=100, concession=0)
    state = engine.blackboard.get("negotiations.lin_mo.lao_zhou")
    assert state["actor"] == "lin_mo"
    assert state["target"] == "lao_zhou"
    assert state["status"] in {"success", "failure", "walkaway"}
