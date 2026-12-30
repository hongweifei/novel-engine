from __future__ import annotations

import json
from pathlib import Path

from novel_engine.config.repository import ConfigRepository
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.project import ProjectStore

GLOBAL = Path(__file__).resolve().parent / "test_content" / "content" / "global"


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _build_pack(root: Path) -> None:
    stacks = root / "stacks"
    genre = root / "genres" / "arc"
    _write(
        stacks / "arc.json",
        {
            "name": "通用测试",
            "config_stack": {
                "layers": [
                    {"name": "global", "path": str(GLOBAL), "required": True},
                    {"name": "genre", "path": "../genres/arc", "required": True},
                ],
                "merge_strategy": {
                    "arrays": "append",
                    "objects": "deep_merge",
                    "scalars": "override",
                },
            },
        },
    )
    _write(
        genre / "meta.json",
        {
            "id": "arc",
            "name": "通用测试",
            "protagonist": "actor",
            "target_words": 300,
            "min_words": 200,
            "max_words": 1000,
        },
    )
    _write(
        genre / "world.json",
        {
            "name": "测试世界",
            "world_map": {
                "locations": {
                    "起点": {"type": "room", "connections": {"终点": 1}},
                    "终点": {"type": "room", "connections": {"起点": 1}},
                }
            },
        },
    )
    _write(
        genre / "characters.json",
        {
            "characters": [
                {
                    "id": "actor",
                    "name": "行者",
                    "role": "protagonist",
                    "tier": 1,
                    "current": {"hp": 100, "location": "起点", "items": []},
                    "behavior_tree_id": "actor_bt",
                    "goals": [
                        {
                            "id": "goal",
                            "statement": "向前走",
                            "activation": {"base_urgency": 50},
                            "scene_goals": ["查看周围"],
                            "plan_steps": [{"goal": "查看周围", "action": "look"}],
                        }
                    ],
                }
            ]
        },
    )
    _write(
        genre / "actions.json",
        {
            "action_profiles": {
                "look": {
                    "label": "查看",
                    "category": "investigation",
                    "default_template_pool": "look",
                },
                "walk": {
                    "label": "移动",
                    "category": "movement",
                    "default_template_pool": "walk",
                    "completion_effects": [{"type": "move_character", "target": "self", "to": "终点"}],
                },
            }
        },
    )
    _write(
        genre / "behavior_trees.json",
        {
            "trees": [
                {
                    "id": "actor_bt",
                    "goal_bindings": {"goal": "root"},
                    "default_root": "root",
                    "roots": {
                        "root": {
                            "type": "WeightedRandom",
                            "children": [
                                {"type": "Action", "action_id": "look", "weight": 2},
                                {"type": "Action", "action_id": "walk", "weight": 1},
                            ],
                        }
                    },
                }
            ]
        },
    )
    _write(
        genre / "style_profiles.json",
        {
            "styles": {
                "plain": {
                    "description": "平实",
                    "sentence": {"max_length": 20, "llm_max_length": 40},
                    "lexicon": {},
                    "imagery": {"domain": "default", "density": 0.1},
                    "punctuation": {},
                    "weaver": {},
                    "samples": [],
                }
            }
        },
    )
    _write(
        genre / "narrative.json",
        {
            "scene_settings": {
                "max_scenes": 1,
                "max_actions": 10,
                "max_chapter_actions": 20,
                "clues_per_scene": 1,
            },
            "scene_text": {
                "frame_template": "{location}。",
                "category_labels": {},
            },
        },
    )
    _write(
        genre / "templates" / "look.json",
        {
            "look_1": {
                "template_id": "look_1",
                "category": "action",
                "template": "{char}查看{place}。",
                "variables": {
                    "char": {"source": "action.params.char", "required": True},
                    "place": {
                        "source": "blackboard.current_character.current.location",
                        "required": True,
                    },
                },
                "conditions": [],
                "weight": 1.0,
                "cooldown_turns": 1,
            }
        },
    )
    _write(
        genre / "templates" / "walk.json",
        {
            "walk_1": {
                "template_id": "walk_1",
                "category": "action",
                "template": "{char}离开{place}，前往{destination}。",
                "variables": {
                    "char": {"source": "action.params.char", "required": True},
                    "place": {
                        "source": "blackboard.current_character.current.location",
                        "required": True,
                    },
                    "destination": {"source": "action.params.destination", "required": True},
                },
                "conditions": [],
                "weight": 1.0,
                "cooldown_turns": 1,
            }
        },
    )


def test_arbitrary_pack_generates(tmp_path: Path) -> None:
    pack = tmp_path / "pack"
    _build_pack(pack)
    engine = Engine(
        ConfigRepository(stacks_root=pack / "stacks"),
        ProjectStore(tmp_path / "projects"),
    )
    engine.start("arc", new_book=True)
    engine.bundle.llm.renderer = "template"
    engine.bundle.tuning.editorial.enabled = False
    engine.bundle.tuning.readers.enabled = False
    engine._build_systems()
    chapter = engine.generate_chapter()
    assert chapter is not None
    assert chapter.word_count > 10
    assert chapter.actions
