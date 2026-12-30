"""无限流实例系统：Hub 过渡、实例生成、结算与跨实例状态迁移。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.config.schemas import InstanceTemplateConfig
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.rng import Rng


class InstanceSystem:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard, rng: Rng | None = None) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._rng = rng or Rng()

    def generate_instance(self, difficulty: int, history: list[str]) -> dict[str, Any]:
        from novel_engine.core.conditions import ConditionContext, evaluate

        context = ConditionContext(blackboard=self._blackboard, character_id=self._bundle.meta.protagonist)
        candidates = [
            item
            for item in self._bundle.instances.values()
            if abs(item.difficulty - difficulty) <= 1
            and item.instance_id not in history[-3:]
            and (item.entry_condition is None or evaluate(item.entry_condition, context))
        ]
        if not candidates:
            candidates = [
                item
                for item in self._bundle.instances.values()
                if item.entry_condition is None or evaluate(item.entry_condition, context)
            ]
        if not candidates:
            candidates = list(self._bundle.instances.values())
        if not candidates:
            return {}
        template = self._rng.choice(candidates)
        return self._instantiate(template, difficulty)

    def enter_instance(self, instance: dict[str, Any], blackboard: Blackboard) -> None:
        blackboard.set("instance", instance)
        blackboard.set("instance.status", "active")
        world_rules = instance.get("world_rules", {}) or {}
        locations = (world_rules.get("map", {}) or {}).get("locations", {}) or {}
        blackboard.set("instance.locations", locations)
        blackboard.set("instance.entered_chapter", int(blackboard.get("current_chapter", 1) or 1))
        blackboard.set("flags.core_destroyed", False)
        blackboard.set("flags.hidden_rule_discovered", False)
        blackboard.set("flags.instance_cleared", False)
        blackboard.set("flags.instance_failed", False)
        for rule in world_rules.get("hidden_rules", []) or []:
            rule_id = str(rule.get("id", "") or "")
            if rule_id:
                blackboard.set(f"flags.{rule_id}_discovered", False)
                blackboard.set(f"flags.{rule_id}_clues", 0)
        protagonist = self._bundle.meta.protagonist
        if locations:
            blackboard.set(f"characters.{protagonist}.current.location", next(iter(locations)))
        for npc in world_rules.get("npcs", []) or []:
            npc_id = str(npc.get("id", "") or "")
            if not npc_id:
                continue
            blackboard.set(
                f"characters.{npc_id}",
                {
                    "name": npc.get("name", npc_id),
                    "role": "npc",
                    "tier": int(npc.get("tier", 1) or 1),
                    "current": {
                        "hp": 100,
                        "location": next(iter(locations), ""),
                        "items": [],
                        "status_effects": [],
                    },
                    "persistent": {},
                    "known": {},
                    "goals": {},
                    "needs": {},
                },
            )
        boss = world_rules.get("boss") or {}
        boss_id = str(boss.get("id", "") or "")
        if boss_id:
            blackboard.set(
                f"characters.{boss_id}",
                {
                    "name": boss.get("name", boss_id),
                    "role": "antagonist",
                    "tier": int(boss.get("tier", 3) or 3),
                    "current": {
                        "hp": 100,
                        "location": next(iter(locations), ""),
                        "items": [],
                        "status_effects": [],
                    },
                    "persistent": {},
                    "known": {},
                    "goals": {},
                    "needs": {},
                },
            )
            blackboard.set("scene.target", boss_id)
        blackboard.set("flags.power_sealed", world_rules.get("power_restriction") == "all_powers_sealed")
        blackboard.set("flags.in_instance", True)

    def settle(self, instance: dict[str, Any], result: str, blackboard: Blackboard) -> dict[str, Any]:
        reward = self._reward(instance, result, blackboard)
        blackboard.set("instance.status", result)
        blackboard.set("instance.reward", reward)
        blackboard.set("flags.in_instance", False)
        blackboard.set("flags.power_sealed", False)
        blackboard.set("points", int(blackboard.get("points", 0) or 0) + int(reward.get("points", 0) or 0))
        for npc in (instance.get("world_rules", {}) or {}).get("npcs", []) or []:
            npc_id = str(npc.get("id", "") or "")
            if npc_id:
                blackboard.delete(f"characters.{npc_id}")
        boss_id = str(((instance.get("world_rules", {}) or {}).get("boss") or {}).get("id", "") or "")
        if boss_id:
            blackboard.delete(f"characters.{boss_id}")
        completed = int(blackboard.get("instances_completed", 0) or 0)
        if result == "success":
            completed += 1
            blackboard.set("instances_completed", completed)
        history = list(blackboard.get("instance_history", []) or [])
        history.append(
            {
                "instance_id": instance.get("instance_id", ""),
                "difficulty": instance.get("difficulty", 1),
                "result": result,
                "hidden_rule_discovered": bool(blackboard.get("flags.hidden_rule_discovered", False)),
                "chapter": int(blackboard.get("current_chapter", 1) or 1),
            }
        )
        blackboard.set("instance_history", history[-20:])
        return reward

    def migrate_state(self, blackboard: Blackboard, transition: dict[str, Any]) -> None:
        protagonist = self._bundle.meta.protagonist
        blackboard.apply_state_transition(
            protagonist,
            clear=list(transition.get("clear", []) or []),
            keep=list(transition.get("keep", []) or []),
            migrate=list(transition.get("migrate", []) or []),
        )

    def next_difficulty(self, blackboard: Blackboard) -> int:
        completed = int(blackboard.get("instances_completed", 0) or 0)
        history = list(blackboard.get("instance_history", []) or [])[-3:]
        discovered = sum(1 for item in history if item.get("hidden_rule_discovered"))
        rate = discovered / len(history) if history else 0.0
        difficulty = 1 + completed // 3 + int(rate * 0.5)
        if rate > 0.7:
            difficulty += 1
        if rate <= 0:
            difficulty = max(1, difficulty - 1)
        return max(1, min(10, difficulty))

    def is_in_hub(self, character_id: str) -> bool:
        return (
            str(self._blackboard.get(f"characters.{character_id}.current.location", "") or "")
            == self._bundle.meta.hub_location
        )

    def current_instance(self, blackboard: Blackboard) -> dict[str, Any] | None:
        value = blackboard.get("instance", None)
        return value if isinstance(value, dict) else None

    def is_instance_complete(self, instance: dict[str, Any], blackboard: Blackboard) -> bool:
        if not instance:
            return False
        if blackboard.get("flags.instance_failed", False):
            return True
        if blackboard.get("flags.instance_cleared", False):
            return True
        boss = (instance.get("world_rules", {}) or {}).get("boss")
        if not boss:
            return False
        condition = boss.get("defeat_condition")
        if not condition:
            return False
        from novel_engine.core.conditions import ConditionContext, evaluate

        return evaluate(condition, ConditionContext(blackboard=blackboard, character_id=self._bundle.meta.protagonist))

    def _instantiate(self, template: InstanceTemplateConfig, difficulty: int) -> dict[str, Any]:
        instance = template.model_dump()
        chapter = int(self._blackboard.get("current_chapter", 1) or 1)
        instance["instance_id"] = f"{template.instance_id}_{chapter}"
        instance["difficulty"] = difficulty
        instance["status"] = "generated"
        return instance

    @staticmethod
    def _reward(instance: dict[str, Any], result: str, blackboard: Blackboard) -> dict[str, Any]:
        reward = instance.get("reward", {}) or {}
        base = reward.get("base", {}) or {}
        points = int(base.get("points", 0) or 0)
        if result == "success":
            if blackboard.get("flags.hidden_rule_discovered", False):
                multiplier = reward.get("hidden_rule_discovered", {}) or {}
                points = int(points * float(multiplier.get("points_multiplier", 1) or 1))
            if blackboard.get("flags.all_npcs_saved", False):
                multiplier = reward.get("all_npcs_saved", {}) or {}
                points = int(points * float(multiplier.get("points_multiplier", 1) or 1))
        else:
            points = -int(points * 0.3)
        return {"points": points, "result": result}
