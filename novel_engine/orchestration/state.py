"""初始黑板状态：把配置包编译成第一轮生成所需的状态。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.repository import ConfigBundle


def build_initial_state(bundle: ConfigBundle) -> dict[str, Any]:
    characters: dict[str, Any] = {}
    for character in bundle.characters.values():
        characters[character.id] = {
            "name": character.name,
            "role": character.role,
            "tier": character.tier,
            "persistent": character.persistent,
            "current": character.current,
            "known": character.known,
            "goals": {
                goal.id: {
                    "state": "latent",
                    "urgency": 0.0,
                    "last_dominant_chapter": -999,
                    "completed_at": None,
                }
                for goal in character.goals
            },
            "needs": {need.id: {"value": need.value} for need in character.needs},
        }
    first_phase = bundle.meta.phases[0].id if bundle.meta.phases else "setup"
    start_tick = bundle.world.time.start_tick
    return {
        "current_chapter": 0,
        "total_words": 0,
        "sim_tick": start_tick,
        "in_game_time": {
            "day": 1,
            "period": bundle.world.time.periods[0],
            "tick": start_tick,
            "hour": start_tick % 24,
            "phase": "夜",
        },
        "narrative_phase": first_phase,
        "flags": dict(bundle.meta.initial_flags),
        "scene": dict(bundle.meta.initial_scene),
        "characters": characters,
        "action_history": [],
        "evaluation_history": [],
        "world_events": [],
        "rumors": [],
        "foreshadowing_registry": [item.model_dump() for item in bundle.foreshadowing.values()],
        "current_arc": next(iter(bundle.arcs), ""),
        "weight_adjustments": [],
        "narrative_guidance": [],
        "emotion_history": [],
        "pov_history": {},
        "scene_history": [],
        "render_variants": [],
        "motif_history": {},
        "instance_history": [],
        "instance": None,
        "points": 0,
        "instances_completed": 0,
    }
