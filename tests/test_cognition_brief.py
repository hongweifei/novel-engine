from __future__ import annotations

from novel_engine.expression.brief import SceneBrief
from novel_engine.orchestration.engine import Engine


def test_brief_includes_cognition(engine: Engine) -> None:
    engine.blackboard.set("characters.lin_mo.current.location", "第三码头")
    engine.blackboard.set("characters.lin_mo.current.faction", "dock_union")
    engine._simulation._beliefs.hold("lin_mo", "location:heijiake", "废弃仓库", 0.8, source="test")
    lines = engine._runner._briefing.cognition_lines("lin_mo")
    assert any("码头帮" in line for line in lines)
    assert any("location:heijiake" in line for line in lines)


def test_brief_prompt_contains_cognition() -> None:
    brief = SceneBrief(cognition=["阵营：码头帮", "location:heijiake = 废弃仓库"])
    prompt = brief.prompt_block()
    assert "角色认知" in prompt
    assert "码头帮" in prompt


def test_absorb_rumors_creates_belief(engine: Engine) -> None:
    engine.blackboard.set("characters.lin_mo.current.location", "第三码头")
    engine._world.rumors.add_rumor("码头今夜有货", {"location": "第三码头", "tick": 0}, reliability=0.8)
    engine._simulation.absorb_rumors("lin_mo")
    values = [belief.value for belief in engine._simulation._beliefs.all("lin_mo")]
    assert "码头今夜有货" in values
