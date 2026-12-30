from __future__ import annotations

from novel_engine.config.schemas import EffectConfig
from novel_engine.core.models import ActionResult
from novel_engine.orchestration.engine import Engine


def test_plant_belief_effect_changes_target_belief(engine: Engine) -> None:
    engine.bundle.actions["investigate"].completion_effects.append(
        EffectConfig(
            type="plant_belief",
            target="heijiake",
            key="location:lao_zhou",
            value="废弃仓库",
            confidence=0.9,
        )
    )
    action = ActionResult(action_id="investigate", character_id="lin_mo", category="investigation")
    engine._simulation._executor._apply_effects(action, "lin_mo")
    belief = engine._context.beliefs.query("heijiake", "location:lao_zhou")
    assert belief is not None
    assert belief.value == "废弃仓库"
    assert belief.source == "lin_mo"
