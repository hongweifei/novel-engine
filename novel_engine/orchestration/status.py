"""引擎状态视图：把运行时状态整理成接入层可读的字典。"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from novel_engine.orchestration.engine import Engine


def build_status(engine: Engine) -> dict[str, Any]:
    bundle = engine.bundle
    board = engine.blackboard
    renderer = bundle.llm if bundle else engine.repository.load_llm()
    chapter_no = board.current_chapter() if board else 0
    phase = str(board.get("narrative_phase", "")) if board else ""
    arc = engine.narrative.get_current_arc() if engine.narrative else None
    characters: list[dict[str, Any]] = []
    if board:
        for character_id in board.character_ids():
            character = board.character(character_id)
            current = character.get("current", {})
            persistent = character.get("persistent", {})
            characters.append(
                {
                    "id": character_id,
                    "name": character.get("name", character_id),
                    "role": character.get("role", "npc"),
                    "tier": character.get("tier", 0),
                    "hp": current.get("hp", 0),
                    "location": current.get("location", ""),
                    "items": current.get("items", []),
                    "status_effects": current.get("status_effects", []),
                    "relationships": persistent.get("relationships", {}),
                }
            )
    goals: list[dict[str, Any]] = []
    needs: list[dict[str, Any]] = []
    memories: list[dict[str, Any]] = []
    if board and bundle:
        protagonist = bundle.meta.protagonist
        for config in bundle.character(protagonist).goals:
            goals.append(
                {
                    "id": config.id,
                    "statement": config.statement,
                    "priority": config.priority,
                    "state": board.get(f"characters.{protagonist}.goals.{config.id}.state", "latent"),
                    "urgency": board.get(f"characters.{protagonist}.goals.{config.id}.urgency", 0),
                    "progress": board.get(f"characters.{protagonist}.goals.{config.id}.progress", 0),
                    "target": float((config.completion or {}).get("target", 4)),
                    "taboo": config.taboo,
                }
            )
        for config in bundle.character(protagonist).needs:
            needs.append(
                {
                    "id": config.id,
                    "kind": config.kind,
                    "value": board.get(f"characters.{protagonist}.needs.{config.id}.value", config.value),
                    "threshold": config.threshold,
                }
            )
        for entry in board.get(f"characters.{protagonist}.known.memory", []) or []:
            memories.append(
                {
                    "memory_id": entry.get("memory_id"),
                    "type": entry.get("type"),
                    "content": entry.get("content"),
                    "importance": entry.get("importance"),
                    "triggered_chapter": entry.get("triggered_chapter"),
                }
            )
    return {
        "phase": engine.phase,
        "stack_id": bundle.stack_id if bundle else "",
        "stack_name": bundle.meta.name if bundle else "",
        "style": engine.style,
        "renderer": {
            "mode": renderer.renderer,
            "model": renderer.get_model().model if renderer.renderer == "llm" else "",
            **engine.render_stats.to_dict(),
        },
        "last_error": engine.last_error,
        "project": engine.meta,
        "chapter": {
            "current": chapter_no,
            "total_words": int(board.get("total_words", 0) or 0) if board else 0,
            "phase": phase,
            "phase_name": engine.narrative.phases.get_phase_name(phase) if engine.narrative and phase else "",
            "arc": arc.name if arc else "",
            "arc_phase": engine.narrative.get_arc_phase() if engine.narrative else "",
            "intensity": engine.narrative.get_chapter_intensity() if engine.narrative else 0,
            "target_words": bundle.meta.target_words if bundle else 0,
            "source": bundle.narrative.chapter_source if bundle else "situation",
            "situation": board.get("situation.data", {}) if board else {},
        },
        "sim_tick": board.sim_tick() if board else 0,
        "in_game_time": board.get("in_game_time", {}) if board else {},
        "characters": characters,
        "goals": goals,
        "needs": needs,
        "memories": memories,
        "flags": board.get("flags", {}) if board else {},
        "scene": board.get("scene", {}) if board else {},
        "commitments": (board.get("commitments", []) or [])[-20:] if board else [],
        "world": _world_summary(engine, board, bundle),
        "cognition": _cognition(engine, board, bundle),
        "emotion": board.get("emotion", {}) if board else {},
        "emotion_history": (board.get("emotion_history", []) or [])[-10:] if board else [],
        "authorial_intent": engine.narrative.get_authorial_intent() if engine.narrative else {},
        "scenes": (board.get("scene_history", []) or [])[-5:] if board else [],
        "relations": (board.get("relations", []) or [])[-40:] if board else [],
        "npc_actions": (board.get("npc_action_history", []) or [])[-10:] if board else [],
        "instance": engine.narrative.current_instance() if engine.narrative else None,
        "instance_history": (board.get("instance_history", []) or [])[-10:] if board else [],
        "points": int(board.get("points", 0) or 0) if board else 0,
        "instances_completed": int(board.get("instances_completed", 0) or 0) if board else 0,
        "pov": board.get("pov_history", {}) if board else {},
        "traps": {
            "twists": [key for key in (board.get("flags", {}) or {}) if key.endswith("_triggered")] if board else [],
            "hidden_rules": [key for key in (board.get("flags", {}) or {}) if key.endswith("_discovered")]
            if board
            else [],
            "betrayals": [key for key in (board.get("flags", {}) or {}) if key.endswith("_betrayed")] if board else [],
        },
        "critiques_count": len(engine.critiques),
        "review": _review_summary(engine),
        "interactive": engine.interactive,
        "pending_choices": engine.pending_choices,
        "pending_prompt": board.get("pending_prompt", "") if board else "",
    }


def _world_summary(engine: Engine, board: Any, bundle: Any) -> dict[str, Any]:
    if board is None or bundle is None or engine.world is None:
        return {
            "locations": [],
            "present": [],
            "events": [],
            "rumors": [],
            "neighbors": {},
            "weather": {},
            "factions": [],
            "resources": [],
            "economy": {},
            "occluders": [],
        }
    world = engine.world
    protagonist = bundle.meta.protagonist
    location = board.location(protagonist)
    weather = world.weather
    economy = world.economy
    map_layer = world.map
    return {
        "locations": list(bundle.world.world_map.locations.keys()),
        "present": world.get_present_characters(location),
        "events": (board.get("world_events", []) or [])[-10:],
        "rumors": (board.get("rumors", []) or [])[-10:],
        "neighbors": dict(map_layer.neighbors(location)),
        "weather": {
            "enabled": weather.enabled(),
            "label": weather.label(),
            "media": weather.media(),
            "movement": weather.movement(),
        },
        "factions": [
            {
                "id": faction_id,
                "name": world.factions.name(faction_id) or faction_id,
                "reputation": round(world.factions.reputation(faction_id, protagonist), 2),
                "stance": round(world.factions.stance(faction_id, protagonist), 2),
                "territory": world.factions.territory(faction_id),
                "controls": world.factions.controller(location) == faction_id,
            }
            for faction_id in world.factions.ids()
        ],
        "resources": [
            {
                "id": resource_id,
                "label": world.resources.config(resource_id).label
                if world.resources.config(resource_id)
                else resource_id,
                "value": round(world.resources.get(protagonist, resource_id), 2),
                "initial": world.resources.config(resource_id).initial if world.resources.config(resource_id) else 0.0,
                "critical": resource_id in world.resources.critical(protagonist),
            }
            for resource_id in world.resources.ids()
        ],
        "economy": {
            "enabled": economy.enabled,
            "currency": economy.currency(),
            "prices": [
                {"id": resource_id, "price": round(economy.price(resource_id, location), 2)}
                for resource_id in world.resources.ids()
            ]
            if economy.enabled
            else [],
        },
        "occluders": [
            {
                "id": occluder.occluder_id,
                "label": occluder.label,
                "x": occluder.x,
                "y": occluder.y,
                "length": occluder.length,
                "width": occluder.width,
                "orientation": occluder.orientation,
                "height": occluder.height,
                "openings": len(occluder.openings),
                "drift": occluder.drift is not None,
                "lifetime": occluder.lifetime,
                "age": round(board.sim_tick() - occluder.born, 1),
            }
            for occluder in map_layer.occlusion.all()
        ],
    }


def _cognition(engine: Engine, board: Any, bundle: Any) -> list[dict[str, Any]]:
    if board is None or bundle is None or engine._perception is None or engine.world is None:
        return []
    protagonist = bundle.meta.protagonist
    here = board.location(protagonist)
    result: list[dict[str, Any]] = []
    for character_id in board.character_ids():
        if character_id == protagonist:
            continue
        knowledge = engine._perception.knowledge(protagonist, character_id)
        result.append(
            {
                "id": character_id,
                "name": board.name(character_id),
                "location": board.location(character_id),
                "distance": engine.world.map.distance(here, board.location(character_id)),
                "cover": round(engine._perception.cover(protagonist, character_id), 3),
                "knowledge": knowledge,
            }
        )
    return result


def _review_summary(engine: Engine) -> dict[str, Any]:
    critiques = engine.critiques
    latest = critiques[-1] if critiques else {}
    trend: list[dict[str, Any]] = []
    for item in critiques[-5:]:
        review = item.get("review") or {}
        perspectives = review.get("perspectives") or {}
        trend.append(
            {
                "chapter": item.get("chapter_number"),
                "objective": item.get("objective"),
                "market": (perspectives.get("market") or {}).get("score"),
                "editorial": (perspectives.get("editorial") or {}).get("score"),
                "readers": (perspectives.get("readers") or {}).get("score"),
            }
        )
    review = latest.get("review") or {}
    number = int(latest.get("chapter_number", 0) or 0)
    llm_trend = [{"chapter": item.get("chapter_number"), "llm_stats": item.get("llm_stats")} for item in critiques[-5:]]
    return {
        "latest": latest.get("review"),
        "trend": trend,
        "calibration": latest.get("calibration"),
        "repairs": latest.get("repairs"),
        "budget": latest.get("budget"),
        "ship_ready": bool(review.get("ship_ready")),
        "meets_floor": review.get("meets_floor") or {},
        "floors": {
            "market": float(engine.tuning.market.retention_floor),
            "editorial": float(engine.tuning.market.editorial_floor),
            "readers": float(engine.tuning.market.readers_floor),
        },
        "blocked": dict((engine.meta or {}).get("blocked") or {}),
        "llm_stats": {
            "latest": latest.get("llm_stats"),
            "trend": llm_trend,
        },
        "report": str(engine.store.report_path(number)) if number else "",
    }
