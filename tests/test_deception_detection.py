from __future__ import annotations

from novel_engine.agency.intents import IntentModel
from novel_engine.config.schemas import DeceptionConfig, IntentRuleConfig
from novel_engine.orchestration.engine import Engine


def test_dissonance_raises_suspicion(engine: Engine) -> None:
    engine.bundle.world.intent_rules = [
        IntentRuleConfig(id="watch", intent="被监视", categories=["surveillance"], confidence=0.5)
    ]
    engine.bundle.world.deception = DeceptionConfig(enabled=True, dissonance=0.5, threshold=0.3)
    model = IntentModel(engine.bundle, engine.blackboard)
    model.infer(
        "lin_mo",
        "heijiake",
        {"data": {"category": "surveillance", "target": "lin_mo", "action": "observe"}},
    )
    model.infer(
        "lin_mo",
        "heijiake",
        {"data": {"category": "combat", "target": "heijiake", "action": "shoot"}},
    )
    assert model.suspicion("lin_mo", "heijiake") >= 0.3


def test_consistent_action_keeps_suspicion_low(engine: Engine) -> None:
    engine.bundle.world.intent_rules = [
        IntentRuleConfig(id="watch", intent="被监视", categories=["surveillance"], confidence=0.5)
    ]
    engine.bundle.world.deception = DeceptionConfig(enabled=True, dissonance=0.5)
    model = IntentModel(engine.bundle, engine.blackboard)
    model.infer(
        "lin_mo",
        "heijiake",
        {"data": {"category": "surveillance", "target": "lin_mo", "action": "observe"}},
    )
    assert model.suspicion("lin_mo", "heijiake") == 0.0


def test_deception_disabled(engine: Engine) -> None:
    engine.bundle.world.intent_rules = [
        IntentRuleConfig(id="watch", intent="被监视", categories=["surveillance"], confidence=0.5)
    ]
    model = IntentModel(engine.bundle, engine.blackboard)
    model.infer(
        "lin_mo",
        "heijiake",
        {"data": {"category": "surveillance", "target": "lin_mo", "action": "observe"}},
    )
    model.infer(
        "lin_mo",
        "heijiake",
        {"data": {"category": "combat", "target": "heijiake", "action": "shoot"}},
    )
    assert model.suspicion("lin_mo", "heijiake") == 0.0
