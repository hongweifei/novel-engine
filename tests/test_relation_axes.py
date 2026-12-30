from __future__ import annotations

from novel_engine.config.schemas import EffectConfig
from novel_engine.core.models import ActionResult
from novel_engine.orchestration.engine import Engine


def _configure_axes(engine: Engine) -> None:
    from novel_engine.config.schemas import RelationAxisConfig

    engine.bundle.world.relation_axes = [
        RelationAxisConfig(id="fear", label="畏惧", tone="压着，句子短", topics=["眼前这一招"], avoid=["求"]),
    ]


def test_adjust_axis_updates_edge(engine: Engine) -> None:
    _configure_axes(engine)
    relations = engine._context.relations
    relations.adjust_axis("lin_mo", "heijiake", "fear", 60, tick=0, reason="test")
    assert relations.axis("lin_mo", "heijiake", "fear") == 60
    assert relations.dominant_axis("lin_mo", "heijiake") == "fear"


def test_change_relationship_effect_targets_axis(engine: Engine) -> None:
    _configure_axes(engine)
    engine.bundle.actions["investigate"].completion_effects.append(
        EffectConfig(type="change_relationship", target="heijiake", axis="fear", delta=-45)
    )
    action = ActionResult(action_id="investigate", character_id="lin_mo", category="investigation")
    engine._simulation._executor._apply_effects(action, "lin_mo")
    assert engine._context.relations.axis("lin_mo", "heijiake", "fear") == -45


def test_dominant_axis_drives_voice(engine: Engine) -> None:
    _configure_axes(engine)
    engine._context.relations.adjust_axis("lin_mo", "heijiake", "fear", 80, tick=0)
    voices = engine._relations_voice.profiles("lin_mo", ["heijiake"])
    assert any(voice.tone == "压着，句子短" for voice in voices)
