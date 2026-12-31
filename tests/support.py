"""测试夹具：在临时目录生成一套最小配置包，避免仓库携带样例内容。"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

NOIR_LOCATIONS = {
    "老周修车铺": {"type": "workshop", "connections": {"第三码头": 3, "醉生酒馆": 2, "林墨公寓": 2}},
    "第三码头": {"type": "dock", "connections": {"老周修车铺": 3, "废弃仓库": 2}},
    "醉生酒馆": {"type": "bar", "connections": {"老周修车铺": 2, "警局": 3}},
    "警局": {"type": "police", "connections": {"醉生酒馆": 3, "林墨公寓": 4}},
    "林墨公寓": {"type": "apartment", "connections": {"老周修车铺": 2, "警局": 4}},
    "废弃仓库": {"type": "warehouse", "connections": {"第三码头": 2}},
    "码头仓库": {"type": "warehouse", "connections": {"第三码头": 1, "废弃仓库": 2}},
    "老街": {"type": "town", "connections": {"醉生酒馆": 1, "林墨公寓": 2, "警局": 3}},
    "医院": {"type": "hospital", "connections": {"警局": 2, "林墨公寓": 3}},
}

WUXIA_LOCATIONS = {
    "断剑门": {"type": "school", "connections": {"青石镇": 2, "藏剑阁": 2}},
    "药王谷": {"type": "valley", "connections": {"青石镇": 2, "山林": 2}},
    "青石镇": {"type": "town", "connections": {"断剑门": 2, "药王谷": 2, "醉仙楼": 1}},
    "醉仙楼": {"type": "bar", "connections": {"青石镇": 1}, "scent": True},
    "藏剑阁": {"type": "tower", "connections": {"断剑门": 2, "山林": 3}},
    "山林": {"type": "forest", "connections": {"药王谷": 2, "藏剑阁": 3}},
}

HUB_LOCATIONS = {
    "hub": {"type": "hub", "connections": {"急诊大厅": 1}},
    "急诊大厅": {"type": "hospital", "connections": {"hub": 1}},
}

PHASES = [
    {"id": "setup", "name": "铺垫期", "description": "把人物、地点和第一条线索摆上桌面。", "goal_factor": 0.9},
    {"id": "development", "name": "发展期", "description": "旧识与旧债同时出现，调查开始咬合。", "goal_factor": 1.0},
    {"id": "escalation", "name": "冲突升级", "description": "黑夹克收网，码头与修车铺都被卷进来。", "goal_factor": 1.1},
    {"id": "climax", "name": "高潮期", "description": "所有信息汇到第三码头，必须给出答案。", "goal_factor": 1.2},
    {"id": "resolution", "name": "结局", "description": "案子结束，代价留下。", "goal_factor": 0.9},
]

TEMPLATE_VARIABLES = {
    "char": {"source": "action.params.char", "required": True},
    "from": {"source": "action.params.from", "fallback": "原地"},
    "to": {"source": "action.params.to", "fallback": "远处"},
    "target": {"source": "action.params.target", "fallback": "对方"},
}

TEMPLATE_LINES = {
    "investigate": "{char}在{from}翻找起来。",
    "confront_with_information": "{char}把证据摆到{target}面前。",
    "interrogate": "{char}盯着{target}，问了一句。",
    "tail": "{char}跟着{target}，隔开几步。",
    "observe": "{char}在{from}停下，看着四周。",
    "hide": "{char}缩进{from}的阴影里。",
    "wait": "{char}在{from}等着。",
    "search_place": "{char}把{from}搜了一遍。",
    "review_clues": "{char}把线索摊开，一条一条对上。",
    "bluff": "{char}抢先开口，把{target}的话顶了回去。",
    "strike": "{char}扑向{target}。",
    "rest": "{char}在{from}坐下来，喘了口气。",
    "travel": "{char}从{from}走到{to}。",
    "check_panel": "{char}睁开眼，系统面板浮在眼前。",
    "shoot": "{char}拔枪指向{target}。",
    "seek_help": "{char}向{target}求助。",
}

ACTIONS = {
    "investigate": {
        "label": "调查",
        "category": "investigation",
        "tags": ["investigate", "clue"],
        "base_duration": 1,
        "min_duration": 1,
        "max_duration": 3,
        "default_template_pool": "investigate",
        "goal_affinity": {"goal_find_truth": 1.5, "goal_silence": 1.4, "goal_heal": 1.2},
        "scene_effects": [{"target": "scene", "key": "has_clue", "value": True}],
    },
    "confront_with_information": {
        "label": "用信息对峙",
        "category": "confrontation",
        "tags": ["confront", "information"],
        "base_duration": 2,
        "default_template_pool": "confront",
        "goal_affinity": {"goal_find_truth": 1.2, "goal_silence": 1.2},
    },
    "interrogate": {
        "label": "询问",
        "category": "dialogue",
        "tags": ["ask"],
        "base_duration": 2,
        "default_template_pool": "interrogate",
        "goal_affinity": {"goal_find_truth": 1.1, "goal_heal": 1.3},
    },
    "tail": {
        "label": "跟踪",
        "category": "investigation",
        "tags": ["follow"],
        "base_duration": 2,
        "default_template_pool": "tail",
    },
    "observe": {
        "label": "观察",
        "category": "investigation",
        "tags": ["watch"],
        "base_duration": 1,
        "default_template_pool": "observe",
    },
    "hide": {
        "label": "躲藏",
        "category": "stealth",
        "tags": ["hide"],
        "base_duration": 2,
        "default_template_pool": "hide",
    },
    "wait": {
        "label": "等待",
        "category": "action",
        "tags": ["wait"],
        "base_duration": 1,
        "default_template_pool": "wait",
    },
    "search_place": {
        "label": "搜索地点",
        "category": "investigation",
        "tags": ["search"],
        "base_duration": 2,
        "default_template_pool": "search_place",
    },
    "review_clues": {
        "label": "整理线索",
        "category": "investigation",
        "tags": ["review"],
        "base_duration": 2,
        "default_template_pool": "review_clues",
    },
    "bluff": {
        "label": "虚张声势",
        "category": "confrontation",
        "tags": ["bluff"],
        "base_duration": 2,
        "default_template_pool": "bluff",
    },
    "strike": {
        "label": "动手",
        "category": "combat",
        "tags": ["strike"],
        "base_duration": 2,
        "default_template_pool": "strike",
    },
    "rest": {
        "label": "休息",
        "category": "rest",
        "tags": ["rest"],
        "base_duration": 3,
        "default_template_pool": "rest",
    },
    "travel": {
        "label": "移动",
        "category": "movement",
        "tags": ["move"],
        "base_duration": 2,
        "default_template_pool": "travel",
    },
    "check_panel": {
        "label": "查看系统面板",
        "category": "action",
        "tags": ["panel"],
        "base_duration": 1,
        "default_template_pool": "check_panel",
    },
    "shoot": {
        "label": "开枪",
        "category": "combat",
        "tags": ["gun"],
        "base_duration": 2,
        "default_template_pool": "shoot",
        "completion_effects": [{"type": "set_flag", "key": "instance_cleared", "value": True}],
    },
    "seek_help": {
        "label": "求助",
        "category": "action",
        "tags": ["help"],
        "base_duration": 1,
        "default_template_pool": "seek_help",
    },
}


def _write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _goal(
    goal_id: str,
    statement: str,
    scene_goal: str,
    priority: int,
    taboo: list[str] | None = None,
    category: str = "",
    plan_steps: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": goal_id,
        "priority": priority,
        "lifetime": "persistent",
        "statement": statement,
        "scene_goal": scene_goal,
        "scene_goals": [scene_goal],
        "activation": {"base_urgency": 60},
        "taboo": taboo or [],
    }
    if category:
        data["category"] = category
    if plan_steps:
        data["plan_steps"] = plan_steps
    return data


def _need(
    need_id: str,
    value: float,
    urgent: float = 30,
    satisfy: list[str] | None = None,
    forced_branch: str = "",
) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": need_id,
        "kind": "safety" if "safety" in need_id else "psychological",
        "value": value,
        "decay": {"per_tick": 1},
        "threshold": {"urgent": urgent, "critical": 15},
    }
    if satisfy:
        data["satisfy"] = satisfy
    if forced_branch:
        data["on_critical"] = {"force_branch": forced_branch}
    return data


def _character(
    character_id: str,
    name: str,
    role: str,
    location: str,
    hp: int,
    items: list[str],
    goals: list[dict[str, Any]],
    needs: list[dict[str, Any]],
    behavior_tree_id: str = "",
) -> dict[str, Any]:
    return {
        "id": character_id,
        "name": name,
        "role": role,
        "tier": 0 if role == "protagonist" else 1,
        "persistent": {"relationships": {}},
        "current": {"hp": hp, "location": location, "items": items, "status_effects": []},
        "known": {"events": [], "rules": []},
        "goals": goals,
        "needs": needs,
        "language_fingerprint": {
            "dialogue_rhythm": {"pace": "medium", "turn_length": "short", "interrupt_tendency": 0.1},
            "sentence_preference": {
                "favorite_patterns": ["先说事实再下判断"],
                "avoid_patterns": ["叹气"],
            },
            "manner": "短句陈述",
            "signature_phrases": ["我知道。"],
        },
        "behavior_tree_id": behavior_tree_id,
        "voice": {"prompt_line": f"{name}说话简短，句子偏硬。"},
    }


def _tree(character_id: str) -> dict[str, Any]:
    return {
        "id": f"{character_id}_bt",
        "goal_bindings": {},
        "default_root": "root_daily",
        "roots": {
            "root_daily": {
                "type": "WeightedRandom",
                "name": "日常",
                "children": [
                    {"type": "Action", "action_id": "investigate", "weight": 3},
                    {"type": "Action", "action_id": "observe", "weight": 2},
                    {"type": "Action", "action_id": "tail", "weight": 2},
                    {"type": "Action", "action_id": "interrogate", "weight": 2},
                    {"type": "Action", "action_id": "wait", "weight": 1},
                    {"type": "Action", "action_id": "strike", "weight": 2},
                ],
            },
            "root_investigate": {
                "type": "WeightedRandom",
                "name": "追查",
                "children": [
                    {"type": "Action", "action_id": "investigate", "weight": 4},
                    {"type": "Action", "action_id": "search_place", "weight": 3},
                    {"type": "Action", "action_id": "interrogate", "weight": 2},
                    {"type": "Action", "action_id": "tail", "weight": 2},
                    {"type": "Action", "action_id": "travel", "weight": 2},
                ],
            },
            "root_confront": {
                "type": "WeightedRandom",
                "name": "对峙",
                "interactive": True,
                "interactive_prompt": "接下来怎么应对？",
                "children": [
                    {"type": "Action", "action_id": "confront_with_information", "weight": 3},
                    {"type": "Action", "action_id": "interrogate", "weight": 2},
                    {"type": "Action", "action_id": "hide", "weight": 2},
                ],
            },
        },
    }


def _narrative() -> dict[str, Any]:
    return {
        "chapter_modes": {"mode": "single", "min_pov_paragraphs": 3, "pov_switch_marker": "***"},
        "scene_settings": {
            "max_actions": 12,
            "max_scenes": 4,
            "max_chapter_actions": 40,
            "situation_scan_ticks": 4,
        },
        "scene_text": {
            "frame_template": "{time}，{location}。{protagonist}要{goal}。{obstacle}。",
            "obstacle_rules": [],
            "default_goal": "观察现场，确认下一步",
            "default_goals": ["观察现场，确认下一步", "先弄清这里发生了什么", "找到能站住脚的位置", "确认谁在说谎"],
            "default_obstacle": "没有明显阻碍，但信息还不完整",
            "opening_hooks": [
                "门从里面反锁，钥匙却在死者口袋里。",
                "值班表缺了三天，缺的正是搭档出事那天。",
                "浮标编号 K-7742，和通行卡上的数字对上了。",
            ],
            "closing_hooks": [
                "电话又响了，这次对方先开口。",
                "门外传来脚步声，和他的一模一样。",
            ],
            "frame_templates": [
                "{time}，{location}。{protagonist}要{goal}，{obstacle}。",
                "{location}没有变化，{protagonist}要{goal}。{obstacle}。",
                "{time}的{location}。{protagonist}需要{goal}；{obstacle}。",
            ],
            "revisit_frame_templates": [
                "{time}，{location}。{protagonist}又一次站在这里，这次他先看的是上一次没看清的地方：{goal}。{obstacle}。",
                "{time}，{protagonist}回到{location}。屋里的光线换了方向，{goal}。{obstacle}。",
            ],
            "continuation_frame_templates": [
                "{protagonist}要{goal}。{obstacle}。",
                "{protagonist}没有停，先要{goal}。{obstacle}。",
            ],
            "transition_templates": [
                "……{time}，{location}。",
                "等他再抬头，已经是{time}的{location}。",
                "他从{from}赶到{location}，{time}。",
                "{time}，他到了{location}。",
            ],
            "turn_texts": {
                "investigation": ["线索指向了新的方向。"],
                "confrontation": ["对峙让局面偏离了原本的预期。"],
            },
            "exit_text": "场景结束，世界状态发生变化。",
            "exit_texts": ["他离开时，门在身后合上。", "雨声盖过了身后的动静。"],
            "turn_text": "结果偏离了原本的预期。",
            "turn_text_pool": ["空气里的平衡断了一下。"],
            "situation_goals": {
                "hostile_present": ["当面戳穿{actor}的来意", "拖住{actor}，等增援到来"],
                "threat_afoot": ["赶在{actor}之前到{location}", "截住要去{location}的{actor}"],
                "fresh_clue": ["顺着“{event}”往下查", "核实“{event}”的出处"],
                "cost_due": ["先处理伤势和疲惫", "把身体的状态恢复到能行动"],
                "calm": ["确认下一步该去哪里", "看看有没有漏掉的地方"],
                "default": ["把眼下的局面弄清楚"],
            },
            "situation_obstacles": {
                "hostile_present": ["{actor}就在近处，任何动作都得先应付他"],
                "distance": ["{location}还有段路，时间不等人"],
                "missing_piece": ["线索断在半途，还缺一块证据"],
                "cost": ["身体跟不上，动作会变形"],
                "none": ["暂时没有阻碍，但局面随时会变"],
                "default": ["没有现成的阻碍，但每一步都要自己拿主意"],
            },
            "situation_turns": {
                "success": ["{actor}没料到这一步，原来的安排被打乱。"],
                "failure": ["{actor}早有准备，这一步没有走通。"],
                "escape": ["离开时，{location}的动静还在身后。"],
                "neutral": ["局面没有立刻改变，但双方都记住了对方。"],
                "default": ["结果和预想不完全一样。"],
            },
            "situation_exits": {
                "success": ["他把这一场的收获收好，往下一个地点走。"],
                "failure": ["他带着没走完的一步离开。"],
                "escape": ["他退出{location}，把动静留在身后。"],
                "neutral": ["场景结束，世界状态发生变化。"],
                "default": ["他离开时，门在身后合上。"],
            },
        },
    }


def _recipe(growth: bool = False) -> dict[str, Any]:
    return {
        "pace": {"words": 2400, "scenes": 3, "actions_per_scene": 3, "min_words_ratio": 0.7},
        "contract": {"opening_hook": True, "mid_beats": 2, "closing_hook": True},
        "market": {
            "retention": 0.6,
            "flush_density": 0.35,
            "info_gap": 0.5,
            "relationship_tension": 0.2,
            "growth": growth,
        },
    }


def _styles() -> dict[str, Any]:
    return {
        "styles": {
            "noir_cold": {
                "description": "冷硬、克制，短句与长句交错。",
                "sentence": {"max_length": 20, "prefer_period": True, "prefer_exclamation": False},
                "punctuation": {"period_ratio": 0.75, "exclamation_ratio": 0.05, "ellipsis_ratio": 0.2},
            },
            "noir_hard": {"description": "更硬的短句。"},
        }
    }


def _noir() -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    meta = {
        "id": "noir",
        "name": "黑色侦探 · 第三码头",
        "tagline": "雨夜、旧伤和一条不肯闭嘴的线索。",
        "description": "冷硬派侦探故事，主角在旧港寻找真相。",
        "protagonist": "lin_mo",
        "target_words": 2400,
        "min_words": 1600,
        "max_words": 3200,
        "phases": PHASES,
        "phase_transitions": [
            {
                "from": "setup",
                "to": "development",
                "condition": {"all": [{"path": "current_chapter", "op": ">=", "value": 3}]},
                "priority": 10,
            },
            {
                "from": "development",
                "to": "escalation",
                "condition": {
                    "any": [
                        {"path": "flags.knows_dock", "op": "==", "value": True},
                        {"path": "current_chapter", "op": ">=", "value": 6},
                    ]
                },
                "priority": 10,
            },
            {
                "from": "escalation",
                "to": "climax",
                "condition": {
                    "any": [
                        {"path": "flags.confronted_boss", "op": "==", "value": True},
                        {"path": "current_chapter", "op": ">=", "value": 9},
                    ]
                },
                "priority": 10,
            },
            {
                "from": "climax",
                "to": "resolution",
                "condition": {"all": [{"path": "flags.case_closed", "op": "==", "value": True}]},
                "priority": 10,
            },
        ],
        "seed": 20261231,
        "cover_glyph": "探",
        "palette": ["#10141a", "#b23a2f", "#c9a25e"],
    }
    world = {
        "name": "第三码头",
        "tagline": "旧港、雨夜与修车铺。",
        "world_map": {"locations": NOIR_LOCATIONS},
        "time": {"start_tick": 4, "tick_minutes": 15},
        "goal_categories": [
            {"id": "investigate", "keywords": {"查": 3, "问": 2, "搜": 2}},
            {"id": "force", "keywords": {"动手": 3, "收网": 2, "封口": 2}},
            {"id": "deal", "keywords": {"赎": 2, "抵押": 2, "交易": 2}},
        ],
        "perception": {"sight_range": 4, "hearing_range": 2, "scent_range": 1, "search_ticks": 8},
        "belief_settings": {"search_ticks": 8, "share_decay": 0.8, "direct_confidence": 1.0},
        "factions": [
            {
                "id": "dock_union",
                "name": "码头帮",
                "kind": "organization",
                "territory": ["第三码头", "码头仓库"],
                "stance": {"syndicate": -70},
            },
            {
                "id": "syndicate",
                "name": "黑鸦会",
                "kind": "gang",
                "territory": ["废弃仓库", "老街"],
                "stance": {"dock_union": 70},
            },
        ],
        "npc_schedules": {
            "lao_zhou": {
                "daily": [
                    {"tick_range": [0, 4], "location": "老周修车铺", "action": "rest"},
                    {"tick_range": [4, 12], "location": "老周修车铺", "action": "repair"},
                    {"tick_range": [12, 18], "location": "醉生酒馆", "action": "rest"},
                    {"tick_range": [8, 16], "location": "老周修车铺", "action": "investigate"},
                ]
            }
        },
        "rumor_settings": {"enabled": True},
        "event_settings": {"enabled": True, "max_world_events": 20, "max_known_events": 20},
        "brief": {
            "enabled": True,
            "include_factions": True,
            "include_resources": True,
            "include_beliefs": True,
            "include_intents": True,
            "max_items": 6,
        },
    }
    characters = [
        _character(
            "lin_mo",
            "林墨",
            "protagonist",
            "老周修车铺",
            78,
            ["手枪", "手机"],
            [
                _goal(
                    "goal_never_again",
                    "不会再让任何人因为我的判断失误而死。",
                    "保护在场的人",
                    10,
                    ["combat", "seek_help"],
                ),
                _goal("goal_find_truth", "任何谜题必须追到底，即使答案会伤害在乎的人。", "找到下一条线索", 8),
                _goal("goal_keep_wall", "不交朋友。不信任人。把自己裹起来。", "不让自己被拖进去", 6),
            ],
            [
                _need("need_truth", 22, satisfy=["investigate"], forced_branch="investigate"),
                _need("need_safety", 41),
                _need("need_fatigue", 62),
            ],
            "lin_mo_bt",
        ),
        _character(
            "lao_zhou",
            "老周",
            "ally",
            "老周修车铺",
            60,
            ["扳手"],
            [_goal("goal_protect_daughter", "把女儿带回来。", "找到女儿", 7)],
            [_need("need_safety", 55), _need("need_fatigue", 50)],
        ),
        _character(
            "heijiake",
            "黑夹克",
            "antagonist",
            "第三码头",
            90,
            ["扳手", "手枪"],
            [_goal("goal_silence", "让老周闭嘴。", "让老周闭嘴", 9)],
            [_need("need_safety", 70)],
        ),
        _character("pharmacist", "药铺掌柜", "npc", "醉生酒馆", 70, [], [], []),
        _character("waiter", "茶摊伙计", "npc", "醉生酒馆", 50, [], [], []),
    ]
    for _character_data in characters:
        if _character_data["id"] == "lao_zhou":
            _character_data["faction"] = "dock_union"
        if _character_data["id"] == "heijiake":
            _character_data["faction"] = "syndicate"
    characters[0]["goals"][1]["scene_goals"] = [
        "找到下一条线索",
        "核对值班表",
        "确认谁在说谎",
        "把线索接上",
    ]
    characters[0]["known"]["memory"] = [
        {
            "memory_id": "mem_partner_death",
            "type": "origin",
            "tick": -100,
            "location": "第三码头",
            "participants": ["搭档"],
            "content": "搭档死在第三码头。",
            "importance": 100,
            "trigger": {"keywords": ["修车铺", "老周", "搭档", "码头"]},
            "effects": {"on_trigger": ["insert_flashback"]},
            "decay": {"enabled": False},
        },
        {
            "memory_id": "mem_money",
            "type": "origin",
            "tick": -80,
            "location": "老周修车铺",
            "participants": ["老周"],
            "content": "林墨给老周留的那笔钱是后手。",
            "importance": 70,
            "trigger": {"keywords": ["修车铺", "老周", "钱"]},
            "effects": {"on_trigger": []},
            "decay": {"enabled": True},
        },
    ]
    trees = [
        {
            "id": "lin_mo_bt",
            "goal_bindings": {
                "goal_never_again": "root_confront",
                "goal_find_truth": "root_investigate",
                "goal_keep_wall": "root_daily",
            },
            "default_root": "root_daily",
            "roots": _tree("lin_mo")["roots"],
        }
    ]
    return meta, world, characters, trees


def _wuxia() -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    meta = {
        "id": "wuxia",
        "name": "武侠 · 断剑门",
        "tagline": "山门开着，石阶上只有三滴血。",
        "description": "门派血案与剑法秘密。",
        "protagonist": "shen_luo",
        "target_words": 2200,
        "min_words": 1400,
        "max_words": 3000,
        "phases": PHASES,
        "cover_glyph": "剑",
        "palette": ["#1a1410", "#7a2f2f", "#c9a25e"],
    }
    world = {
        "name": "断剑门",
        "tagline": "山门、药谷与青石镇。",
        "world_map": {"locations": WUXIA_LOCATIONS},
        "time": {"start": "08:00", "tick_minutes": 20},
        "goal_categories": [
            {"id": "protect", "keywords": {"活着": 3, "护住": 2}},
            {"id": "silence", "keywords": {"灭口": 3, "封口": 2}},
            {"id": "deal", "keywords": {"卖": 3, "换": 2}},
            {"id": "force", "keywords": {"动手": 3, "收网": 2}},
            {"id": "investigate", "keywords": {"验伤": 3, "比对": 2}},
        ],
        "perception": {"sight_range": 2, "hearing_range": 1, "scent_range": 1, "search_ticks": 8},
        "factions": [{"id": "duanjian", "name": "断剑门", "kind": "school", "territory": ["断剑门"]}],
        "npc_schedules": {},
    }
    characters = [
        _character(
            "shen_luo",
            "沈落",
            "protagonist",
            "断剑门",
            85,
            ["断剑"],
            [
                _goal("goal_truth", "查明师门血案的真相。", "核对山门石阶上的血迹", 9),
                _goal("goal_protect", "护住苏晚，让她活着。", "把苏晚带离药王谷", 8, ["combat"], category="protect"),
            ],
            [_need("need_truth", 30), _need("need_safety", 60)],
            "shen_luo_bt",
        ),
        {
            **_character(
                "su_wan",
                "苏晚",
                "npc",
                "药王谷",
                65,
                ["半张药方"],
                [
                    _goal("goal_heal", "救活所有人。", "把药方配齐", 7, category="protect"),
                    _goal("goal_keep_recipe", "守住半张药方。", "把药方藏好", 6),
                ],
                [_need("need_safety", 50)],
            ),
            "perception": {"scent_types": []},
        },
        _character(
            "iron_judge",
            "铁面判官",
            "antagonist",
            "藏剑阁",
            95,
            ["铁尺"],
            [
                _goal(
                    "goal_silence",
                    "让知情者闭嘴。",
                    "封口",
                    10,
                    category="force",
                    plan_steps=[
                        {"goal": "查探", "action": "investigate"},
                        {"goal": "赶路", "action": "travel"},
                        {"goal": "收网", "action": "confront_with_information"},
                    ],
                )
            ],
            [_need("need_safety", 80)],
        ),
        _character(
            "huo_san",
            "火三",
            "npc",
            "青石镇",
            55,
            [],
            [_goal("goal_sell_sword", "把断剑卖出去。", "找买家", 6, category="deal")],
            [_need("need_safety", 50)],
        ),
    ]
    trees = [
        {
            "id": "shen_luo_bt",
            "goal_bindings": {},
            "default_root": "root_daily",
            "roots": _tree("shen_luo")["roots"],
        }
    ]
    return meta, world, characters, trees


def _infinite() -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    meta = {
        "id": "infinite",
        "name": "无限流 · 急诊大厅",
        "tagline": "每一次沉睡都在同一间医院醒来。",
        "description": "循环医院与隐藏规则。",
        "protagonist": "chen_mo",
        "target_words": 1600,
        "min_words": 800,
        "max_words": 2400,
        "phases": PHASES,
        "instance_mode": True,
        "hub_location": "hub",
        "cover_glyph": "轮",
        "palette": ["#10141a", "#2f4f6f", "#c9a25e"],
    }
    world = {
        "name": "急诊大厅",
        "world_map": {"locations": HUB_LOCATIONS},
        "time": {"start": "23:00", "tick_minutes": 15},
        "goal_categories": [{"id": "investigate", "keywords": {"查": 3}}],
        "perception": {"sight_range": 4, "hearing_range": 2, "scent_range": 1, "search_ticks": 8},
        "factions": [],
        "npc_schedules": {},
    }
    characters = [
        _character(
            "chen_mo",
            "陈默",
            "protagonist",
            "hub",
            100,
            [],
            [_goal("goal_truth", "找到离开医院的方法。", "调查大厅", 10)],
            [_need("need_safety", 60)],
            "chen_mo_bt",
        )
    ]
    trees = [
        {
            "id": "chen_mo_bt",
            "goal_bindings": {},
            "default_root": "root_daily",
            "roots": _tree("chen_mo")["roots"],
        }
    ]
    return meta, world, characters, trees


def _urban() -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    meta = {
        "id": "urban",
        "name": "都市系统 · 江城代码",
        "tagline": "失业第三天，他收到一条只属于他的系统提示。",
        "description": "都市系统与代码。",
        "protagonist": "chen_mo",
        "target_words": 2000,
        "min_words": 1200,
        "max_words": 2800,
        "phases": PHASES,
        "cover_glyph": "城",
        "palette": ["#0f1a24", "#2f5f7a", "#c9a25e"],
    }
    world = {
        "name": "江城",
        "world_map": {
            "locations": {
                "出租屋": {"type": "apartment", "connections": {"街角便利店": 1}},
                "街角便利店": {"type": "shop", "connections": {"出租屋": 1, "写字楼": 2}},
                "写字楼": {"type": "office", "connections": {"街角便利店": 2}},
            }
        },
        "time": {"start": "09:00", "tick_minutes": 20},
        "goal_categories": [{"id": "investigate", "keywords": {"查": 3}}],
        "perception": {"sight_range": 4, "hearing_range": 2, "scent_range": 1, "search_ticks": 8},
        "factions": [],
        "npc_schedules": {},
        "power_system": {
            "type": "level_based",
            "config": {
                "levels": [
                    {"name": "觉醒者", "exp_required": 0},
                    {"name": "执行者", "exp_required": 100},
                    {"name": "猎手", "exp_required": 260},
                    {"name": "执法者", "exp_required": 480},
                ]
            },
        },
    }
    characters = [
        _character(
            "chen_mo",
            "陈默",
            "protagonist",
            "出租屋",
            100,
            [],
            [
                _goal("goal_survive", "先活过这一周。", "确认今天的任务", 9),
                _goal("goal_grow", "把系统给的路线走通。", "查看系统面板", 8),
                _goal("goal_truth", "弄清系统提示的来历。", "查看提示", 7),
            ],
            [_need("need_safety", 70)],
            "chen_mo_bt",
        )
    ]
    trees = [
        {
            "id": "chen_mo_bt",
            "goal_bindings": {},
            "default_root": "root_task",
            "roots": {
                "root_task": {
                    "type": "WeightedRandom",
                    "name": "任务",
                    "children": [
                        {"type": "Action", "action_id": "check_panel", "weight": 3},
                        {"type": "Action", "action_id": "investigate", "weight": 3},
                        {"type": "Action", "action_id": "travel", "weight": 2},
                    ],
                }
            },
        }
    ]
    return meta, world, characters, trees


def _narrative_extras() -> dict[str, Any]:
    data = _narrative()
    data.update(
        {
            "emotion_curves": [
                {
                    "id": "curve_arc_daughter",
                    "arc_id": "arc_daughter",
                    "points": [
                        {"chapter": 1, "emotion": "压抑", "intensity": 0.4},
                        {"chapter": 3, "emotion": "紧张", "intensity": 0.6},
                        {"chapter": 5, "emotion": "爆发", "intensity": 0.9},
                        {"chapter": 7, "emotion": "空虚", "intensity": 0.5},
                    ],
                }
            ],
            "authorial_intent": {
                "theme": "一个人能否在不伤害他人的前提下追求真相",
                "value_opposition": [{"pole_a": "真相", "pole_b": "安宁"}],
                "motifs": [
                    {
                        "id": "motif_door",
                        "description": "角色在门口停下，先听里面的动静",
                        "recurrence_interval": 3,
                        "tags": ["investigate", "tail"],
                    },
                    {
                        "id": "motif_counting",
                        "description": "角色数着脚步或秒针",
                        "recurrence_interval": 2,
                        "action_ids": ["rest"],
                        "tags": ["rest"],
                    },
                ],
            },
            "twist_events": [
                {
                    "id": "twist_wrench_not_weapon",
                    "name": "扳手不是凶器",
                    "trigger": {
                        "condition": {"path": "action.action_id", "op": "==", "value": "confront_with_information"},
                        "chapter_range": [1, 7],
                        "probability": 1.0,
                    },
                    "effect": {"type": "item_trait_reveal", "item": "wrench"},
                    "note": "扳手不是凶器。",
                }
            ],
            "hidden_rules": [
                {
                    "id": "hidden_rule_daughter",
                    "surface_rule": "老周的女儿只是离家出走",
                    "actual_rule": "老周的女儿被黑夹克带走",
                    "discovery": {"methods": ["investigate", "interrogate"], "min_clues": 2, "min_chapter": 3},
                    "narrative_on_discovery": "两条线索叠在一起。",
                }
            ],
            "betrayal_events": [
                {
                    "id": "betrayal_pharmacist",
                    "character": "pharmacist",
                    "trigger": {
                        "condition": {"path": "flags.knows_dock", "op": "==", "value": True},
                        "chapter_range": [1, 8],
                        "probability": 1.0,
                    },
                    "effect": {"relationship_value": -80},
                }
            ],
            "time_skips": [
                {
                    "from_chapter": 4,
                    "to_chapter": 5,
                    "span": {"days": 2},
                    "render": "summary",
                    "sync": ["needs", "relationships", "world_events"],
                }
            ],
            "narration": {"reliability": "withholding", "withhold": ["黑色行李箱"]},
        }
    )
    return data


def _write_templates(genre: Path) -> None:
    for action_id, line in TEMPLATE_LINES.items():
        _write(
            genre / "templates" / f"{action_id}.json",
            {
                f"{action_id}_01": {
                    "template": line,
                    "variables": TEMPLATE_VARIABLES,
                }
            },
        )
    _write(
        genre / "templates" / "search.json",
        {
            "search_01": {
                "template": "{char}在{from}翻找，手指碰到{prop}。",
                "variables": {
                    **TEMPLATE_VARIABLES,
                    "prop": {"source": "lexicon_by_type:place_props", "required": True},
                },
            }
        },
    )
    _write(
        genre / "templates" / "confront.json",
        {
            "confront_information_01": {
                "template": "{char}把一张写着数字的纸推到{target}面前。",
                "variables": TEMPLATE_VARIABLES,
            }
        },
    )
    _write(genre / "lexicon" / "confront_speech.json", {"calm": ["把声音压低。", "话不用多。"]})
    _write(
        genre / "lexicon" / "scene_atmospheres.json",
        {
            "dock": "潮水声拍着码头，吊机的灯在水面上晃。",
            "workshop": "排气管还温着，工具架上的扳手少了一把。",
            "bar": "电视声盖住桌上的低语。",
            "school": "山门开着，石阶上只有三滴血。",
            "valley": "药草的气味压住了血腥。",
            "town": "青石镇夜里没有灯。",
            "default": "空气里没有新的消息。",
        },
    )
    _write(
        genre / "lexicon" / "common.json",
        {
            "interruption": ["{character}没能动手，{reason}。"],
            "fallback": "{character}在{location}停下，四周没有新的动静。",
            "objects": ["工具架", "油桶盖", "便签"],
            "times": ["早", "晚"],
        },
    )
    _write(
        genre / "lexicon" / "details.json",
        {
            "workshop": "墙角的油桶盖没有拧紧。",
            "dock": "潮水拍着桩脚。",
            "default": "空气里没有新的消息。",
        },
    )
    _write(
        genre / "lexicon" / "place_props.json",
        {
            "dock": ["集装箱", "吊机", "浮标", "缆桩"],
            "workshop": ["工具架", "油桶盖", "举升机", "工作台的抽屉"],
            "bar": ["酒瓶", "电视"],
            "apartment": ["抽屉", "床"],
            "school": ["石阶", "断剑"],
            "default": ["柜台", "抽屉", "货架"],
        },
    )


def _write_stack(
    root: Path,
    stack_id: str,
    meta: dict[str, Any],
    world: dict[str, Any],
    characters: list[dict[str, Any]],
    trees: list[dict[str, Any]],
    narrative: dict[str, Any] | None = None,
    recipe: dict[str, Any] | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    genre = root / "genres" / stack_id
    _write(
        root / "stacks" / f"{stack_id}.json",
        {
            "name": meta["name"],
            "config_stack": {
                "layers": [
                    {"name": "global", "path": "../global", "required": True},
                    {"name": "genre", "path": f"../genres/{stack_id}", "required": True},
                ],
                "merge_strategy": {"arrays": "append", "objects": "deep_merge", "scalars": "override"},
            },
        },
    )
    _write(genre / "meta.json", meta)
    _write(genre / "world.json", world)
    _write(genre / "characters.json", {"characters": characters})
    _write(genre / "actions.json", {"action_profiles": ACTIONS})
    _write(genre / "behavior_trees.json", {"trees": trees})
    _write(genre / "narrative.json", narrative or _narrative())
    _write(genre / "recipe.json", recipe or _recipe())
    _write(genre / "style_profiles.json", _styles())
    _write_templates(genre)
    for filename, data in (extra or {}).items():
        _write(genre / filename, data)


def write_content(root: Path) -> None:
    meta, world, characters, trees = _noir()
    _write_stack(root, "noir", meta, world, characters, trees, _narrative_extras())
    _write(
        root / "genres" / "noir" / "arcs.json",
        {"arcs": [{"id": "arc_daughter", "name": "第三码头", "range": [1, 8]}]},
    )
    _write(
        root / "genres" / "noir" / "foreshadowing.json",
        {
            "foreshadowing": [
                {
                    "id": "fs_daughter_location",
                    "content": "老周的女儿在第三码头 K-7742 集装箱",
                    "planted_chapter": 1,
                    "planted_by": "investigate",
                    "reap_in_arc": "arc_daughter",
                    "deadline_chapter": 8,
                    "candidate_actions": ["confront_with_information", "investigate"],
                    "status": "pending",
                }
            ]
        },
    )

    wuxia_meta, wuxia_world, wuxia_characters, wuxia_trees = _wuxia()
    _write_stack(root, "wuxia", wuxia_meta, wuxia_world, wuxia_characters, wuxia_trees)

    infinite_meta, infinite_world, infinite_characters, infinite_trees = _infinite()
    _write_stack(
        root,
        "infinite",
        infinite_meta,
        infinite_world,
        infinite_characters,
        infinite_trees,
        extra={
            "instances.json": {
                "instances": [
                    {
                        "instance_id": "inst_hospital",
                        "instance_name": "急诊大厅",
                        "difficulty": 1,
                        "world_rules": {
                            "map": {"locations": {"急诊大厅": {"connections": {}}}},
                            "boss": {"defeat_condition": {"path": "current_chapter", "op": ">=", "value": 1}},
                        },
                        "reward": {"base": {"points": 100}},
                    }
                ]
            }
        },
    )

    urban_meta, urban_world, urban_characters, urban_trees = _urban()
    _write_stack(root, "urban", urban_meta, urban_world, urban_characters, urban_trees, recipe=_recipe(growth=True))

    _write(root / "global" / "llm.json", {"renderer": "template"})
    _write(root / "global" / "visual.json", {"enabled": False, "inline_enabled": False})


ROOT = Path(tempfile.mkdtemp(prefix="novel-test-content-"))
write_content(ROOT)
