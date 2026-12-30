from __future__ import annotations

import threading
import time

from novel_engine.config.schemas import WorldMapLocation
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.models import ActionResult, WorldEvent
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.resolver import PlannedTurn


def _turn(character_id: str) -> PlannedTurn:
    return PlannedTurn(
        character_id=character_id,
        priority=1,
        action=ActionResult("act", character_id, category="action"),
        plan=None,
        arbitration=None,
        scene={},
    )


def test_map_location_view_is_cached(engine: Engine) -> None:
    first = engine._world.map._location("第三码头")
    second = engine._world.map._location("第三码头")
    assert first is second


def test_map_reload_invalidates_view_cache(engine: Engine) -> None:
    assert engine._world.map._location("第三码头") is not None
    engine._world.map.reload()
    assert engine._world.map._views == {}


def test_event_pending_view_is_cached(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine._world.broadcast(
        WorldEvent(
            event_id="cached",
            type="npc_action",
            source="a",
            location="第三码头",
            tick=0,
            content="x",
        )
    )
    first = engine._world.events.pending
    second = engine._world.events.pending
    assert first is second


def test_event_pending_cache_invalidates_on_save(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    assert engine._world.events.pending == []
    engine._world.broadcast(
        WorldEvent(
            event_id="fresh",
            type="npc_action",
            source="a",
            location="第三码头",
            tick=0,
            content="x",
        )
    )
    assert any(event.event_id == "fresh" for _, _, event in engine._world.events.pending)


def test_reload_clears_pending_cache(engine: Engine) -> None:
    engine.blackboard.set("characters.lao_zhou.current.location", "第三码头")
    engine._world.broadcast(
        WorldEvent(
            event_id="cached",
            type="npc_action",
            source="a",
            location="第三码头",
            tick=0,
            content="x",
        )
    )
    first = engine._world.events.pending
    engine._world.events.reload()
    second = engine._world.events.pending
    assert first == second
    assert first is not second


def test_isolation_invalidates_map_views(engine: Engine) -> None:
    engine._world.map._views["stale"] = WorldMapLocation(type="town")

    def writer(engine: Engine, turn: PlannedTurn) -> None:
        engine.blackboard.set(f"flags.{turn.character_id}", True)

    engine._simulation._apply_npc = lambda turn, protagonist: writer(engine, turn) or True
    engine._simulation._apply_group([_turn("a"), _turn("b")], "lin_mo")
    assert "stale" not in engine._world.map._views


def test_map_cache_invalidates_on_instance_overlay_change(engine: Engine) -> None:
    engine._world.map._location("第三码头")
    assert engine._world.map._views
    engine.blackboard.set("instance.locations", {"第三码头": {"type": "town"}})
    assert engine._world.map._views == {}


def test_event_cache_invalidates_on_version_change(engine: Engine) -> None:
    engine._world.events.pending
    assert engine._world.events._pending_cache is not None
    engine.blackboard.set("events.pending_version", 1)
    assert engine._world.events._pending_cache is None


def test_replace_notifies_path_watchers() -> None:
    board = Blackboard({"flag": 1})
    seen: list[object] = []
    board.watch("flag", seen.append)
    board.replace({"flag": 2})
    assert seen == [2]


def test_config_revision_invalidates_factions(engine: Engine) -> None:
    engine.bundle.world.factions[0].name = "新码头帮"
    engine.blackboard.set("config.revision", 1)
    assert engine._world.factions.name("dock_union") == "新码头帮"


def test_config_revision_invalidates_map_views(engine: Engine) -> None:
    engine._world.map._views["stale"] = WorldMapLocation(type="town")
    engine.blackboard.set("config.revision", 1)
    assert engine._world.map._views == {}


def test_config_revision_invalidates_pending_cache(engine: Engine) -> None:
    engine._world.events.pending
    assert engine._world.events._pending_cache is not None
    engine.blackboard.set("config.revision", 1)
    assert engine._world.events._pending_cache is None


def test_relations_watch_external_replace(engine: Engine) -> None:
    engine._context.relations.set("a", "b", 10)
    engine.blackboard.replace({"relations": [{"source": "c", "target": "d", "strength": 20}]})
    assert engine._context.relations.strength("c", "d") == 20


def test_watch_handle_removes_watcher() -> None:
    board = Blackboard({"flag": 1})
    seen: list[object] = []
    handle = board.watch("flag", seen.append)
    board.set("flag", 2)
    assert seen == [2]
    handle()
    board.set("flag", 3)
    assert seen == [2]


def test_watch_handle_is_idempotent() -> None:
    board = Blackboard({"flag": 1})
    handle = board.watch("flag", lambda value: None)
    handle()
    handle()
    assert board.listener_count("flag") == 0


def test_rebuild_does_not_accumulate_listeners(engine: Engine) -> None:
    before = engine.blackboard.listener_count()
    for _ in range(3):
        engine._build_systems()
    assert engine.blackboard.listener_count() == before


def test_watch_priority_runs_high_first() -> None:
    board = Blackboard()
    seen: list[str] = []
    board.watch("flag", lambda value: seen.append("low"), priority=0)
    board.watch("flag", lambda value: seen.append("high"), priority=10)
    board.set("flag", 1)
    assert seen == ["high", "low"]


def test_same_priority_keeps_registration_order() -> None:
    board = Blackboard()
    seen: list[str] = []
    board.watch("flag", lambda value: seen.append("first"), priority=5)
    board.watch("flag", lambda value: seen.append("second"), priority=5)
    board.set("flag", 1)
    assert seen == ["first", "second"]


def test_watch_all_priority() -> None:
    board = Blackboard()
    seen: list[str] = []
    board.watch_all(lambda value: seen.append("low"), priority=0)
    board.watch_all(lambda value: seen.append("high"), priority=10)
    board.set("flag", 1)
    assert seen == ["high", "low"]


def test_listener_stats_start_at_zero() -> None:
    board = Blackboard()
    assert board.listener_stats() == {"timeouts": 0, "forced": 0, "skipped": 0, "errors": 0}


def test_listener_timeout_recorded() -> None:
    board = Blackboard()
    board.set_listener_budget(timeout=0.000001, disable_after=0)
    board.watch("flag", lambda value: None)
    board.set("flag", 1)
    assert board.listener_stats()["timeouts"] == 1


def test_listener_disabled_after_timeouts() -> None:
    board = Blackboard()
    board.set_listener_budget(timeout=0.000001, disable_after=1)
    seen: list[object] = []
    board.watch("flag", seen.append)
    board.set("flag", 1)
    board.set("flag", 2)
    assert seen == [1]
    assert board.listener_stats()["skipped"] == 1


def test_listener_budget_skips_remaining() -> None:
    board = Blackboard()
    board.set_listener_budget(budget=0.001)
    seen: list[str] = []

    def slow(value: object) -> None:
        time.sleep(0.005)
        seen.append("first")

    board.watch("flag", slow, priority=10)
    board.watch("flag", lambda value: seen.append("second"), priority=0)
    board.set("flag", 1)
    assert seen == ["first"]
    assert board.listener_stats()["skipped"] == 1


def test_listener_error_recorded() -> None:
    board = Blackboard()
    seen: list[object] = []

    def broken(value: object) -> None:
        raise RuntimeError("broken")

    board.watch("flag", broken, priority=10)
    board.watch("flag", seen.append, priority=0)
    board.set("flag", 1)
    assert board.listener_stats()["errors"] == 1
    assert seen == [1]


def test_forced_timeout_recorded() -> None:
    board = Blackboard()
    board.set_listener_budget(timeout=0.001)
    board.watch("flag", lambda value: time.sleep(0.08), force=True)
    started = time.perf_counter()
    board.set("flag", 1)
    elapsed = time.perf_counter() - started
    assert elapsed < 0.06
    stats = board.listener_stats()
    assert stats["forced"] == 1
    assert stats["timeouts"] == 1


def test_forced_timeout_does_not_block_next_listener() -> None:
    board = Blackboard()
    board.set_listener_budget(timeout=0.001)
    seen: list[object] = []
    board.watch("flag", lambda value: time.sleep(0.08), priority=10, force=True)
    board.watch("flag", seen.append, priority=0)
    board.set("flag", 1)
    assert seen == [1]


def test_inline_listener_not_forced() -> None:
    board = Blackboard()
    board.set_listener_budget(timeout=0.001)
    seen: list[object] = []
    board.watch("flag", seen.append)
    board.set("flag", 1)
    assert board.listener_stats()["forced"] == 0


def test_thread_safe_writes_with_listeners() -> None:
    board = Blackboard()
    board.set_listener_budget(timeout=0.05)
    seen: list[object] = []
    board.watch("flag", seen.append, force=True)
    threads = [threading.Thread(target=lambda value=value: board.set("flag", value)) for value in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(seen) == 20
