"""行为树引擎：目标绑定、禁忌过滤、权重与耗时。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.config.schemas import ActionProfile, BTNode
from novel_engine.core.action_categories import is_hostile, is_movement, is_social
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.conditions import ConditionContext, evaluate
from novel_engine.core.models import ActionResult, Goal
from novel_engine.core.rng import Rng
from novel_engine.decision.advisor import DecisionAdvisor
from novel_engine.decision.goals import GoalSystem
from novel_engine.decision.memory import MemorySystem
from novel_engine.decision.needs import NeedSystem
from novel_engine.decision.power import PowerSystem
from novel_engine.errors import DecisionError
from novel_engine.tuning.bandit import LinearContextualBandit
from novel_engine.tuning.schemas import TuningConfig


@dataclass
class _Context:
    character_id: str
    scene: dict[str, Any]
    dominant: Goal | None
    constraints: list[Goal]
    forbidden: set[str]
    npc: bool = False
    actions: list[ActionResult] = field(default_factory=list)


class BehaviorTreeEngine:
    def __init__(
        self,
        bundle: ConfigBundle,
        blackboard: Blackboard,
        goals: GoalSystem,
        needs: NeedSystem,
        memory: MemorySystem,
        power_system: PowerSystem,
        narrative: Any = None,
        world_map: Any = None,
        rng: Rng | None = None,
        tuning: TuningConfig | None = None,
        bandit: LinearContextualBandit | None = None,
        advisor: DecisionAdvisor | None = None,
    ) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._goals = goals
        self._needs = needs
        self._memory = memory
        self._power_system = power_system
        self._narrative = narrative
        self._world_map = world_map
        self._rng = rng or Rng()
        self._tuning = tuning or TuningConfig()
        self._bandit = bandit
        self._advisor = advisor
        self._interactive_mode = False
        self._relations = None

    def bind_relations(self, relations: Any) -> None:
        self._relations = relations

    @property
    def interactive_mode(self) -> bool:
        return self._interactive_mode

    @interactive_mode.setter
    def interactive_mode(self, enabled: bool) -> None:
        self._interactive_mode = bool(enabled)

    def run(
        self,
        tree_id: str,
        character_id: str,
        dominant_goal: Goal | None,
        constraints: list[Goal],
        blackboard: Blackboard | None = None,
        max_actions: int = 1,
    ) -> list[ActionResult]:
        board = blackboard or self._blackboard
        tree = self._bundle.tree(tree_id)
        root_name = tree.default_root
        if dominant_goal and dominant_goal.id in tree.goal_bindings:
            root_name = tree.goal_bindings[dominant_goal.id]
        root = tree.roots.get(root_name)
        if root is None:
            raise DecisionError(f"行为树 {tree_id} 的根节点不存在：{root_name}")
        scene = board.scene()
        context = _Context(
            character_id=character_id,
            scene=scene,
            dominant=dominant_goal,
            constraints=constraints,
            forbidden=self._forbidden(constraints, dominant_goal),
        )
        success, actions = self._run_node(root, context)
        if not success or not actions:
            raise DecisionError(f"行为树 {tree_id} 没有产出动作")
        return actions[:max_actions]

    def run_for(
        self,
        character_id: str,
        dominant_goal: Goal | None,
        constraints: list[Goal],
        max_actions: int = 1,
    ) -> list[ActionResult]:
        character = self._bundle.character(character_id)
        if character.behavior_tree_id:
            return self.run(
                character.behavior_tree_id,
                character_id,
                dominant_goal,
                constraints,
                max_actions=max_actions,
            )
        forbidden = self._forbidden(constraints, dominant_goal)
        children = [
            BTNode(
                type="Action",
                action_id=action_id,
                weight=1.0,
                base_duration=profile.base_duration,
            )
            for action_id, profile in self._bundle.actions.items()
            if not profile.target and not profile.target_role and profile.category not in forbidden
        ]
        if not children:
            return []
        root = BTNode(type="WeightedRandom", name="npc_default", children=children)
        context = _Context(
            character_id=character_id,
            scene=self._blackboard.scene(),
            dominant=dominant_goal,
            constraints=constraints,
            forbidden=forbidden,
            npc=True,
        )
        success, actions = self._run_node(root, context)
        return actions[:max_actions] if success else []

    def run_category(
        self,
        character_id: str,
        dominant_goal: Goal | None,
        constraints: list[Goal],
        category: str,
        max_actions: int = 1,
    ) -> list[ActionResult]:
        if not category:
            return []
        children = [
            BTNode(type="Action", action_id=action_id, weight=1.0, base_duration=profile.base_duration)
            for action_id, profile in self._bundle.actions.items()
            if profile.category == category
        ]
        if not children:
            return []
        root = BTNode(type="WeightedRandom", name="situation", children=children)
        context = _Context(
            character_id=character_id,
            scene=self._blackboard.scene(),
            dominant=dominant_goal,
            constraints=constraints,
            forbidden=self._forbidden(constraints, dominant_goal),
            npc=character_id != self._bundle.meta.protagonist,
        )
        success, actions = self._run_node(root, context)
        return actions[:max_actions] if success else []

    def run_action(
        self,
        action_id: str,
        character_id: str,
        dominant_goal: Goal | None,
        constraints: list[Goal],
        blackboard: Blackboard | None = None,
    ) -> ActionResult:
        board = blackboard or self._blackboard
        profile = self._bundle.action(action_id)
        context = _Context(
            character_id=character_id,
            scene=board.scene(),
            dominant=dominant_goal,
            constraints=constraints,
            forbidden=self._forbidden(constraints, dominant_goal),
        )
        if profile.category in context.forbidden:
            raise DecisionError(f"动作 {action_id} 被目标禁忌禁止")
        node = BTNode(type="Action", action_id=action_id, base_duration=profile.base_duration)
        return self._build_action(node, profile, context)

    def _run_node(self, node: BTNode, context: _Context) -> tuple[bool, list[ActionResult]]:
        if node.type == "GoalSelector":
            root_name = node.goal_binding
            if not root_name and context.dominant:
                tree = self._bundle.tree(self._bundle.character(context.character_id).behavior_tree_id or "")
                root_name = tree.goal_bindings.get(context.dominant.id, tree.default_root)
            if not root_name:
                return False, []
            tree = self._bundle.tree(self._bundle.character(context.character_id).behavior_tree_id or "")
            root = tree.roots.get(root_name)
            return self._run_node(root, context) if root else (False, [])

        if node.type == "Selector":
            for child in node.children:
                success, actions = self._run_node(child, context)
                if success:
                    return True, actions
            return False, []

        if node.type == "Sequence":
            actions: list[ActionResult] = []
            for child in node.children:
                success, child_actions = self._run_node(child, context)
                if not success:
                    return False, []
                actions.extend(child_actions)
            return True, actions

        if node.type == "Condition":
            condition = node.condition
            if condition is None:
                return False, []
            return evaluate(condition, self._condition_context(context)), []

        if node.type == "Action":
            if not node.action_id:
                return False, []
            profile = self._bundle.action(node.action_id)
            if profile.category in context.forbidden:
                return False, []
            action = self._build_action(node, profile, context)
            context.actions.append(action)
            return True, [action]

        if node.type == "WeightedRandom":
            return self._run_weighted(node, context)

        if node.type == "Loop":
            actions: list[ActionResult] = []
            for _ in range(node.max_iterations):
                if not node.children:
                    break
                success, child_actions = self._run_node(node.children[0], context)
                if not success:
                    break
                actions.extend(child_actions)
            return bool(actions), actions

        return False, []

    def _run_weighted(self, node: BTNode, context: _Context) -> tuple[bool, list[ActionResult]]:
        if node.interactive and self._interactive_mode:
            choices = self._interactive_choices(node)
            if choices:
                return True, [
                    ActionResult(
                        action_id="__choice__",
                        character_id=context.character_id,
                        category="choice",
                        scene=dict(context.scene),
                        metadata={
                            "choices": choices,
                            "prompt": node.interactive_prompt,
                            "interactive": True,
                        },
                    )
                ]
        if self._advisor is not None and self._advisor.enabled:
            chosen = self._advisor_choice(node, context)
            if chosen is not None:
                success, actions = self._run_node(chosen, context)
                if success:
                    return True, actions
        available = [
            child
            for child in node.children
            if child.type != "Action" or not child.action_id or not self._hard_blocked(child, context)
        ]
        if not available:
            available = list(node.children)
        candidates: list[tuple[float, BTNode]] = []
        for child in available:
            weight = self._weight(child, context)
            candidates.append((weight, child))
        positive = [item for item in candidates if item[0] > 0]
        remaining = positive or candidates
        while remaining:
            chosen = self._rng.weighted_choice((item[1], item[0]) for item in remaining)
            remaining = [item for item in remaining if item[1] is not chosen]
            success, actions = self._run_node(chosen, context)
            if success:
                return True, actions
        return False, []

    def _advisor_choice(self, node: BTNode, context: _Context) -> BTNode | None:
        if self._advisor is None:
            return None
        if any(child.type != "Action" or not child.action_id for child in node.children):
            return None
        actions = [child for child in node.children if not self._hard_blocked(child, context)]
        if len(actions) < 2:
            return None
        actions = actions[: self._tuning.decision.max_options]
        options = {child.action_id: self._advisor_description(child, context) for child in actions}
        state = self._advisor_state(context)
        evaluation = self._advisor.evaluate(
            state,
            options,
            "主角下一步应该采取哪个动作？结合主导目标、约束、需求、场景、近期动作与在场人物。",
            {
                "chapter": int(self._blackboard.get("current_chapter", 1) or 1),
                "step": len(self._blackboard.get("action_history", []) or []),
            },
        )
        if not evaluation.use or evaluation.decision is None:
            return None
        return next((child for child in actions if child.action_id == evaluation.decision.choice), None)

    def _hard_blocked(self, node: BTNode, context: _Context) -> bool:
        profile = self._bundle.action(node.action_id or "")
        if profile.category in context.forbidden:
            return True
        tuning = self._tuning.action
        chapter = int(self._blackboard.get("current_chapter", 1) or 1)
        history_key = "npc_action_history" if context.npc else "action_history"
        history = [
            item
            for item in (self._blackboard.get(history_key, []) or [])
            if (item.get("metadata") or {}).get("chapter") == chapter
        ]
        if sum(1 for item in history if item.get("action_id") == node.action_id) >= tuning.chapter_hard_limit:
            return True
        return sum(1 for item in history if item.get("category") == profile.category) >= tuning.category_hard_limit

    def _advisor_description(self, node: BTNode, context: _Context) -> str:
        profile = self._bundle.action(node.action_id or "")
        prior = self._base_weight(node, context)
        return (
            f"{profile.label or node.action_id}；类别 {profile.category}；"
            f"标签 {'、'.join(profile.tags) or '无'}；引擎先验 {prior:.2f}"
        )

    def _advisor_state(self, context: _Context) -> dict[str, Any]:
        current = self._blackboard.current(context.character_id)
        history = list(self._blackboard.get("action_history", []) or [])
        return {
            "protagonist": self._blackboard.name(context.character_id),
            "location": current.get("location", ""),
            "goal": context.dominant.statement if context.dominant else "",
            "constraints": [goal.statement for goal in context.constraints],
            "needs": [
                {"id": need.id, "value": need.value} for need in self._needs.get_urgent_needs(context.character_id)
            ],
            "items": current.get("items", []),
            "participants": context.scene.get("participants", []),
            "tension": context.scene.get("tension", 0.5),
            "recent_actions": [item.get("action_id") for item in history[-5:]],
            "chapter": int(self._blackboard.get("current_chapter", 1) or 1),
        }

    def _interactive_choices(self, node: BTNode) -> list[dict[str, Any]]:
        choices: list[dict[str, Any]] = []
        for child in node.children:
            if child.type != "Action" or not child.action_id:
                continue
            profile = self._bundle.action(child.action_id)
            choices.append(
                {
                    "action_id": child.action_id,
                    "label": child.name or profile.label or child.action_id,
                    "weight": child.weight,
                }
            )
        return choices

    def _weight(self, node: BTNode, context: _Context) -> float:
        if node.type != "Action" or not node.action_id:
            return node.weight
        weight = self._base_weight(node, context)
        if weight <= 0:
            return 0.0
        weight *= self._rng.uniform(1.0 - self._tuning.action.random_spread, 1.0 + self._tuning.action.random_spread)
        return max(0.01, weight)

    def _base_weight(self, node: BTNode, context: _Context) -> float:
        if node.type != "Action" or not node.action_id:
            return node.weight
        profile = self._bundle.action(node.action_id)
        items = self._blackboard.items(context.character_id)
        if any(item not in items for item in profile.required_items):
            return 0.0
        tuning = self._tuning.action
        weight = node.weight
        if context.dominant:
            affinity = float(profile.goal_affinity.get(context.dominant.id, 1.0))
            weight *= affinity
            if context.npc and affinity > 0:
                weight *= 1.5
        preferred = str(context.scene.get("situation_category", "") or "")
        if preferred and profile.category == preferred:
            weight *= self._bundle.narrative.scene_settings.situation_boost
        urgent = self._needs.get_urgent_needs(context.character_id)
        for need in urgent:
            if profile.category in need.satisfy:
                weight *= tuning.need_boost
                if need.value <= float((need.threshold or {}).get("critical", 15)):
                    weight *= tuning.critical_boost
        recent = list(self._blackboard.get("action_history", []) or [])[-tuning.repeat_window :]
        repeats = sum(1 for item in recent if item.get("action_id") == node.action_id)
        weight *= max(tuning.repeat_floor, 1.0 - tuning.repeat_penalty * repeats)
        weight *= self._chapter_factor(node.action_id, profile, context)
        weight *= self._relation_factor(node, profile, context)
        if not context.npc:
            weight *= self._adjustment_factor(node.action_id, profile)
            if str(self._blackboard.get("current_beat_action", "") or "") == node.action_id:
                weight *= 2.2
            if self._bandit is not None:
                weight *= self._bandit.factor(node.action_id, self._bandit_features(node, profile, context))
            if self._narrative:
                chapter = int(self._blackboard.get("current_chapter", 1) or 1)
                weight *= 1.0 + self._narrative.get_action_motif_urgency(node.action_id, profile.tags, chapter)
        return max(0.01, weight)

    def _relation_factor(self, node: BTNode, profile: ActionProfile, context: _Context) -> float:
        if self._relations is None:
            return 1.0
        target = node.params.get("target") or profile.target
        if not target or target not in self._bundle.characters:
            return 1.0
        strength = self._relations.strength(context.character_id, str(target))
        hostile = is_hostile(profile.category) or "hostile" in profile.tags
        social = is_social(profile.category) or "social" in profile.tags
        if hostile:
            if strength < -30:
                return 1.4
            if strength > 30:
                return 0.7
        if social:
            if strength > 30:
                return 1.3
            if strength < -30:
                return 0.8
        return 1.0

    def _is_present(self, character_id: str, location: str) -> bool:
        if not location:
            return False
        current = self._blackboard.get(f"characters.{character_id}.current.location", "")
        return str(current or "") == location

    def _bandit_features(self, node: BTNode, profile: ActionProfile, context: _Context) -> list[float]:
        tuning = self._tuning.action
        goal_affinity = float(profile.goal_affinity.get(context.dominant.id, 1.0)) if context.dominant else 1.0
        urgent = self._needs.get_urgent_needs(context.character_id)
        need_urgency = max((1.0 - need.value / 100.0 for need in urgent), default=0.0)
        history = list(self._blackboard.get("action_history", []) or [])
        recent = history[-tuning.repeat_window :]
        repeats = sum(1 for item in recent if item.get("action_id") == node.action_id) / max(1, len(recent))
        chapter = int(self._blackboard.get("current_chapter", 1) or 1)
        chapter_actions = [item for item in history if (item.get("metadata") or {}).get("chapter") == chapter]
        category_count = sum(1 for item in chapter_actions if item.get("category") == profile.category)
        category_ratio = category_count / max(1, len(chapter_actions))
        motif = 1.0
        if self._narrative:
            motif = self._narrative.get_action_motif_urgency(node.action_id, profile.tags, chapter)
        return [
            1.0,
            min(1.0, goal_affinity / 2.0),
            need_urgency,
            repeats,
            category_ratio,
            min(1.0, max(0.0, motif - 1.0)),
            min(1.0, node.weight / 5.0),
        ]

    def _adjustment_factor(self, action_id: str, profile: ActionProfile) -> float:
        tuning = self._tuning.action
        factor = 1.0
        for adjustment in self._blackboard.get("weight_adjustments", []) or []:
            key, _, value = str(adjustment.get("match", "")).partition("=")
            multiply = float(adjustment.get("multiply", 1.0) or 1.0)
            matched = (
                (key == "action_id" and value == action_id)
                or (key == "action_tag" and value in profile.tags)
                or (key == "category" and value == profile.category)
            )
            if matched:
                factor *= multiply
        return max(tuning.adjustment_min, min(tuning.adjustment_max, factor))

    def _chapter_factor(self, action_id: str, profile: ActionProfile, context: _Context) -> float:
        tuning = self._tuning.action
        chapter = int(self._blackboard.get("current_chapter", 1) or 1)
        history_key = "npc_action_history" if context.npc else "action_history"
        history = [
            item
            for item in (self._blackboard.get(history_key, []) or [])
            if (item.get("metadata") or {}).get("chapter") == chapter
        ]
        action_count = sum(1 for item in history if item.get("action_id") == action_id)
        category_count = sum(1 for item in history if item.get("category") == profile.category)
        factor = 1.0
        if action_count >= tuning.chapter_hard_limit:
            factor *= tuning.chapter_hard_factor
        elif action_count >= tuning.chapter_soft_limit:
            factor *= tuning.chapter_soft_factor
        if category_count >= tuning.category_hard_limit:
            factor *= tuning.category_hard_factor
        elif category_count >= tuning.category_soft_limit:
            factor *= tuning.category_soft_factor
        if is_movement(profile.category) and category_count >= tuning.movement_limit:
            factor *= 0.25
        if profile.category == "investigation" and category_count >= tuning.clue_limit:
            factor *= 0.3
        return factor

    def _build_action(self, node: BTNode, profile: ActionProfile, context: _Context) -> ActionResult:
        character = self._blackboard.character(context.character_id)
        current = character.get("current", {})
        current_location = str(current.get("location", ""))
        target_id = node.params.get("target") or profile.target
        if target_id in self._bundle.characters and not self._is_present(str(target_id), current_location):
            target_id = None
        scene_target = str(context.scene.get("target", "") or "")
        if not target_id and scene_target and self._is_present(scene_target, current_location):
            target_id = scene_target
        if not target_id and profile.target_role and self._world_map:
            for candidate in self._world_map.get_present_characters(current_location):
                if (
                    candidate in self._bundle.characters
                    and self._bundle.character(candidate).role == profile.target_role
                ):
                    target_id = candidate
                    break
        target_name = ""
        if target_id:
            target_name = str(self._blackboard.get(f"characters.{target_id}.name", target_id))
        target_name = target_name or "对方"
        destination = node.params.get("destination") or context.scene.get("destination")
        if is_movement(profile.category) and (not destination or destination == current_location):
            neighbors = self._world_map.neighbors(current_location) if self._world_map else {}
            destination = next((name for name in neighbors if name != current_location), "")
        params = {
            "char": character.get("name", context.character_id),
            "target": target_name,
            "from": current.get("location", ""),
            "to": destination or "",
            "destination": destination or "",
            **node.params,
        }
        base_duration = int(node.base_duration or profile.base_duration)
        actual = self._duration(profile, base_duration, context, destination)
        return ActionResult(
            action_id=node.action_id or "",
            character_id=context.character_id,
            params=params,
            style_tags=list(node.style_tags or profile.tags),
            base_duration=base_duration,
            actual_duration=actual,
            category=profile.category,
            render_mode=profile.render_mode,
            triggers_dialogue_manager=profile.triggers_dialogue_manager,
            triggers_rule_check=profile.triggers_rule_check,
            target_id=target_id,
            scene=dict(context.scene),
            metadata={
                "goal_id": context.dominant.id if context.dominant else None,
                "forbidden": sorted(context.forbidden),
                "bandit_features": self._bandit_features(node, profile, context),
            },
        )

    def _duration(self, profile: ActionProfile, base: int, context: _Context, destination: str | None) -> int:
        distance = 1.0
        if is_movement(profile.category) and destination and self._world_map:
            current = self._blackboard.get(f"characters.{context.character_id}.current.location", "")
            distance = max(1.0, float(self._world_map.distance(current, destination) or 1))
        state = 1.0
        statuses = self._blackboard.get(f"characters.{context.character_id}.current.status_effects", []) or []
        for status, multiplier in (self._bundle.world.status_duration_modifiers or {}).items():
            if status in statuses:
                state *= multiplier
        urgency = 1.0
        if context.dominant and context.dominant.urgency >= 80:
            urgency = 0.8
        actual = base * distance * state * urgency
        return int(max(profile.min_duration, min(profile.max_duration, round(actual))))

    def _condition_context(self, context: _Context) -> ConditionContext:
        return ConditionContext(
            blackboard=self._blackboard,
            character_id=context.character_id,
            scene=context.scene,
            power_system=self._power_system,
            narrative=self._narrative,
            goals=self._goals,
            needs=self._needs,
            memory=self._memory,
        )

    @staticmethod
    def _forbidden(constraints: list[Goal], dominant: Goal | None) -> set[str]:
        forbidden: set[str] = set()
        for goal in [*constraints, *([dominant] if dominant else [])]:
            forbidden.update(goal.taboo)
        return forbidden
