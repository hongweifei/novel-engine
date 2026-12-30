"""本地配置生成器：把一句题材描述编译成可运行的配置包骨架。"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from novel_engine.errors import ConfigError

_SPLIT = re.compile(r"[，。！？、\s,.\!?;；:：\"“”‘’（）()【】\[\]和与及以及结合融合混合]+")
_STOPWORDS = {
    "世界",
    "故事",
    "一个",
    "结合",
    "风格",
    "小说",
    "题材",
    "背景",
    "关于",
    "以及",
    "的",
    "了",
    "在",
    "是",
    "我",
    "想",
    "要",
    "写",
    "生成",
}


class ConfigGenerator:
    def generate(self, description: str) -> dict[str, Any]:
        description = description.strip()
        if len(description) < 4:
            raise ConfigError("题材描述太短，至少写清两个意象")
        keywords = self._keywords(description)
        stack_id = "custom_" + hashlib.sha1(description.encode("utf-8")).hexdigest()[:10]
        name = " · ".join(keywords[:2]) if len(keywords) > 1 else f"{keywords[0]}纪"
        locations = [f"{keywords[0]}旧港", f"{keywords[1] if len(keywords) > 1 else keywords[0]}长街", "无灯渡口"]
        files: dict[str, Any] = {
            "meta.json": {
                "id": stack_id,
                "name": name,
                "tagline": description[:60],
                "description": description[:180],
                "protagonist": "hero",
                "target_words": 1000,
                "min_words": 800,
                "max_words": 1500,
                "seed": int(hashlib.sha1(description.encode("utf-8")).hexdigest()[:8], 16),
                "phases": [
                    {"id": "setup", "name": "铺垫期", "description": "把人物、地点和第一条线索摆上桌面。"},
                    {"id": "development", "name": "发展期", "description": "旧识与旧债同时出现。"},
                    {"id": "climax", "name": "高潮期", "description": "所有信息汇到同一处。"},
                    {"id": "resolution", "name": "结局", "description": "冲突结束，代价留下。"},
                ],
                "phase_transitions": [
                    {
                        "from": "setup",
                        "to": "development",
                        "condition": {"all": [{"path": "current_chapter", "op": ">=", "value": 3}]},
                        "priority": 10,
                    },
                    {
                        "from": "development",
                        "to": "climax",
                        "condition": {"all": [{"path": "current_chapter", "op": ">=", "value": 6}]},
                        "priority": 10,
                    },
                    {
                        "from": "climax",
                        "to": "resolution",
                        "condition": {"all": [{"path": "flags.story_resolved", "op": "==", "value": True}]},
                        "priority": 10,
                    },
                ],
                "chapter_modes": {"mode": "single", "min_pov_paragraphs": 3, "pov_switch_marker": "***"},
                "cover_glyph": keywords[0][0],
                "palette": ["#10141a", "#b23a2f", "#c9a25e"],
                "initial_flags": {"story_resolved": False},
                "initial_scene": {
                    "has_clue": True,
                    "ally_in_danger": True,
                    "stranger_present": True,
                    "tension": 0.8,
                    "target": "rival",
                },
            },
            "world.json": {
                "name": f"{keywords[0]}境",
                "tagline": f"一个由「{'、'.join(keywords)}」拼起来的世界。",
                "power_system": {"type": "none", "config": {}},
                "world_map": {
                    "locations": {
                        locations[0]: {"type": "workshop", "connections": {locations[1]: 2, locations[2]: 3}},
                        locations[1]: {"type": "town", "connections": {locations[0]: 2, locations[2]: 2}},
                        locations[2]: {"type": "dock", "connections": {locations[0]: 3, locations[1]: 2}},
                    }
                },
                "time": {
                    "start_tick": 2,
                    "periods": [
                        "子时",
                        "丑时",
                        "寅时",
                        "卯时",
                        "辰时",
                        "巳时",
                        "午时",
                        "未时",
                        "申时",
                        "酉时",
                        "戌时",
                        "亥时",
                    ],
                    "ticks_per_period": 2,
                },
                "npc_schedules": {},
                "rumor_settings": {
                    "base_mutation_rate": 0.15,
                    "reliability_decay": [1.0, 0.9, 0.8, 0.6, 0.4, 0.2],
                    "spread_probabilities": {"workshop": 0.3, "town": 0.6, "dock": 0.2},
                },
                "event_settings": {"adjacent_delay_ticks": 1, "same_location_delay_ticks": 0},
            },
            "characters.json": {
                "characters": [
                    {
                        "id": "hero",
                        "name": "沈砚",
                        "role": "protagonist",
                        "tier": 3,
                        "persistent": {"relationships": {"rival": {"value": -40, "label": "敌对"}}},
                        "current": {
                            "hp": 80,
                            "location": locations[0],
                            "items": ["旧刀", "手机"],
                            "status_effects": [],
                        },
                        "known": {
                            "memory": [
                                {
                                    "memory_id": "mem_origin",
                                    "type": "origin",
                                    "tick": -1000,
                                    "location": locations[0],
                                    "participants": ["旧识"],
                                    "content": "旧识在雨夜里离开，留下一个没有说完的名字。",
                                    "importance": 90,
                                    "trigger": {"keywords": [locations[0]], "scene_similarity": 0.5},
                                    "effects": {
                                        "on_trigger": ["raise_goal_urgency"],
                                        "goal_id": "goal_find_truth",
                                        "urgency_delta": 10,
                                    },
                                    "decay": {"enabled": False},
                                }
                            ],
                            "rules": [],
                        },
                        "goals": [
                            {
                                "id": "goal_find_truth",
                                "priority": 9,
                                "lifetime": "persistent",
                                "statement": "任何谜题必须追到底。",
                                "activation": {
                                    "condition": {"path": "scene.has_clue", "op": "==", "value": True},
                                    "base_urgency": 80,
                                    "scene_factors": [],
                                    "need_links": [],
                                    "memory_delta": 10,
                                },
                                "taboo": [],
                                "completion": {"condition": None, "on_complete": "keep"},
                            },
                            {
                                "id": "goal_keep_wall",
                                "priority": 6,
                                "lifetime": "persistent",
                                "statement": "不交朋友，不信任人。",
                                "activation": {
                                    "condition": {"path": "scene.stranger_present", "op": "==", "value": True},
                                    "base_urgency": 60,
                                    "scene_factors": [],
                                    "need_links": [],
                                    "memory_delta": 0,
                                },
                                "taboo": ["seek_help"],
                                "completion": {"condition": None, "on_complete": "keep"},
                            },
                        ],
                        "needs": [
                            {
                                "id": "need_truth",
                                "kind": "psychological",
                                "value": 30,
                                "decay": {"per_tick": 0.2},
                                "satisfy": ["investigate", "confront", "interrogate"],
                                "threshold": {"urgent": 30, "critical": 15},
                                "on_urgent": {"boost_goal": "goal_find_truth", "urgency_delta": 20},
                                "on_critical": {"force_branch": "investigate"},
                            }
                        ],
                        "language_fingerprint": {
                            "preferred_verbs": ["判断", "推测"],
                            "dialogue_rhythm": {"pace": "slow", "interrupt_tendency": 0.2, "turn_length": "medium"},
                        },
                        "behavior_tree_id": "hero_bt",
                    },
                    {
                        "id": "rival",
                        "name": "白夜",
                        "role": "antagonist",
                        "tier": 3,
                        "persistent": {"relationships": {"hero": {"value": -40, "label": "敌对"}}},
                        "current": {"hp": 90, "location": locations[1], "items": ["长刀"], "status_effects": []},
                        "known": {"memory": [], "rules": []},
                        "goals": [],
                        "needs": [],
                    },
                ]
            },
            "actions.json": {
                "action_profiles": {
                    "investigate": {
                        "label": "调查",
                        "category": "investigation",
                        "tags": ["investigate", "clue"],
                        "base_duration": 1,
                        "min_duration": 1,
                        "max_duration": 3,
                        "render_mode": "narrative",
                        "triggers_dialogue_manager": False,
                        "triggers_rule_check": True,
                        "default_template_pool": "investigate",
                        "goal_affinity": {"goal_find_truth": 1.5},
                        "completion_effects": [{"type": "set_flag", "key": "story_resolved", "value": True}],
                    },
                    "confront": {
                        "label": "对峙",
                        "category": "verbal_confrontation",
                        "tags": ["confront", "information"],
                        "base_duration": 1,
                        "min_duration": 1,
                        "max_duration": 3,
                        "render_mode": "narrative",
                        "triggers_dialogue_manager": True,
                        "triggers_rule_check": True,
                        "default_template_pool": "confront",
                        "goal_affinity": {"goal_find_truth": 1.4},
                        "completion_effects": [{"type": "set_flag", "key": "story_resolved", "value": True}],
                    },
                    "travel": {
                        "label": "移动",
                        "category": "movement",
                        "tags": ["travel"],
                        "base_duration": 1,
                        "min_duration": 1,
                        "max_duration": 3,
                        "render_mode": "montage",
                        "triggers_dialogue_manager": False,
                        "triggers_rule_check": False,
                        "default_template_pool": "travel",
                        "goal_affinity": {},
                        "completion_effects": [{"type": "move_character", "target": "self", "to": "{destination}"}],
                    },
                    "rest": {
                        "label": "休息",
                        "category": "rest",
                        "tags": ["rest"],
                        "base_duration": 1,
                        "min_duration": 1,
                        "max_duration": 3,
                        "render_mode": "montage",
                        "triggers_dialogue_manager": False,
                        "triggers_rule_check": False,
                        "default_template_pool": "rest",
                        "goal_affinity": {},
                        "completion_effects": [],
                    },
                }
            },
            "behavior_trees.json": {
                "trees": [
                    {
                        "id": "hero_bt",
                        "goal_bindings": {"goal_find_truth": "root_find_truth", "goal_keep_wall": "root_keep_wall"},
                        "default_root": "root_daily",
                        "roots": {
                            "root_find_truth": {
                                "type": "Selector",
                                "children": [
                                    {"type": "Action", "action_id": "investigate", "base_duration": 1},
                                    {"type": "Action", "action_id": "confront", "base_duration": 1},
                                    {"type": "Action", "action_id": "travel", "base_duration": 1},
                                ],
                            },
                            "root_keep_wall": {
                                "type": "Selector",
                                "children": [
                                    {"type": "Action", "action_id": "confront", "base_duration": 1},
                                    {"type": "Action", "action_id": "rest", "base_duration": 1},
                                ],
                            },
                            "root_daily": {
                                "type": "WeightedRandom",
                                "children": [
                                    {"type": "Action", "action_id": "investigate", "weight": 3, "base_duration": 1},
                                    {"type": "Action", "action_id": "confront", "weight": 2, "base_duration": 1},
                                    {"type": "Action", "action_id": "travel", "weight": 2, "base_duration": 1},
                                    {"type": "Action", "action_id": "rest", "weight": 1, "base_duration": 1},
                                ],
                            },
                        },
                    }
                ]
            },
            "narrative.json": {
                "phases": [
                    {"id": "setup", "name": "铺垫期", "description": "把人物、地点和第一条线索摆上桌面。"},
                    {"id": "development", "name": "发展期", "description": "旧识与旧债同时出现。"},
                    {"id": "climax", "name": "高潮期", "description": "所有信息汇到同一处。"},
                    {"id": "resolution", "name": "结局", "description": "冲突结束，代价留下。"},
                ],
                "phase_transitions": [
                    {
                        "from": "setup",
                        "to": "development",
                        "condition": {"all": [{"path": "current_chapter", "op": ">=", "value": 3}]},
                        "priority": 10,
                    },
                    {
                        "from": "development",
                        "to": "climax",
                        "condition": {"all": [{"path": "current_chapter", "op": ">=", "value": 6}]},
                        "priority": 10,
                    },
                    {
                        "from": "climax",
                        "to": "resolution",
                        "condition": {"all": [{"path": "flags.story_resolved", "op": "==", "value": True}]},
                        "priority": 10,
                    },
                ],
                "chapter_modes": {"mode": "single", "min_pov_paragraphs": 3, "pov_switch_marker": "***"},
            },
            "arcs.json": {
                "arcs": [
                    {
                        "id": "arc_main",
                        "name": name,
                        "target_chapters": [1, 8],
                        "phases": {"setup": [1, 2], "development": [3, 5], "climax": [6, 7], "resolution": [8]},
                        "required_characters": ["hero"],
                        "key_events": ["发现线索", "与对手对峙"],
                        "foreshadowing": {"plants": ["fs_main"], "reaps": []},
                        "convergence": {"required": ["hero"], "by_chapter": 6, "mechanism": "natural"},
                    }
                ]
            },
            "foreshadowing.json": {
                "foreshadowing": [
                    {
                        "id": "fs_main",
                        "content": f"{keywords[0]}的真相藏在{locations[1]}",
                        "planted_chapter": 1,
                        "planted_by": "investigate",
                        "reap_in_arc": "arc_main",
                        "deadline_chapter": 8,
                        "candidate_actions": ["confront", "investigate"],
                        "status": "pending",
                    }
                ]
            },
            "style_profiles.json": {
                "styles": {
                    "default": {
                        "description": "短句、冷峻、留白。",
                        "sentence": {"max_length": 16, "prefer_period": True, "prefer_exclamation": False},
                        "lexicon": {"descriptor_pool": "default", "verb_pool": "default", "replacements": {}},
                        "imagery": {"domain": "default", "density": 0.5},
                        "punctuation": {"period_ratio": 0.75, "exclamation_ratio": 0.05, "ellipsis_ratio": 0.2},
                        "weaver": {"connector_style": "minimal", "connectors": {}},
                    }
                }
            },
            "templates/investigate.json": {
                "investigate_01": {
                    "template_id": "investigate_01",
                    "category": "action",
                    "tags": ["investigate", "clue"],
                    "template": "{char}在{place}停下。{detail}",
                    "variables": {
                        "char": {"source": "action.params.char", "required": True},
                        "place": {"source": "blackboard.current_character.current.location", "required": True},
                        "detail": {
                            "source": "lexicon:scene_atmospheres.default | literal:'风从空处穿过。'",
                            "required": False,
                            "fallback": "风从空处穿过。",
                        },
                    },
                    "conditions": [],
                    "weight": 1.0,
                    "cooldown_turns": 1,
                }
            },
            "templates/confront.json": {
                "confront_01": {
                    "template_id": "confront_01",
                    "category": "action",
                    "tags": ["confront", "information"],
                    "template": "{char}看着{target}的眼睛，{spoke}。",
                    "variables": {
                        "char": {"source": "action.params.char", "required": True},
                        "target": {"source": "action.params.target", "required": True},
                        "spoke": {
                            "source": "lexicon:confront_speech.default | literal:'开口'",
                            "required": False,
                            "fallback": "开口",
                        },
                    },
                    "conditions": [],
                    "weight": 1.0,
                    "cooldown_turns": 1,
                }
            },
            "templates/travel.json": {
                "travel_01": {
                    "template_id": "travel_01",
                    "category": "action",
                    "tags": ["travel"],
                    "template": "{char}从{from}走到{to}。",
                    "variables": {
                        "char": {"source": "action.params.char", "required": True},
                        "from": {
                            "source": "action.params.from | literal:'旧港'",
                            "required": False,
                            "fallback": "旧港",
                        },
                        "to": {"source": "action.params.to | literal:'长街'", "required": False, "fallback": "长街"},
                    },
                    "conditions": [],
                    "weight": 1.0,
                    "cooldown_turns": 1,
                }
            },
            "templates/rest.json": {
                "rest_01": {
                    "template_id": "rest_01",
                    "category": "action",
                    "tags": ["rest"],
                    "template": "{char}在{place}坐下。{detail}",
                    "variables": {
                        "char": {"source": "action.params.char", "required": True},
                        "place": {"source": "blackboard.current_character.current.location", "required": True},
                        "detail": {
                            "source": "lexicon:scene_atmospheres.default | literal:'风从空处穿过。'",
                            "required": False,
                            "fallback": "风从空处穿过。",
                        },
                    },
                    "conditions": [],
                    "weight": 1.0,
                    "cooldown_turns": 1,
                }
            },
            "lexicon/descriptors.json": {"default": ["冷硬", "低沉", "缓慢", "苍白"]},
            "lexicon/scene_atmospheres.json": {
                "default": ["风从空处穿过。", "远处的灯一盏盏暗下去。", "天色像一层没有干透的墨。"]
            },
            "lexicon/transitions.json": {"default": ["半晌，", "片刻后，", "与此同时，"]},
            "lexicon/confront_speech.json": {"default": ["开口", "说", "低声说"]},
        }
        return {"stack_id": stack_id, "name": name, "files": files}

    @staticmethod
    def _keywords(description: str) -> list[str]:
        parts = [item.strip() for item in _SPLIT.split(description) if item.strip()]
        keywords: list[str] = []
        for item in parts:
            if item in _STOPWORDS or len(item) < 2 or len(item) > 8:
                continue
            if item not in keywords:
                keywords.append(item)
            if len(keywords) == 3:
                break
        return keywords or ["新潮"]
