"""世界模拟：按时间推进让所有角色运行自己的目标与行为树。"""

from __future__ import annotations

from typing import Any

from novel_engine.agency.executor import PlanExecutor
from novel_engine.agency.memory import PlanMemory, PlanOutcome
from novel_engine.agency.plan import Plan
from novel_engine.agency.planner import PlanPlanner
from novel_engine.agency.reactions import ReactionSystem
from novel_engine.core.models import WorldEvent
from novel_engine.core.rng import Rng
from novel_engine.orchestration.scene_state import build_scene_state


class WorldSimulation:
    def __init__(self, context: Any, executor: Any) -> None:
        self._context = context
        self._bundle = context.bundle
        self._board = context.blackboard
        self._world = context.world
        self._goals = context.goals
        self._behavior = context.behavior
        self._relations = context.relations
        self._executor = executor
        self._tuning = context.tuning.simulation
        self._rng = Rng()
        self._plan_memory = PlanMemory(self._board)
        self._planner = PlanPlanner(
            self._bundle,
            self._board,
            self._world.map,
            self._relations,
            memory=self._plan_memory,
        )
        self._plan_executor = PlanExecutor(
            self._bundle,
            self._board,
            self._behavior,
            self._goals,
            self._world.map,
        )
        self._perception = context.perception
        self._reactions = ReactionSystem(
            self._bundle,
            self._board,
            self._goals,
            self._relations,
            perception=self._perception,
        )
        self._conversations = context.conversations
        self._active_character = ""

    def set_active_character(self, character_id: str) -> None:
        self._active_character = character_id

    def tick(self, ticks: int) -> list[WorldEvent]:
        events = self._world.tick(ticks)
        self._act_npcs(ticks)
        self._gossip()
        return events

    def _act_npcs(self, ticks: int) -> None:
        protagonist = self._bundle.meta.protagonist
        for character_id in self._board.character_ids():
            if character_id == protagonist or character_id == self._active_character:
                continue
            if character_id not in self._bundle.characters:
                continue
            if self._board.is_dead(character_id):
                continue
            character = self._bundle.character(character_id)
            if character.tier < 1:
                continue
            self._advance(character_id, ticks, protagonist)

    def _advance(self, character_id: str, ticks: int, protagonist: str) -> None:
        if not self._tuning.enabled:
            return
        chapter = int(self._board.get("current_chapter", 1) or 1)
        budget_key = f"npc_actions.{chapter}.{character_id}"
        if int(self._board.get(budget_key, 0) or 0) >= self._tuning.actions_per_chapter:
            return
        key = f"npc_ticks.{character_id}"
        value = int(self._board.get(key, 0) or 0) + max(1, ticks)
        frequency = self._frequency(character_id)
        if value < frequency:
            self._board.set(key, value)
            return
        self._board.set(key, 0)
        self._board.set(budget_key, int(self._board.get(budget_key, 0) or 0) + 1)
        self._act(character_id, protagonist)

    def _frequency(self, character_id: str) -> int:
        protagonist = self._bundle.meta.protagonist
        start = self._board.location(protagonist)
        target = self._board.location(character_id)
        distance = self._world.map.distance(start, target)
        if distance <= 0:
            return self._tuning.near_ticks
        if distance <= 1:
            return self._tuning.mid_ticks
        return self._tuning.far_ticks

    def _act(self, character_id: str, protagonist: str) -> None:
        previous = self._board.scene()
        scene = build_scene_state(self._bundle, self._board, self._world, character_id)
        scene["text"] = ""
        self._board.set("scene", scene)
        try:
            self._reactions.scan(character_id)
            self._goals.activate(character_id, scene)
            arbitration = self._goals.arbitrate(character_id)
            if arbitration.dominant is None and self._bundle.character(character_id).goals:
                goal = self._bundle.character(character_id).goals[0]
                self._board.set(f"characters.{character_id}.goals.{goal.id}.state", "dominant")
                self._board.set(f"characters.{character_id}.goals.{goal.id}.urgency", 50.0)
                arbitration = self._goals.arbitrate(character_id)
            plan = self._load_plan(character_id)
            action = self._plan_executor.next_action(character_id, plan, arbitration.dominant) if plan else None
            if action is None:
                goal_id = arbitration.dominant.id if arbitration.dominant else ""
                plan = self._planner.plan(
                    character_id,
                    goal_id,
                    self._board.sim_tick(),
                )
                action = self._plan_executor.next_action(character_id, plan, arbitration.dominant)
            if action is None:
                return
            self._executor.execute(
                int(self._board.get("current_chapter", 1) or 1),
                character_id,
                arbitration,
                render=False,
                advance=False,
                simulate=True,
                action=action,
            )
            self._update_relations(character_id, action)
            if (
                action.target_id
                and action.target_id != character_id
                and action.category in {"dialogue", "verbal_confrontation"}
            ):
                dialogue = self._conversations.render(
                    character_id,
                    action.target_id,
                    action.action_id,
                    self._board.location(character_id),
                )
                if dialogue is not None:
                    self._broadcast_dialogue(dialogue, protagonist)
            plan.advance(action.action_id)
            if plan.status == "completed":
                self._plan_memory.record(
                    PlanOutcome(
                        goal_id=plan.goal_id,
                        steps=[step.action_id for step in plan.steps],
                        category=self._planner.category(plan.goal_id, character_id),
                        success=plan.success,
                        reason=next((step.reason for step in plan.steps if step.reason), ""),
                        tick=self._board.sim_tick(),
                        chapter=int(self._board.get("current_chapter", 1) or 1),
                    )
                )
                self._board.delete(f"plans.{character_id}")
            else:
                self._board.set(f"plans.{character_id}", plan.to_dict())
            self._broadcast(character_id, action, protagonist)
        finally:
            self._board.set("scene", previous)

    def _gossip(self) -> None:
        protagonist = self._bundle.meta.protagonist
        by_location: dict[str, list[str]] = {}
        for character_id in self._board.character_ids():
            if character_id not in self._bundle.characters or self._board.is_dead(character_id):
                continue
            location = self._board.location(character_id)
            if location:
                by_location.setdefault(location, []).append(character_id)
        for characters in by_location.values():
            for speaker in characters:
                for listener in characters:
                    if speaker == listener or listener == protagonist:
                        continue
                    if not self._rng.chance(0.15):
                        continue
                    known = self._board.get(f"characters.{speaker}.known.events", []) or []
                    if not known:
                        continue
                    event = known[-1]
                    content = str(event.get("content", ""))
                    if not content:
                        continue
                    heard = self._board.get(f"characters.{listener}.known.events", []) or []
                    heard.append(
                        {
                            "event_id": f"gossip_{self._board.sim_tick()}_{speaker}_{listener}",
                            "type": "gossip",
                            "source": speaker,
                            "location": self._board.location(listener),
                            "tick": self._board.sim_tick(),
                            "content": f"{self._board.name(speaker)}说：{content}",
                            "visibility": "public",
                        }
                    )
                    self._board.set(f"characters.{listener}.known.events", heard[-100:])
                    self._relations.adjust(
                        speaker,
                        listener,
                        1,
                        self._board.sim_tick(),
                        "gossip",
                    )

    def _load_plan(self, character_id: str) -> Plan | None:
        stored = self._board.get(f"plans.{character_id}")
        if not isinstance(stored, dict):
            return None
        plan = Plan.from_dict(stored)
        return plan if plan.status == "active" else None

    def _scent(self, action: Any) -> str:
        profile = self._bundle.action(action.action_id)
        if profile.scent:
            return profile.scent
        if action.category in {"combat", "fire_weapon"}:
            return "blood"
        if action.action_id == "heal":
            return "medicine"
        if action.category == "movement":
            return "horse"
        if action.category == "rest":
            return "smoke"
        return ""

    def _broadcast_dialogue(self, dialogue: Any, protagonist: str) -> None:
        visible = dialogue.location == self._board.location(protagonist) or dialogue.listener == protagonist
        self._world.broadcast(
            WorldEvent(
                event_id=f"talk_{dialogue.tick}_{dialogue.speaker}_{dialogue.listener}",
                type="npc_dialogue",
                source=dialogue.speaker,
                location=dialogue.location,
                tick=dialogue.tick,
                content=dialogue.text,
                visibility="protagonist" if visible else "public",
                data={"target": dialogue.listener, "action": dialogue.action_id},
            )
        )

    def _update_relations(self, character_id: str, action: Any) -> None:
        target = action.target_id
        if not target or target not in self._bundle.characters:
            return
        tick = self._board.sim_tick()
        if action.category in {"combat", "fire_weapon", "verbal_confrontation"}:
            self._relations.adjust(character_id, target, -6, tick, action.action_id)
            self._relations.adjust(target, character_id, -4, tick, action.action_id)
        elif action.category == "dialogue":
            self._relations.adjust(character_id, target, 2, tick, action.action_id)
        if action.action_id == "bribe":
            self._relations.adjust(character_id, target, 6, tick, "bribe")

    def _broadcast(self, character_id: str, action: Any, protagonist: str) -> None:
        location = self._board.location(character_id)
        target = action.target_id
        visible = location == self._board.location(protagonist) or target == protagonist
        profile = self._bundle.action(action.action_id)
        self._world.broadcast(
            WorldEvent(
                event_id=f"npc_{self._board.sim_tick()}_{character_id}_{action.action_id}",
                type="npc_action",
                source=character_id,
                location=location,
                tick=self._board.sim_tick(),
                content=f"{self._board.name(character_id)}在{location}{profile.label}",
                visibility="protagonist" if visible else "public",
                scent=self._scent(action),
                data={
                    "action": action.action_id,
                    "category": action.category,
                    "target": target,
                },
            )
        )
