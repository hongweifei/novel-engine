from __future__ import annotations

from novel_engine.agency.reactions import ReactionSystem
from novel_engine.orchestration.engine import Engine


def test_faction_of_reads_config(engine: Engine) -> None:
    assert engine._world.factions.faction_of("lao_zhou") == "dock_union"
    assert engine._world.factions.faction_of("heijiake") == "syndicate"
    assert engine._world.factions.faction_of("lin_mo") == ""


def test_faction_stance_is_symmetric(engine: Engine) -> None:
    factions = engine._world.factions
    assert factions.stance("dock_union", "syndicate") == -70
    assert factions.stance("syndicate", "dock_union") == 70
    assert factions.stance_between("lao_zhou", "heijiake") == -70
    assert factions.stance_between("lao_zhou", "lao_zhou") == 0


def test_faction_territory(engine: Engine) -> None:
    factions = engine._world.factions
    assert factions.territory("dock_union") == ["第三码头", "码头仓库"]
    assert factions.at("废弃仓库") == ["syndicate"]


def test_faction_reputation_clamps(engine: Engine) -> None:
    factions = engine._world.factions
    value = factions.adjust_reputation("dock_union", "lin_mo", -160, "test")
    assert value == -100
    assert factions.reputation("dock_union", "lin_mo") == -100


def test_dialogue_strength_includes_faction(engine: Engine) -> None:
    assert engine._relations_voice.strength("lao_zhou", "heijiake") == -70


def test_reaction_hits_faction_reputation(engine: Engine) -> None:
    board = engine.blackboard
    system = ReactionSystem(
        engine.bundle,
        board,
        engine._goals,
        engine._relations,
        perception=None,
        factions=engine._world.factions,
    )
    board.set(
        "characters.lao_zhou.known.events",
        [
            {
                "type": "npc_action",
                "source": "heijiake",
                "target": "lao_zhou",
                "data": {"category": "combat", "target": "lao_zhou"},
            }
        ],
    )
    system.scan("lao_zhou")
    assert engine._world.factions.reputation("dock_union", "heijiake") == -5
    assert engine._relations.strength("heijiake", "lao_zhou") == -8
