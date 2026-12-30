from __future__ import annotations

from novel_engine.agency.intents import IntentModel
from novel_engine.config.schemas import IntentRuleConfig
from novel_engine.orchestration.engine import Engine

HOSTILE_RULE = IntentRuleConfig(
    id="gunman",
    intent="被盯上",
    categories=["combat"],
    target_self=True,
    hostile=True,
    confidence=0.6,
)

SURVEILLANCE_RULE = IntentRuleConfig(
    id="watcher",
    intent="被跟踪",
    categories=["surveillance"],
    confidence=0.4,
)


def _model(engine: Engine) -> IntentModel:
    engine.bundle.world.intent_rules = [HOSTILE_RULE, SURVEILLANCE_RULE]
    return IntentModel(engine.bundle, engine.blackboard)


def _event(category: str, target: str = "lin_mo") -> dict:
    return {
        "type": "npc_action",
        "source": "heijiake",
        "target": "lin_mo",
        "location": "第三码头",
        "data": {"category": category, "target": target, "action": "shoot"},
    }


def test_intent_infer_matches_category(engine: Engine) -> None:
    model = _model(engine)
    intents = model.infer("lin_mo", "heijiake", _event("combat"))
    assert [item.label for item in intents] == ["被盯上"]
    assert intents[0].hostile
    assert intents[0].fresh


def test_intent_requires_target_self(engine: Engine) -> None:
    model = _model(engine)
    assert model.infer("lao_zhou", "heijiake", _event("combat")) == []


def test_intent_confidence_grows_with_evidence(engine: Engine) -> None:
    model = _model(engine)
    model.infer("lin_mo", "heijiake", _event("combat"))
    second = model.infer("lin_mo", "heijiake", _event("combat"))[0]
    assert second.evidence == 2
    assert second.confidence > 0.6
    assert not second.fresh


def test_intent_top_reads_highest_confidence(engine: Engine) -> None:
    model = _model(engine)
    model.infer("lin_mo", "heijiake", _event("surveillance"))
    model.infer("lin_mo", "heijiake", _event("combat"))
    top = model.top("lin_mo", "heijiake")
    assert top is not None
    assert top.label == "被盯上"


def test_intent_reads_action_tags(engine: Engine) -> None:
    engine.bundle.actions["shoot"].tags.append("gun")
    engine.bundle.world.intent_rules = [
        IntentRuleConfig(id="gun", intent="持枪者", tags=["gun"], confidence=0.5),
    ]
    model = IntentModel(engine.bundle, engine.blackboard)
    assert model.infer("lin_mo", "heijiake", _event("combat"))[0].label == "持枪者"
