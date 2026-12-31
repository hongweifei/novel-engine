"""类型包校验：在生成之前报告模板、词库、动作与地点的缺口。"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.action_categories import RESERVED
from novel_engine.world.occlusion import MEDIUMS
from novel_engine.world.perception import BASE_SCENT_TYPES

PLACEHOLDER = re.compile(r"\{([^{}]+)\}")


@dataclass
class GenreIssue:
    level: str
    code: str
    message: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class GenreReport:
    stack: str
    issues: list[GenreIssue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(item.level == "error" for item in self.issues)

    def to_dict(self) -> dict[str, Any]:
        return {
            "stack": self.stack,
            "ok": self.ok,
            "issues": [item.to_dict() for item in self.issues],
        }


def validate_bundle(bundle: ConfigBundle) -> GenreReport:
    report = GenreReport(stack=bundle.stack_id)
    pools = {key.split(":", 1)[0] for key in bundle.templates}
    for action_id, action in bundle.actions.items():
        if action.default_template_pool and action.default_template_pool not in pools:
            report.issues.append(
                GenreIssue("error", "missing_pool", f"动作 {action_id} 的模板池 {action.default_template_pool} 不存在")
            )
        if action.category not in RESERVED:
            report.issues.append(
                GenreIssue(
                    "warning",
                    "custom_action_category",
                    f"动作 {action_id} 的类别 {action.category} 不是保留类别，引擎按普通动作处理",
                )
            )
        for effect in action.completion_effects:
            if effect.type == "plant_belief" and (not effect.key or not effect.target):
                report.issues.append(
                    GenreIssue(
                        "warning",
                        "incomplete_belief_effect",
                        f"动作 {action_id} 的 belief 效果缺少目标或对象",
                    )
                )
    for tree in bundle.trees.values():
        for root in tree.roots.values():
            for node in _nodes(root):
                if node.type == "Action" and node.action_id and node.action_id not in bundle.actions:
                    report.issues.append(
                        GenreIssue("error", "missing_action", f"行为树 {tree.id} 引用了不存在的动作 {node.action_id}")
                    )
    location_types = {item.type for item in bundle.world.world_map.locations.values()}
    location_names = set(bundle.world.world_map.locations)
    category_ids = {category.id for category in bundle.world.goal_categories}
    faction_ids = {faction.id for faction in bundle.world.factions}
    for faction in bundle.world.factions:
        for other in faction.stance:
            if other not in faction_ids:
                report.issues.append(
                    GenreIssue("error", "unknown_faction", f"阵营 {faction.id} 的关系对象 {other} 不存在")
                )
        for location in faction.territory:
            if location not in location_names:
                report.issues.append(
                    GenreIssue("warning", "unknown_territory", f"阵营 {faction.id} 的领地 {location} 不在世界地图里")
                )
    base_scents = set(BASE_SCENT_TYPES)
    configured_scents = set(bundle.world.perception.get("scent_types", base_scents))
    for scent in configured_scents - base_scents:
        report.issues.append(GenreIssue("error", "unknown_scent", f"世界配置包含未知气味 {scent}"))
    allowed_scents = base_scents | set(bundle.world.perception.get("custom_scent_types", []))
    resource_ids = {resource.id for resource in bundle.world.resources}
    if len(resource_ids) != len(bundle.world.resources):
        report.issues.append(GenreIssue("error", "duplicate_resource", "资源编号重复"))
    goal_ids = {goal.id for character in bundle.characters.values() for goal in character.goals}
    for resource in bundle.world.resources:
        target_goal = str((resource.on_critical or {}).get("goal_id", ""))
        if target_goal and target_goal not in goal_ids:
            report.issues.append(
                GenreIssue(
                    "warning",
                    "unknown_resource_goal",
                    f"资源 {resource.id} 的临界目标 {target_goal} 不存在",
                )
            )
    intent_ids = {rule.id for rule in bundle.world.intent_rules}
    if len(intent_ids) != len(bundle.world.intent_rules):
        report.issues.append(GenreIssue("error", "duplicate_intent_rule", "意图规则编号重复"))
    for category_id in bundle.world.intent_learning.labels:
        if category_id not in category_ids:
            report.issues.append(
                GenreIssue(
                    "warning",
                    "unknown_intent_label_category",
                    f"意图学习标签的目标类别 {category_id} 未声明",
                )
            )
    economy = bundle.world.economy
    if economy.enabled:
        if not economy.currency:
            report.issues.append(GenreIssue("error", "missing_currency", "经济系统缺少货币资源"))
        elif economy.currency not in resource_ids:
            report.issues.append(GenreIssue("error", "unknown_currency", f"经济货币 {economy.currency} 不是已声明资源"))
        for resource_id in economy.prices:
            if resource_id not in resource_ids:
                report.issues.append(
                    GenreIssue("error", "unknown_priced_resource", f"经济价格里的资源 {resource_id} 未声明")
                )
        for location in economy.stock_locations:
            if location not in location_names:
                report.issues.append(
                    GenreIssue("warning", "unknown_stock_location", f"经济库存地点 {location} 不在世界地图里")
                )
        for recipe in economy.production:
            if recipe.location and recipe.location not in economy.stock_locations:
                report.issues.append(
                    GenreIssue(
                        "warning",
                        "production_location_not_stocked",
                        f"生产 {recipe.id} 的地点 {recipe.location} 未声明为库存地点",
                    )
                )
            for resource_id in list(recipe.inputs) + list(recipe.outputs):
                if resource_id not in resource_ids and resource_id not in economy.prices:
                    report.issues.append(
                        GenreIssue(
                            "warning",
                            "unknown_production_resource",
                            f"生产 {recipe.id} 的资源 {resource_id} 未声明",
                        )
                    )
        merchant_characters = [merchant.character for merchant in economy.merchants]
        if len(set(merchant_characters)) != len(merchant_characters):
            report.issues.append(GenreIssue("error", "duplicate_merchant", "同一角色被声明为多个商人"))
        for merchant in economy.merchants:
            if merchant.character not in bundle.characters:
                report.issues.append(
                    GenreIssue(
                        "error",
                        "unknown_merchant",
                        f"商人 {merchant.character} 不在角色列表里",
                    )
                )
            for resource_id in merchant.resources:
                if resource_id not in resource_ids and resource_id not in economy.prices:
                    report.issues.append(
                        GenreIssue(
                            "warning",
                            "unknown_merchant_resource",
                            f"商人 {merchant.character} 补货的资源 {resource_id} 未声明",
                        )
                    )
    axis_ids = {axis.id for axis in bundle.world.relation_axes}
    for action in bundle.actions.values():
        for effect in action.completion_effects:
            if effect.axis and effect.axis not in axis_ids:
                report.issues.append(
                    GenreIssue(
                        "warning",
                        "unknown_relation_axis",
                        f"动作的关系轴线 {effect.axis} 未在 world.relation_axes 声明",
                    )
                )
    visual = bundle.visual
    if visual.prompting == "tags":
        tagging = visual.tagging
        missing = [
            source for source in tagging.sources if source not in tagging.mapping and source not in tagging.fallback
        ]
        if missing:
            report.issues.append(
                GenreIssue(
                    "error",
                    "tag_mapping_missing",
                    f"标签式配图缺少词表：{'、'.join(missing)}；请在 visual.tagging.mapping 或 fallback 中补齐",
                )
            )
    if visual.assist:
        template = visual.assist_template
        if "{prompt}" not in template or "{task}" not in template:
            report.issues.append(
                GenreIssue(
                    "error",
                    "assist_template_invalid",
                    "配图辅助模板必须同时包含 {prompt} 与 {task}",
                )
            )
        if "visual" not in bundle.llm.tasks:
            report.issues.append(GenreIssue("warning", "assist_uses_default_model", "配图辅助未指定模型，跟随默认模型"))
    llm = bundle.llm
    if not llm.structured_capable:
        tuning = bundle.tuning
        if tuning.diagnosis.mode == "llm":
            report.issues.append(
                GenreIssue("error", "llm_structured_required", "续写模型无法输出结构化诊断，请把诊断模式改为 rules")
            )
        if tuning.readers.enabled:
            report.issues.append(
                GenreIssue("error", "llm_structured_required", "续写模型无法输出结构化读者意见，请关闭虚拟读者")
            )
        if tuning.editorial.enabled:
            report.issues.append(
                GenreIssue("error", "llm_structured_required", "续写模型无法输出结构化编辑意见，请关闭编辑评审")
            )
        if tuning.decision.mode != "off":
            report.issues.append(
                GenreIssue(
                    "error", "llm_structured_required", "续写模型无法输出结构化决策，请把决策模式改为 off 或 jev"
                )
            )
        if tuning.review.chapter_repair:
            report.issues.append(
                GenreIssue("error", "llm_structured_required", "续写模型无法执行章节重写，请关闭章节修复")
            )
    if llm.prompting == "demonstration" and not llm.continuation.suffix and not llm.continuation.demonstrations:
        report.issues.append(
            GenreIssue("warning", "continuation_without_anchor", "续写模式没有锚点，模型不知道从哪里开始写")
        )

    occluder_ids = [item.occluder_id for item in bundle.world.occluders]
    if len(set(occluder_ids)) != len(occluder_ids):
        report.issues.append(GenreIssue("error", "duplicate_occluder", "遮蔽体编号重复"))
    for occluder in bundle.world.occluders:
        if not occluder.occluder_id:
            report.issues.append(GenreIssue("error", "empty_occluder", "遮蔽体编号为空"))
        for medium, value in occluder.opacity.items():
            if medium not in MEDIUMS:
                report.issues.append(
                    GenreIssue("warning", "unknown_medium", f"遮蔽体 {occluder.occluder_id} 的介质 {medium} 未被识别")
                )
            if not 0.0 <= value <= 1.0:
                report.issues.append(
                    GenreIssue(
                        "error", "opacity_out_of_range", f"遮蔽体 {occluder.occluder_id} 的 {medium} 不透明度超出范围"
                    )
                )
        if occluder.drift is not None and not occluder.drift.path:
            report.issues.append(
                GenreIssue("error", "empty_drift_path", f"遮蔽体 {occluder.occluder_id} 的漂移路径为空")
            )
        if occluder.location and occluder.location not in location_names:
            report.issues.append(
                GenreIssue(
                    "warning",
                    "unknown_occluder_location",
                    f"遮蔽体 {occluder.occluder_id} 的所在地点 {occluder.location} 未在地图声明",
                )
            )
    weather = bundle.world.weather
    if weather.enabled:
        state_ids = {state.id for state in weather.states}
        if weather.start not in state_ids:
            report.issues.append(GenreIssue("error", "unknown_weather_start", f"天气初始状态 {weather.start} 未定义"))
        if len(state_ids) != len(weather.states):
            report.issues.append(GenreIssue("error", "duplicate_weather_state", "天气状态编号重复"))
    for character in bundle.characters.values():
        for scent in (character.perception or {}).get("scent_types", []) or []:
            if scent not in allowed_scents:
                report.issues.append(
                    GenreIssue(
                        "error",
                        "unknown_scent",
                        f"角色 {character.id} 的气味类型 {scent} 不在允许列表里",
                    )
                )
        if character.behavior_tree_id and character.behavior_tree_id not in bundle.trees:
            report.issues.append(GenreIssue("error", "missing_tree", f"角色 {character.id} 的行为树不存在"))
        if character.faction and character.faction not in faction_ids:
            report.issues.append(
                GenreIssue(
                    "error",
                    "unknown_character_faction",
                    f"角色 {character.id} 的阵营 {character.faction} 不存在",
                )
            )
        for goal in character.goals:
            if goal.category and goal.category not in category_ids:
                report.issues.append(
                    GenreIssue(
                        "error",
                        "unknown_goal_category",
                        f"目标 {goal.id} 的类别 {goal.category} 不在允许列表里",
                    )
                )
            for step in goal.plan_steps:
                if step.action and step.action not in bundle.actions:
                    report.issues.append(
                        GenreIssue(
                            "error",
                            "unknown_plan_action",
                            f"目标 {goal.id} 的计划动作 {step.action} 不存在",
                        )
                    )
            for key in goal.scene_goals_by_location:
                if key not in location_types:
                    report.issues.append(
                        GenreIssue(
                            "warning", "unknown_location_type", f"目标 {goal.id} 的地点类型 {key} 不在世界地图里"
                        )
                    )
    for entry in bundle.templates.values():
        for text in (entry.template, *entry.variants):
            for name in PLACEHOLDER.findall(text):
                if name not in entry.variables:
                    report.issues.append(
                        GenreIssue("error", "missing_variable", f"模板 {entry.template_id} 缺少变量 {name}")
                    )
    for location_type, category in bundle.world.location_lexicon.items():
        if f"scene_atmospheres:{category}" not in bundle.lexicon:
            report.issues.append(
                GenreIssue("warning", "missing_atmosphere", f"地点类型 {location_type} 的场景氛围 {category} 不存在")
            )
        if f"place_props:{location_type}" not in bundle.lexicon and "place_props:default" not in bundle.lexicon:
            report.issues.append(GenreIssue("warning", "missing_props", f"地点类型 {location_type} 没有可用物件池"))
    return report


def _nodes(node: Any) -> list[Any]:
    result = [node]
    for child in node.children:
        result.extend(_nodes(child))
    return result
