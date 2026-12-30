from __future__ import annotations

from novel_engine.orchestration.engine import Engine


def test_reputation_improves_attitude(engine: Engine) -> None:
    factions = engine._world.factions
    factions.adjust_reputation("dock_union", "lin_mo", 60, "test", feedback=False)
    assert factions.attitude("lin_mo", "lao_zhou") == 30


def test_attitude_enters_dialogue_strength(engine: Engine) -> None:
    base = engine._relations_voice.strength("lin_mo", "lao_zhou")
    engine._world.factions.adjust_reputation("dock_union", "lin_mo", 60, "test", feedback=False)
    assert engine._relations_voice.strength("lin_mo", "lao_zhou") == min(100, base + 30)


def test_conversation_writes_memory(engine: Engine) -> None:
    engine._conversations.render("lin_mo", "lao_zhou", "interrogate", "第三码头")
    memories = engine.blackboard.get("characters.lao_zhou.known.memory", [])
    assert any(item.get("type") == "episodic" and "lin_mo" in item.get("participants", []) for item in memories)
    speaker_memories = engine.blackboard.get("characters.lin_mo.known.memory", [])
    assert any(
        item.get("type") == "episodic" and "lao_zhou" in item.get("participants", []) for item in speaker_memories
    )
