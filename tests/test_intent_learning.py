from __future__ import annotations

from novel_engine.agency.intent_learning import IntentLearner
from novel_engine.agency.intents import IntentModel
from novel_engine.config.schemas import IntentLabelConfig, IntentLearningConfig
from novel_engine.orchestration.engine import Engine


def _learner(engine: Engine) -> IntentLearner:
    engine.bundle.world.intent_learning = IntentLearningConfig(
        enabled=True,
        window=20,
        decay=1.0,
        min_evidence=2,
        labels={"force": IntentLabelConfig(label="被敌意针对", hostile=True, urgency=12)},
    )
    return IntentLearner(engine.bundle, engine.blackboard)


def test_learner_records_evidence(engine: Engine) -> None:
    learner = _learner(engine)
    learner.record("heijiake", ["combat", "investigation"], "force", True, tick=0)
    assert learner.stats("heijiake")["evidence"] == 1


def test_learner_needs_minimum_evidence(engine: Engine) -> None:
    learner = _learner(engine)
    learner.record("heijiake", ["combat"], "force", True, tick=0)
    assert learner.predict("heijiake", "combat") is None


def test_learner_predicts_goal_category(engine: Engine) -> None:
    learner = _learner(engine)
    learner.record("heijiake", ["combat"], "force", True, tick=0)
    learner.record("heijiake", ["combat"], "force", True, tick=1)
    learned = learner.predict("heijiake", "combat")
    assert learned is not None
    assert learned.goal_category == "force"
    assert learned.label == "被敌意针对"
    assert learned.hostile


def test_learner_ignores_unseen_category(engine: Engine) -> None:
    learner = _learner(engine)
    learner.record("heijiake", ["combat"], "force", True, tick=0)
    learner.record("heijiake", ["combat"], "force", True, tick=1)
    assert learner.predict("heijiake", "dialogue") is None


def test_intent_model_merges_learned_intent(engine: Engine) -> None:
    learner = _learner(engine)
    learner.record("heijiake", ["combat"], "force", True, tick=0)
    learner.record("heijiake", ["combat"], "force", True, tick=1)
    model = IntentModel(engine.bundle, engine.blackboard)
    event = {
        "type": "npc_action",
        "source": "heijiake",
        "target": "lin_mo",
        "location": "第三码头",
        "data": {"category": "combat", "target": "lin_mo", "action": "shoot"},
    }
    intents = model.infer("lin_mo", "heijiake", event)
    assert any(item.source == "learned" and item.label == "被敌意针对" for item in intents)
