"""动作执行：行为树产出动作，应用效果，推进世界，检查叙事陷阱。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from novel_engine.core.action_categories import is_visible
from novel_engine.core.models import ActionResult, ArbitrationResult, WorldEvent
from novel_engine.errors import BlackboardError, DecisionPending
from novel_engine.orchestration.context import EngineContext
from novel_engine.orchestration.negotiation import FAILURE, SUCCESS, WALKAWAY, NegotiationTracker
from novel_engine.world.occlusion import DEFAULT_EXTENT, Opening
from novel_engine.world.scene_state import build_scene_state


def _drift_path(value: list[list[float]] | None) -> tuple[tuple[float, float], ...] | None:
    if not value:
        return None
    return tuple((float(point[0]), float(point[1])) for point in value)


@dataclass
class ActionStep:
    action: ActionResult
    paragraph: str
    notes: list[str]
    events: list[str]
    ticks: int


class ActionExecutor:
    def __init__(self, context: EngineContext) -> None:
        self._context = context
        self._bundle = context.bundle
        self._board = context.blackboard
        self._goals = context.goals
        self._needs = context.needs
        self._memory = context.memory
        self._power = context.power
        self._narrative = context.narrative
        self._world = context.world
        self._behavior = context.behavior
        self._expression = context.expression

    def execute(
        self,
        chapter_no: int,
        protagonist: str,
        arbitration: ArbitrationResult,
        forced_action_id: str | None = None,
        render: bool = True,
        advance: bool = True,
        simulate: bool = False,
        action: ActionResult | None = None,
        prefer_category: str = "",
    ) -> ActionStep:
        actor = protagonist
        if action is None and prefer_category and not forced_action_id:
            reactions = self._behavior.run_category(
                actor,
                arbitration.dominant,
                arbitration.constraints,
                prefer_category,
            )
            if reactions:
                action = reactions[0]
        if action is None:
            action = self._choose_action(actor, arbitration, forced_action_id)
        if action.action_id == "__choice__":
            choices = list(action.metadata.get("choices", []) or [])
            prompt = str(action.metadata.get("prompt", "") or "")
            self._board.set("pending_choices", choices)
            self._board.set("pending_prompt", prompt)
            raise DecisionPending(choices, prompt)
        is_protagonist = actor == self._bundle.meta.protagonist
        if is_protagonist:
            self._board.set_flag("desperate", self._narrative.check_desperation(actor))
        twist = self._narrative.check_twists(action)
        if twist:
            self._apply_trap(twist, action, actor, chapter_no)
        text = self._expression.render_action(action, self._board, arbitration.constraints) if render else ""
        action.metadata["chapter"] = chapter_no
        history_key = "action_history" if is_protagonist else "npc_action_history"
        self._board.set(history_key, (self._board.get(history_key, []) or [])[-80:] + [action.to_dict()])
        if is_protagonist:
            self._narrative.record_motif_action(action.action_id, action.style_tags, chapter_no)
        self._apply_effects(action, actor)
        if is_protagonist and arbitration.dominant is not None:
            profile = self._bundle.action(action.action_id)
            affinity = float(profile.goal_affinity.get(arbitration.dominant.id, 0) or 0)
            failed = bool(action.metadata.get("rejected")) or any(
                not item.get("success", True) for item in action.metadata.get("negotiations", []) or []
            )
            if affinity > 0 and not failed:
                self._goals.add_progress(actor, arbitration.dominant.id, affinity)
        self._needs.satisfy(actor, action.category)
        ticks = max(1, action.actual_duration)
        interrupted: list[str] = []
        if advance:
            if self._context.simulation is not None:
                self._context.simulation.tick(ticks)
                interrupted = self._interruption_notes(actor)
            else:
                self._world.tick(ticks)
        self._needs.tick(actor, 1)
        self._memory.decay(actor, ticks)
        scene = build_scene_state(self._bundle, self._board, self._world, actor)
        scene["text"] = text
        previous = self._board.scene()
        scene["situation_kind"] = str(self._board.get("situation.kind", "") or "")
        scene["situation_category"] = str(self._board.get("situation.category", "") or "")
        scene["situation_actor"] = str(self._board.get("situation.actor", "") or "")
        scene["target"] = str(previous.get("target", "") or "")
        if is_protagonist:
            self._board.set("scene", scene)
        self._goals.activate(actor, scene)
        notes: list[str] = list(interrupted)
        events: list[str] = []
        if is_protagonist:
            for discovery in self._narrative.check_hidden_rules(actor):
                self._board.set_flag("hidden_rule_discovered", True)
                notes.append(discovery["narrative"])
                events.append(str(discovery["rule_id"]))
            for betrayal in self._narrative.check_betrayals():
                note = self._apply_betrayal(betrayal, actor, chapter_no)
                if note:
                    notes.append(note)
                events.append(str(betrayal["betrayal_id"]))
            self._context.emit(
                "paragraph.generated",
                {
                    "chapter": chapter_no,
                    "index": len(self._board.get("action_history", []) or []) - 1,
                    "text": text,
                    "action": action.to_dict(),
                },
            )
        elif simulate:
            self._context.emit(
                "npc.action",
                {
                    "chapter": chapter_no,
                    "character": actor,
                    "action": action.action_id,
                    "location": self._board.location(actor),
                    "target": action.target_id,
                },
            )
        return ActionStep(action=action, paragraph=text, notes=notes, events=events, ticks=ticks)

    def _choose_action(
        self,
        protagonist: str,
        arbitration: ArbitrationResult,
        forced_action_id: str | None,
    ) -> ActionResult:
        if forced_action_id:
            return self._behavior.run_action(
                forced_action_id,
                protagonist,
                arbitration.dominant,
                arbitration.constraints,
            )
        return self._behavior.run_for(
            protagonist,
            arbitration.dominant,
            arbitration.constraints,
            max_actions=1,
        )[0]

    def _apply_trap(self, twist: Any, action: ActionResult, protagonist: str, chapter_no: int) -> None:
        effect = twist.effect
        effect_type = str(effect.get("type", ""))
        target = str(effect.get("target") or protagonist)
        if effect_type == "set_flag":
            self._board.set(f"flags.{effect.get('key')}", effect.get("value"))
        elif effect_type == "change_relationship":
            relationships = dict(self._board.get(f"characters.{protagonist}.persistent.relationships", {}) or {})
            current = relationships.get(target, {"value": 0, "label": ""})
            current["value"] = max(-100, min(100, int(current.get("value", 0)) + int(effect.get("delta", 0) or 0)))
            relationships[target] = current
            self._board.set(f"characters.{protagonist}.persistent.relationships", relationships)
        elif effect_type == "add_memory":
            self._memory.add(
                protagonist,
                {
                    "type": "episodic",
                    "tick": self._board.sim_tick(),
                    "location": self._board.location(protagonist),
                    "participants": [protagonist],
                    "content": effect.get("content", ""),
                    "importance": 70,
                    "trigger": {},
                    "effects": {},
                    "decay": {"enabled": True},
                },
            )
        elif effect_type == "spawn_event":
            self._world.broadcast(
                WorldEvent(
                    event_id=f"ev_trap_{chapter_no}",
                    type="trap",
                    source=protagonist,
                    location=self._board.location(protagonist),
                    tick=self._board.sim_tick(),
                    content=effect.get("content", ""),
                )
            )
        elif effect_type == "kill_character":
            self._world.handle_death(target)
        elif effect_type == "force_convergence":
            self._narrative.force_convergence([protagonist, target], chapter_no)
        elif effect_type == "item_trait_reveal":
            self._board.set(f"flags.{effect.get('item', 'item')}_revealed", True)
        elif effect_type == "reveal_hidden_rule":
            self._board.set(f"flags.{effect.get('key', 'rule')}_discovered", True)
        if twist.action_override:
            if twist.action_override.get("action_id"):
                action.action_id = str(twist.action_override["action_id"])
            if twist.action_override.get("category"):
                action.category = str(twist.action_override["category"])
            action.params.update(twist.action_override.get("params", {}) or {})
        action.metadata["twist"] = twist.event_id
        action.metadata["twist_note"] = twist.note

    def _apply_betrayal(self, betrayal: dict[str, Any], protagonist: str, chapter_no: int) -> str:
        target = str(betrayal.get("character", ""))
        effect = betrayal.get("effect", {}) or {}
        relationship_value = effect.get("relationship_value")
        if relationship_value is not None:
            relationships = dict(self._board.get(f"characters.{protagonist}.persistent.relationships", {}) or {})
            current = relationships.get(target, {"value": 0, "label": ""})
            current["value"] = int(relationship_value)
            relationships[target] = current
            self._board.set(f"characters.{protagonist}.persistent.relationships", relationships)
        behavior_tree = effect.get("behavior_tree")
        if behavior_tree:
            self._board.set(f"characters.{target}.behavior_tree_id", behavior_tree)
        tier = effect.get("tier")
        if tier is not None:
            self._board.set(f"characters.{target}.tier", int(tier))
        reinterpret = self._narrative.apply_retroactive_foreshadowing(str(betrayal.get("betrayal_id", "")))
        if reinterpret:
            self._board.set("retroactive_foreshadowing", reinterpret)
        name = self._board.name(target)
        narration = str(betrayal.get("narration", "") or "")
        if narration:
            return narration
        return f"{name}沉默了一会儿，把门轻轻带上。"

    def _apply_effects(self, action: ActionResult, protagonist: str) -> None:
        profile = self._bundle.action(action.action_id)
        owned = self._board.items(action.character_id)
        if any(item not in owned for item in profile.required_items):
            action.metadata["rejected"] = [item for item in profile.required_items if item not in owned]
            return
        if action.category in self._bundle.recipe.market.cost_actions:
            self._board.set_flag("cost_paid", True)
        for effect in profile.completion_effects:
            effect_type = effect.type
            target = effect.target or action.target_id or protagonist
            if target == "self":
                target = protagonist
            if effect_type == "add_progress":
                self._power.add_progress(target, effect.key or "exp", float(effect.amount or 0))
                advancements = self._power.check_advancement(target)
                if advancements:
                    action.metadata.setdefault("advancements", []).extend(advancements)
                    self._context.emit(
                        "power.advanced",
                        {
                            "character": target,
                            "levels": advancements,
                            "chapter": int(self._board.get("current_chapter", 1) or 1),
                        },
                    )
            elif effect_type == "change_resource":
                resources = dict(self._board.get(f"characters.{target}.persistent.resources", {}) or {})
                key = str(effect.key or "points")
                current = int(resources.get(key, 0) or 0)
                resources[key] = max(0, current + int(effect.amount or 0))
                self._board.set(f"characters.{target}.persistent.resources", resources)
            elif effect_type == "buy":
                quantity = float(effect.amount or 0.0)
                if quantity > 0 and str(effect.key or ""):
                    cost = self._world.economy.buy(str(action.character_id), str(effect.key), quantity, effect.location)
                    action.metadata.setdefault("trade", []).append(
                        {
                            "side": "buy",
                            "resource": str(effect.key),
                            "quantity": quantity,
                            "cost": cost,
                            "location": effect.location,
                        }
                    )
            elif effect_type == "sell":
                quantity = float(effect.amount or 0.0)
                if quantity > 0 and str(effect.key or ""):
                    revenue = self._world.economy.sell(
                        str(action.character_id), str(effect.key), quantity, effect.location
                    )
                    action.metadata.setdefault("trade", []).append(
                        {
                            "side": "sell",
                            "resource": str(effect.key),
                            "quantity": quantity,
                            "revenue": revenue,
                            "location": effect.location,
                        }
                    )
            elif effect_type == "change_status":
                status = dict(self._board.get(f"characters.{target}.persistent.status", {}) or {})
                key = str(effect.key or "status")
                current = int(status.get(key, 0) or 0)
                status[key] = current + int(effect.amount or 0)
                self._board.set(f"characters.{target}.persistent.status", status)
            elif effect_type == "unlock_skill":
                abilities = list(self._board.get(f"characters.{target}.persistent.abilities", []) or [])
                if effect.key and effect.key not in abilities:
                    abilities.append(effect.key)
                    self._board.set(f"characters.{target}.persistent.abilities", abilities)
            elif effect_type == "apply_status_effect":
                statuses = list(self._board.get(f"characters.{target}.current.status_effects", []) or [])
                if effect.status and effect.status not in statuses:
                    statuses.append(effect.status)
                    self._board.set(f"characters.{target}.current.status_effects", statuses)
            elif effect_type == "change_hp":
                current_hp = float(self._board.get(f"characters.{target}.current.hp", 0.0) or 0.0)
                self._board.set(f"characters.{target}.current.hp", max(0.0, current_hp + float(effect.amount or 0.0)))
            elif effect_type == "move_character":
                destination = effect.to or action.params.get("destination")
                if destination and "{" in str(destination):
                    destination = action.params.get("destination") or ""
                if destination:
                    self._world.move(target, str(destination))
            elif effect_type == "raise_goal_urgency":
                if self._goals.has(str(effect.goal_id)):
                    self._goals.adjust_urgency(str(effect.goal_id), float(effect.amount or 0), target)
            elif effect_type == "lower_goal_urgency":
                if self._goals.has(str(effect.goal_id)):
                    self._goals.adjust_urgency(str(effect.goal_id), -float(effect.amount or 0), target)
            elif effect_type == "satisfy_need":
                if self._needs.has(target, str(effect.need_id)):
                    self._needs.adjust(target, str(effect.need_id), float(effect.amount or 0))
            elif effect_type == "add_memory":
                owner = effect.owner or protagonist
                self._memory.add(
                    owner,
                    {
                        "type": "episodic",
                        "tick": self._board.sim_tick(),
                        "location": self._board.location(owner),
                        "participants": [protagonist],
                        "content": effect.content or "",
                        "importance": float(effect.importance or 50),
                        "trigger": {},
                        "effects": {},
                        "decay": {"enabled": True},
                    },
                )
            elif effect_type == "change_relationship":
                relations = self._context.relations
                if relations is not None:
                    if effect.axis:
                        relations.adjust_axis(
                            protagonist,
                            target,
                            effect.axis,
                            float(effect.delta or 0),
                            self._board.sim_tick(),
                            effect.type,
                        )
                    else:
                        relations.adjust(
                            protagonist,
                            target,
                            float(effect.delta or 0),
                            self._board.sim_tick(),
                            effect.type,
                        )
                if not effect.axis:
                    relationships = dict(
                        self._board.get(f"characters.{protagonist}.persistent.relationships", {}) or {}
                    )
                    current = relationships.get(target, {"value": 0, "label": ""})
                    current["value"] = max(-100, min(100, int(current.get("value", 0)) + int(effect.delta or 0)))
                    relationships[target] = current
                    self._board.set(f"characters.{protagonist}.persistent.relationships", relationships)
            elif effect_type == "plant_belief":
                beliefs = self._context.beliefs
                subject = str(effect.key or "")
                if beliefs is not None and subject:
                    beliefs.hold(
                        target,
                        subject,
                        effect.value if effect.value is not None else effect.content,
                        float(effect.confidence if effect.confidence is not None else 0.6),
                        source=str(action.character_id),
                        tick=self._board.sim_tick(),
                    )
            elif effect_type == "negotiate":
                if target:
                    threshold = float(effect.threshold if effect.threshold is not None else 50.0)
                    base = (
                        self._context.relations.strength(protagonist, target)
                        if self._context.relations is not None
                        else 0.0
                    )
                    score = base + self._context.rng.uniform(-20.0, 20.0)
                    success = score >= threshold
                    delta = float(effect.delta if effect.delta is not None else 0.0)
                    if self._context.relations is not None and delta:
                        self._context.relations.adjust(
                            protagonist,
                            target,
                            delta if success else -abs(delta) * 0.5,
                            self._board.sim_tick(),
                            "negotiate",
                        )
                    flag = effect.success_flag if success else effect.failure_flag
                    if flag:
                        self._board.set_flag(flag, True)
                    action.metadata.setdefault("negotiations", []).append(
                        {
                            "target": target,
                            "score": score,
                            "threshold": threshold,
                            "success": success,
                        }
                    )
            elif effect_type == "negotiate_rounds":
                if target:
                    action.metadata.setdefault("negotiations", []).append(
                        self._negotiate(effect, action, protagonist, target)
                    )
            elif effect_type == "spawn_event":
                self._world.broadcast(
                    WorldEvent(
                        event_id=f"ev_{self._board.sim_tick()}",
                        type="action_visible",
                        source=protagonist,
                        location=self._board.location(protagonist),
                        tick=self._board.sim_tick(),
                        content=effect.content or action.action_id,
                    )
                )
            elif effect_type == "kill_character":
                self._world.handle_death(target)
            elif effect_type == "reveal_hidden_rule":
                rules = list(self._board.get(f"characters.{protagonist}.known.rules", []) or [])
                if effect.content and effect.content not in rules:
                    rules.append(effect.content)
                    self._board.set(f"characters.{protagonist}.known.rules", rules)
            elif effect_type == "trigger_twist":
                self._board.set(f"flags.{effect.key or 'twist'}", True)
            elif effect_type == "force_convergence":
                self._narrative.force_convergence(
                    [protagonist, target],
                    int(self._board.get("current_chapter", 1) or 1),
                )
            elif effect_type == "set_flag":
                self._board.set(f"flags.{effect.key}", effect.value if effect.value is not None else True)
            elif effect_type == "place_occluder":
                occluder_id = str(effect.key or "")
                if not occluder_id:
                    raise BlackboardError("place_occluder 效果缺少 key")
                self._world.place_occluder(
                    occluder_id,
                    float(effect.x or 0.0),
                    float(effect.y or 0.0),
                    length=float(effect.length if effect.length is not None else DEFAULT_EXTENT),
                    width=float(effect.width if effect.width is not None else DEFAULT_EXTENT),
                    orientation=float(effect.orientation or 0.0),
                    height=float(effect.height if effect.height is not None else 2.0),
                    label=effect.label,
                    location=effect.location,
                    lifetime=effect.lifetime,
                    path=_drift_path(effect.path),
                    speed=float(effect.speed if effect.speed is not None else 1.0),
                    loop=effect.loop,
                    openings=tuple(Opening.from_dict(item.model_dump()) for item in effect.openings or []),
                )
            elif effect_type == "drift_occluder":
                occluder_id = str(effect.key or "")
                path = _drift_path(effect.path)
                if not occluder_id or path is None:
                    raise BlackboardError("drift_occluder 效果缺少 key 或 path")
                self._world.drift_occluder(
                    occluder_id, path, float(effect.speed if effect.speed is not None else 1.0), effect.loop
                )
            elif effect_type == "move_occluder":
                occluder_id = str(effect.key or "")
                if not occluder_id:
                    raise BlackboardError("move_occluder 效果缺少 key")
                self._world.move_occluder(occluder_id, float(effect.x or 0.0), float(effect.y or 0.0))
            elif effect_type == "shade_occluder":
                occluder_id = str(effect.key or "")
                if not occluder_id or not effect.medium:
                    raise BlackboardError("shade_occluder 效果缺少 key 或 medium")
                self._world.shade_occluder(occluder_id, effect.medium, float(effect.amount or 0.0))
            elif effect_type == "remove_occluder":
                occluder_id = str(effect.key or "")
                if not occluder_id:
                    raise BlackboardError("remove_occluder 效果缺少 key")
                self._world.remove_occluder(occluder_id)
        transition = profile.state_transition
        if transition is not None:
            self._board.apply_state_transition(
                protagonist,
                clear=list(transition.clear),
                keep=list(transition.keep),
                migrate=list(transition.migrate),
            )
        cover = self._cover(action)
        if cover > 0.0:
            action.metadata["cover"] = round(cover, 4)
        if is_visible(action.category) and cover < self._world.hide_above():
            self._world.broadcast(
                WorldEvent(
                    event_id=f"ev_{self._board.sim_tick()}_{action.action_id}",
                    type="action_visible",
                    source=protagonist,
                    location=self._board.location(protagonist),
                    tick=self._board.sim_tick(),
                    content=f"{self._board.name(protagonist)}在{self._board.location(protagonist)}{profile.label}",
                    loudness=profile.loudness,
                    data={"action": action.action_id, "category": action.category},
                )
            )
        if profile.consumes_items:
            owned = self._board.items(action.character_id)
            for item in profile.consumes_items:
                if item in owned:
                    owned.remove(item)
            self._board.set(f"characters.{action.character_id}.current.items", owned)
        self._update_scene_after_action(action)

    def _interruption_notes(self, actor: str) -> list[str]:
        """视角内的中断写一句叙述，视角外的不写。"""
        if self._context.simulation is None:
            return []
        location = self._board.location(actor)
        return [
            self._expression.render_interruption(str(record["character"]), str(record["reason"]))
            for record in self._context.simulation.drain_interruptions()
            if record["location"] == location
        ]

    def _cover(self, action: ActionResult) -> float:
        """目标轮廓被遮蔽的比例，没有目标时为零。"""
        if not action.target_id:
            return 0.0
        return self._world.cover(str(action.character_id), action.target_id)

    def _negotiate(self, effect: Any, action: ActionResult, actor: str, target: str) -> dict:
        tracker = NegotiationTracker(self._board)
        patience = float(effect.patience if effect.patience is not None else 100.0)
        state = tracker.begin(actor, target, patience)
        rounds = max(1, int(effect.rounds or 3))
        threshold = float(effect.threshold if effect.threshold is not None else 50.0)
        curve = [max(0.0, min(1.0, float(step))) for step in (effect.concession_curve or [])]
        fixed = float(effect.concession if effect.concession is not None else 0.15)
        gain = float(effect.gain if effect.gain is not None else 5.0)
        decay = float(effect.patience_decay if effect.patience_decay is not None else 10.0)
        pressure_gain = float(effect.pressure_gain if effect.pressure_gain is not None else 8.0)
        walkaway = float(effect.walkaway_pressure if effect.walkaway_pressure is not None else 100.0)
        relief = float(effect.concede_relief if effect.concede_relief is not None else 10.0)
        relation = self._context.relations.strength(actor, target) if self._context.relations else 0.0
        leverage = relation * 0.5
        if effect.key:
            held = float(self._board.get(f"characters.{actor}.persistent.resources.{effect.key}", 0.0) or 0.0)
            leverage += held * float(effect.leverage if effect.leverage is not None else 1.0)
        offers: list[dict] = []
        success = False
        for index in range(rounds):
            state.round = index + 1
            state.patience -= decay
            state.pressure = min(100.0, state.pressure + pressure_gain)
            step = curve[index] if index < len(curve) else fixed
            state.concession = min(1.0, state.concession + step)
            resistance = threshold * (1.0 - state.concession)
            score = leverage + index * gain + self._context.rng.uniform(-5.0, 5.0)
            if state.patience <= 0 or state.pressure >= walkaway:
                decision = "exit"
                state.status = WALKAWAY
            elif score >= resistance:
                decision = "accept"
                success = True
                state.status = SUCCESS
            elif index + 1 < rounds:
                decision = "concede"
                state.pressure = max(0.0, state.pressure - relief)
            else:
                decision = "failure"
                state.status = FAILURE
            offers.append({"round": index + 1, "score": score, "resistance": resistance, "decision": decision})
            tracker.save(state)
            if decision in {"accept", "exit", "failure"}:
                break
        delta = float(effect.delta if effect.delta is not None else 0.0)
        if self._context.relations is not None and delta:
            self._context.relations.adjust(
                actor,
                target,
                delta if success else -abs(delta) * 0.5,
                self._board.sim_tick(),
                "negotiate_rounds",
            )
        flag = effect.success_flag if success else effect.failure_flag
        if flag:
            self._board.set_flag(flag, True)
        return {
            "target": target,
            "success": success,
            "rounds": offers,
            "decisions": [item["decision"] for item in offers],
            "state": state.to_dict(),
        }

    def _update_scene_after_action(self, action: ActionResult) -> None:
        profile = self._bundle.action(action.action_id)
        scene = dict(self._board.scene())
        scene["action_category"] = action.category
        for effect in profile.scene_effects:
            if effect.target == "scene":
                scene[effect.key] = effect.value
            elif effect.target == "flags":
                self._board.set(f"flags.{effect.key}", effect.value)
            elif effect.target == "character":
                character_id = effect.character_id or action.character_id
                self._board.set(f"characters.{character_id}.current.{effect.key}", effect.value)
        self._board.set("scene", scene)
