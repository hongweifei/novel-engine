from __future__ import annotations

from novel_engine.orchestration.engine import Engine


def test_memory_match_and_cooldown(engine: Engine) -> None:
    scene = {
        "location": "老周修车铺",
        "location_type": "workshop",
        "text": "修车铺里很安静",
        "participants": ["老周"],
        "present_count": 2,
        "character_state": [],
        "action_category": "investigation",
    }
    hits = engine._memory.match("lin_mo", scene)
    assert any(hit.entry.memory_id == "mem_partner_death" for hit in hits)
    engine._memory.recall("lin_mo", "mem_partner_death")
    hits_again = engine._memory.match("lin_mo", scene)
    assert not any(hit.entry.memory_id == "mem_partner_death" for hit in hits_again)


def test_memory_decay_to_summary(engine: Engine) -> None:
    board = engine.blackboard
    entries = board.get("characters.lin_mo.known.memory")
    for entry in entries:
        if entry["memory_id"] == "mem_money":
            entry["importance"] = 30
    board.set("characters.lin_mo.known.memory", entries)
    engine._memory.decay("lin_mo", 24 * 40)
    entry = engine._memory.get_memory("lin_mo", "mem_money")
    assert entry is not None
    assert entry.get("summary")


def test_memory_share(engine: Engine) -> None:
    memory_id = engine._memory.share("lin_mo", "lao_zhou", "mem_money", 0.8)
    entry = engine._memory.get_memory("lao_zhou", memory_id)
    assert entry is not None
    assert entry["type"] == "hearsay"
