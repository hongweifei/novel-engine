"""叙事陷阱：反转事件、隐藏规则、背叛事件与绝境翻盘。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.config.schemas import HiddenRuleConfig, TwistEventConfig
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.conditions import ConditionContext, evaluate
from novel_engine.core.models import ActionResult
from novel_engine.core.rng import Rng


@dataclass
class TrapResult:
    event_id: str
    name: str
    note: str
    effect: dict[str, Any] = field(default_factory=dict)
    action_override: dict[str, Any] | None = None


class NarrativeTrapSystem:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard, rng: Rng | None = None) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._rng = rng or Rng()

    def check_twists(self, action: ActionResult, blackboard: Blackboard) -> TrapResult | None:
        chapter = int(blackboard.get("current_chapter", 1) or 1)
        context = ConditionContext(
            blackboard=blackboard,
            character_id=action.character_id,
            scene=action.scene,
            action=action,
        )
        for event in self._twist_events(blackboard):
            if blackboard.get(f"flags.{event.id}_triggered", False):
                continue
            trigger = event.trigger
            if trigger.chapter_range and not (trigger.chapter_range[0] <= chapter <= trigger.chapter_range[-1]):
                continue
            if trigger.condition is not None and not evaluate(trigger.condition, context):
                continue
            if not self._rng.chance(trigger.probability):
                continue
            if not self._foreshadowing_ready(event.foreshadowing, chapter):
                continue
            blackboard.set(f"flags.{event.id}_triggered", True)
            effect = event.effect.model_dump()
            override = None
            if effect.get("action_id") or effect.get("category") or effect.get("params"):
                override = {
                    "action_id": effect.get("action_id") or None,
                    "category": effect.get("category") or None,
                    "params": effect.get("params", {}),
                }
            return TrapResult(
                event_id=event.id,
                name=event.name,
                note=str(effect.get("content") or event.name or ""),
                effect=effect,
                action_override=override,
            )
        return None

    def check_hidden_rules(self, character_id: str, blackboard: Blackboard) -> list[dict[str, Any]]:
        chapter = int(blackboard.get("current_chapter", 1) or 1)
        history = list(blackboard.get("action_history", []) or [])
        discoveries: list[dict[str, Any]] = []
        for rule in self._hidden_rules(blackboard):
            if blackboard.get(f"flags.{rule.id}_discovered", False):
                continue
            discovery = rule.discovery or {}
            methods = list(discovery.get("methods", []) or [])
            min_clues = int(discovery.get("min_clues", 1) or 1)
            min_chapter = int(discovery.get("min_chapter", 1) or 1)
            if chapter < min_chapter:
                continue
            clues = [
                item
                for item in history
                if item.get("character_id") == character_id
                and (item.get("action_id") in methods or item.get("category") in methods)
            ]
            if len(clues) < min_clues:
                continue
            blackboard.set(f"flags.{rule.id}_discovered", True)
            blackboard.set(f"flags.{rule.id}_clues", len(clues))
            narrative = rule.narrative_on_discovery or rule.actual_rule
            if narrative and narrative[-1] not in "。！？…":
                narrative += "。"
            discoveries.append(
                {
                    "rule_id": rule.id,
                    "surface_rule": rule.surface_rule,
                    "actual_rule": rule.actual_rule,
                    "narrative": narrative,
                    "chapter": chapter,
                }
            )
        return discoveries

    def check_betrayals(self, blackboard: Blackboard) -> list[dict[str, Any]]:
        chapter = int(blackboard.get("current_chapter", 1) or 1)
        results: list[dict[str, Any]] = []
        for event in self._bundle.narrative.betrayal_events:
            if blackboard.get(f"flags.{event.id}_betrayed", False):
                continue
            trigger = event.trigger
            if trigger.chapter_range and not (trigger.chapter_range[0] <= chapter <= trigger.chapter_range[-1]):
                continue
            context = ConditionContext(blackboard=blackboard, character_id=event.character)
            if trigger.condition is not None and not evaluate(trigger.condition, context):
                continue
            if not self._rng.chance(trigger.probability):
                continue
            blackboard.set(f"flags.{event.id}_betrayed", True)
            results.append(
                {
                    "betrayal_id": event.id,
                    "character": event.character,
                    "narration": event.narration,
                    "effect": event.effect,
                    "reinterpret": event.retroactive_foreshadowing,
                    "chapter": chapter,
                }
            )
        return results

    def check_desperation(self, character_id: str, blackboard: Blackboard) -> bool:
        current = blackboard.current(character_id)
        hp = float(current.get("hp", 100) or 0)
        max_hp = float(current.get("max_hp", 100) or 100)
        items = list(current.get("items", []) or [])
        return hp <= max_hp * 0.2 and not items

    def resolve_desperation(self, character_id: str, blackboard: Blackboard) -> list[dict[str, Any]]:
        resources: list[dict[str, Any]] = []
        chapter = int(blackboard.get("current_chapter", 1) or 1)
        for event in self._twist_events(blackboard):
            if event.foreshadowing.get("desperation") and not blackboard.get(f"flags.{event.id}_triggered", False):
                resources.append({"type": "twist", "id": event.id, "chapter": chapter})
        for rule in self._hidden_rules(blackboard):
            if not blackboard.get(f"flags.{rule.id}_discovered", False):
                resources.append({"type": "hidden_rule", "id": rule.id, "chapter": chapter})
        if not resources:
            resources.append({"type": "extreme_choice", "id": "desperation_choice", "chapter": chapter})
        return resources

    def apply_retroactive_foreshadowing(self, betrayal_id: str, blackboard: Blackboard) -> list[dict[str, Any]]:
        for event in self._bundle.narrative.betrayal_events:
            if event.id != betrayal_id:
                continue
            reinterpret = event.retroactive_foreshadowing or {}
            return list(reinterpret.get("reinterpret", []) or [])
        return []

    def _hidden_rules(self, blackboard: Blackboard) -> list[HiddenRuleConfig]:
        rules = list(self._bundle.narrative.hidden_rules)
        instance = blackboard.get("instance", {}) or {}
        for raw in (instance.get("world_rules", {}) or {}).get("hidden_rules", []) or []:
            rules.append(
                HiddenRuleConfig(
                    id=str(raw.get("id", "")),
                    surface_rule=str(raw.get("surface_rule", "")),
                    actual_rule=str(raw.get("actual_rule", "")),
                    discovery={
                        "methods": [str(raw.get("discovery_action", "investigate"))],
                        "min_clues": int(raw.get("min_clues_for_discovery", 1) or 1),
                        "min_chapter": int(raw.get("min_chapter", 1) or 1),
                    },
                    narrative_on_discovery=str(raw.get("actual_rule", "")),
                )
            )
        return rules

    def _twist_events(self, blackboard: Blackboard) -> list[TwistEventConfig]:
        events = list(self._bundle.narrative.twist_events)
        instance = blackboard.get("instance", {}) or {}
        for raw in (instance.get("world_rules", {}) or {}).get("twist_events", []) or []:
            events.append(TwistEventConfig.model_validate(raw))
        return events

    @staticmethod
    def _foreshadowing_ready(foreshadowing: dict[str, Any], chapter: int) -> bool:
        if not foreshadowing:
            return True
        plant_before = int(foreshadowing.get("plant_before_chapter", 0) or 0)
        return not (plant_before and chapter <= plant_before)
