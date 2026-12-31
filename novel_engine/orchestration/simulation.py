"""世界模拟：按时间推进让所有角色运行自己的目标与行为树。"""

from __future__ import annotations

import copy
import math
from typing import Any

from novel_engine.agency.executor import PlanExecutor
from novel_engine.agency.intents import IntentModel
from novel_engine.agency.memory import PlanMemory, PlanOutcome
from novel_engine.agency.plan import Plan
from novel_engine.agency.planner import PlanPlanner
from novel_engine.agency.reactions import ReactionSystem
from novel_engine.core.action_categories import is_hostile, is_physical, is_social, relation_tone
from novel_engine.core.models import WorldEvent
from novel_engine.core.rng import Rng
from novel_engine.decision.beliefs import BeliefSet
from novel_engine.orchestration.patches import diff, merge
from novel_engine.orchestration.phases import SimulationPhase, SimulationReport
from novel_engine.orchestration.resolver import PlannedTurn, TurnResolver, concurrent
from novel_engine.orchestration.scheduler import AgentTicket, TickScheduler
from novel_engine.world.scene_state import build_scene_state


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
        self._rng = Rng(self._bundle.meta.seed)
        self._plan_memory = PlanMemory(self._board)
        self._beliefs = context.beliefs or BeliefSet(self._board)
        context.beliefs = self._beliefs
        self._planner = PlanPlanner(
            self._bundle,
            self._board,
            self._world.map,
            self._relations,
            memory=self._plan_memory,
            beliefs=self._beliefs,
        )
        self._plan_executor = PlanExecutor(
            self._bundle,
            self._board,
            self._behavior,
            self._goals,
            self._world.map,
        )
        self._perception = context.perception
        self._needs = context.needs
        self._intents = context.intents or IntentModel(self._bundle, self._board)
        context.intents = self._intents
        self._scheduler = TickScheduler(self._board, seed=self._bundle.meta.seed)
        self._resolver = TurnResolver(self._bundle.world.conflict, acquire=self._acquire)
        self._reactions = ReactionSystem(
            self._bundle,
            self._board,
            self._goals,
            self._relations,
            perception=self._perception,
            factions=self._world.factions,
            beliefs=self._beliefs,
            intents=self._intents,
        )
        self._conversations = context.conversations
        self._active_character = ""
        self._last_report = SimulationReport()
        self._last_events: list[WorldEvent] = []
        self._interruptions: list[dict] = []
        self._replanned = 0
        self._isolated = 0
        self._side_effects = 0

    def set_active_character(self, character_id: str) -> None:
        self._active_character = character_id

    def tick(self, ticks: float) -> list[WorldEvent]:
        span = max(1.0, float(ticks))
        report = SimulationReport(ticks=span)
        self._replanned = 0
        self._isolated = 0
        self._side_effects = 0
        self._last_events = []
        start = self._board.sim_tick()
        protagonist = self._bundle.meta.protagonist
        due_count, planned = self._plan_turns(span)
        report.due_agents = due_count
        report.planned = len(planned)
        report.phases.append(SimulationPhase.DECISION.value)
        resolved = self._resolver.resolve(planned)
        self._register_searches(resolved)
        self._record_interruptions(resolved)
        report.interrupted = sum(1 for turn in resolved if turn.interrupted)
        report.parallel = len(concurrent(resolved))
        cursor = start
        for completion, group in self._timeline(resolved, start, span):
            if completion > cursor:
                self._advance_world(completion - cursor, report)
                cursor = completion
            report.applied += self._apply_group(group, protagonist)
            report.replanned = self._replanned
            report.isolated = self._isolated
            report.side_effects = self._side_effects
            report.phases.append(SimulationPhase.RESOLUTION.value)
            report.phases.append(SimulationPhase.APPLY.value)
        if start + span > cursor:
            self._advance_world(start + span - cursor, report)
        self._gossip()
        report.phases.append(SimulationPhase.GOSSIP.value)
        report.events = len(self._last_events)
        self._last_report = report
        return list(self._last_events)

    def report(self) -> dict:
        return self._last_report.to_dict()

    def drain_interruptions(self) -> list[dict]:
        """取走本回合的中断记录，叙述用过后不再重复。"""
        records = list(self._interruptions)
        self._interruptions = []
        return records

    def close(self) -> None:
        """注销模拟持有的监听，供引擎重建时调用。"""
        self._relations.close()
        self._intents.close()

    def _share_awareness(self, speaker: str, listener: str) -> None:
        """同地把已知的方位告诉对方，并写成方位信念，让听者能自己走过去。"""
        if self._board.location(speaker) != self._board.location(listener):
            return
        told = self._perception.share(speaker, listener, self._board.sim_tick())
        for target in told:
            self._beliefs.hold(
                listener,
                f"location:{target}",
                self._board.location(target),
                self._bundle.world.belief_settings.get("indirect_confidence", 0.6),
                source=speaker,
                tick=self._board.sim_tick(),
            )

    def _record_interruptions(self, turns: list[PlannedTurn]) -> None:
        tick = self._board.sim_tick()
        for turn in turns:
            if not turn.interrupted or not turn.reason:
                continue
            self._interruptions.append(
                {
                    "character": turn.character_id,
                    "action": turn.action.action_id,
                    "target": turn.action.target_id or "",
                    "reason": turn.reason,
                    "location": self._board.location(turn.character_id),
                    "tick": tick,
                }
            )

    def _register_searches(self, turns: list[PlannedTurn]) -> None:
        """被遮蔽挡住行动的观察者记下目标方位，下一次即可锁定。"""
        tick = self._board.sim_tick()
        for turn in turns:
            if turn.locked and turn.action.target_id:
                self._perception.remember(turn.character_id, turn.action.target_id, tick)

    def _acquire(self, turn: PlannedTurn) -> str | None:
        """敌对行动需要能看见目标。目标完全遮蔽时无法锁定，转为重规划。"""
        action = turn.action
        if not is_hostile(action.category) or not action.target_id:
            return None
        actor = turn.character_id
        target = action.target_id
        if target == actor or target not in self._bundle.characters:
            return None
        if self._board.location(actor) != self._board.location(target):
            return None
        if self._perception.aware(actor, target):
            return None
        if self._perception.cover(actor, target) >= 1.0:
            return "目标被遮蔽，无法锁定"
        return None

    def _advance_world(self, ticks: float, report: SimulationReport) -> None:
        if ticks <= 0:
            return
        events = self._world.tick(ticks)
        self._last_events.extend(events)
        report.events += len(events)
        report.phases.append(SimulationPhase.TIME.value)
        self._relations.decay(self._bundle.world.relation_decay, self._board.sim_tick(), ticks)
        alerts = self._world.resources.tick(ticks)
        self._apply_resource_alerts(alerts)
        report.resource_alerts += len(alerts)
        report.phases.append(SimulationPhase.SETTLE.value)

    def _timeline(self, planned: list[PlannedTurn], start: float, span: float) -> list[tuple[float, list[PlannedTurn]]]:
        window = max(0.0, float(self._tuning.window))
        groups: dict[float, list[PlannedTurn]] = {}
        for turn in planned:
            end = (
                turn.end_tick
                if turn.end_tick > start
                else start + max(0.001, float(getattr(turn.action, "actual_duration", 1) or 1))
            )
            offset = min(span, end - start)
            if offset <= 0:
                continue
            completion = start + offset if window <= 0 else start + math.ceil(offset / window) * window
            groups.setdefault(min(start + span, completion), []).append(turn)
        return [(completion, groups[completion]) for completion in sorted(groups)]

    def _apply_group(self, group: list[PlannedTurn], protagonist: str) -> int:
        applied = sum(1 for turn in group if not turn.interrupted)
        if not self._tuning.isolate or len(group) <= 1:
            for turn in group:
                self._apply_npc(turn, protagonist)
            return applied
        base = self._board.snapshot()
        results: list[tuple[PlannedTurn, Any, list[WorldEvent], list[tuple[str, Any]]]] = []
        for turn in sorted(group, key=lambda item: (item.priority, item.character_id)):
            self._board.replace(copy.deepcopy(base))
            self._rebuild()
            broadcasts, emitted = self._apply_isolated(turn, protagonist)
            results.append((turn, self._board.snapshot(), broadcasts, emitted))
        patches = [diff(base, result) for _, result, _, _ in sorted(results, key=lambda item: item[0].priority)]
        self._board.replace(merge(base, patches))
        self._rebuild()
        self._side_effects += self._replay_side_effects(results)
        self._isolated += len(group)
        return applied

    def _rebuild(self) -> None:
        """重建世界派生缓存，保证隔离推演不读取过期索引。"""
        self._world.rebuild()
        self._perception.reload()
        self._relations.reload()
        self._intents.reload()

    def _apply_isolated(self, turn: PlannedTurn, protagonist: str) -> tuple[list[WorldEvent], list[tuple[str, Any]]]:
        self._world.events.begin_capture()
        original_emit = self._context.emit
        emitted: list[tuple[str, Any]] = []
        self._context.emit = lambda event_type, data: emitted.append((event_type, data))
        try:
            self._apply_npc(turn, protagonist)
        finally:
            self._context.emit = original_emit
            broadcasts = self._world.events.end_capture()
        return broadcasts, emitted

    def _replay_side_effects(
        self, results: list[tuple[PlannedTurn, Any, list[WorldEvent], list[tuple[str, Any]]]]
    ) -> int:
        seen: set[str] = set()
        count = 0
        for turn, _, broadcasts, emitted in sorted(results, key=lambda item: item[0].priority):
            for event in broadcasts:
                if event.event_id in seen:
                    continue
                seen.add(event.event_id)
                self._world.broadcast(event)
                count += 1
            for event_type, data in emitted:
                self._context.emit(event_type, data)
                count += 1
        return count

    def _apply_resource_alerts(self, alerts: list[Any]) -> None:
        for alert in alerts:
            effects = alert.effects or {}
            character_id = alert.character_id
            goal_id = str(effects.get("goal_id", ""))
            if goal_id and self._goals.has(goal_id):
                self._goals.adjust_urgency(goal_id, float(effects.get("urgency", 15.0)), character_id)
            need_id = str(effects.get("need_id", ""))
            if need_id and self._needs.has(character_id, need_id):
                self._needs.adjust(character_id, need_id, float(effects.get("need", -10.0)))
            if alert.kind == "depleted" and effects.get("kill"):
                self._world.handle_death(character_id)
                continue
            content = str(effects.get("broadcast", ""))
            if content:
                self._world.broadcast(
                    WorldEvent(
                        event_id=f"resource_{self._board.sim_tick()}_{character_id}_{alert.resource_id}",
                        type="resource_critical",
                        source=character_id,
                        location=self._board.location(character_id),
                        tick=self._board.sim_tick(),
                        content=content,
                    )
                )

    def _plan_turns(self, ticks: float) -> tuple[int, list[PlannedTurn]]:
        if not self._tuning.enabled:
            return 0, []
        protagonist = self._bundle.meta.protagonist
        tick = self._board.sim_tick()
        tickets: list[AgentTicket] = []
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
            tickets.append(
                AgentTicket(
                    character_id=character_id,
                    frequency=self._frequency(character_id),
                    priority=self._priority(character_id),
                )
            )
        chapter = int(self._board.get("current_chapter", 1) or 1)
        due_ids = self._scheduler.due(tickets, ticks, tick)
        planned: list[PlannedTurn] = []
        for character_id in due_ids:
            budget_key = f"npc_actions.{chapter}.{character_id}"
            if int(self._board.get(budget_key, 0) or 0) >= self._tuning.actions_per_chapter:
                continue
            turn = self._plan_npc(character_id)
            if turn is None:
                continue
            self._board.set(budget_key, int(self._board.get(budget_key, 0) or 0) + 1)
            planned.append(turn)
        return len(due_ids), planned

    def _priority(self, character_id: str) -> int:
        character = self._bundle.character(character_id)
        return character.tier * 10 + int(character.pov_weight)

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

    def absorb_rumors(self, character_id: str) -> None:
        reliability = float(self._bundle.world.belief_settings.get("rumor_confidence", 0.5) or 0.5)
        for rumor in self._world.rumors.get_rumors(self._board.location(character_id)):
            content = str(rumor.get("content", ""))
            if not content:
                continue
            self._beliefs.hold(
                character_id,
                f"rumor:{rumor.get('rumor_id', content[:24])}",
                content,
                float(rumor.get("reliability", 1.0) or 1.0) * reliability,
                source="rumor",
            )

    def _plan_npc(self, character_id: str) -> PlannedTurn | None:
        self.absorb_rumors(character_id)
        if not self._world.factions.faction_of(character_id):
            self._world.factions.try_recruit(character_id)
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
                plan = self._planner.plan(character_id, goal_id, self._board.sim_tick(), scene)
                action = self._plan_executor.next_action(character_id, plan, arbitration.dominant)
            if action is None:
                return None
            profile = self._bundle.action(action.action_id)
            items = self._board.items(character_id)
            missing = [item for item in profile.required_items if item not in items]
            start_tick = self._board.sim_tick()
            duration = max(0.001, float(getattr(action, "actual_duration", 1) or 1))
            turn = PlannedTurn(
                character_id=character_id,
                priority=self._priority(character_id),
                action=action,
                plan=plan,
                arbitration=arbitration,
                scene=scene,
                start_tick=start_tick,
                end_tick=start_tick + duration,
            )
            if missing:
                turn.interrupted = True
                turn.reason = f"缺少物品：{'、'.join(missing)}"
            return turn
        finally:
            self._board.set("scene", previous)

    def _apply_npc(self, turn: PlannedTurn, protagonist: str) -> bool:
        previous = self._board.scene()
        self._board.set("scene", turn.scene)
        try:
            if turn.interrupted:
                reason = turn.reason
                turn.plan.fail(reason)
                turn.notes.append(reason)
                self._record_outcome(turn.character_id, turn.plan)
                self._context.emit(
                    "npc.interrupted",
                    {
                        "character": turn.character_id,
                        "action": turn.action.action_id,
                        "reason": reason,
                        "chapter": int(self._board.get("current_chapter", 1) or 1),
                    },
                )
                if not self._replan_npc(turn):
                    self._store_plan(turn.character_id, turn.plan)
                    return False
                self._context.emit(
                    "npc.replanned",
                    {
                        "character": turn.character_id,
                        "action": turn.action.action_id,
                        "chapter": int(self._board.get("current_chapter", 1) or 1),
                    },
                )
            self._executor.execute(
                int(self._board.get("current_chapter", 1) or 1),
                turn.character_id,
                turn.arbitration,
                render=False,
                advance=False,
                simulate=True,
                action=turn.action,
            )
            self._update_relations(turn.character_id, turn.action)
            if turn.action.target_id and turn.action.target_id != turn.character_id and is_social(turn.action.category):
                dialogue = self._conversations.render(
                    turn.character_id,
                    turn.action.target_id,
                    turn.action.action_id,
                    self._board.location(turn.character_id),
                )
                if dialogue is not None:
                    self._broadcast_dialogue(dialogue, protagonist)
                self._share_awareness(turn.character_id, turn.action.target_id)
            turn.plan.advance(turn.action.action_id)
            if turn.plan.status == "completed":
                category = self._record_outcome(turn.character_id, turn.plan)
                self._intents.learner.record(
                    turn.character_id,
                    [self._bundle.action(step.action_id).category for step in turn.plan.steps],
                    category,
                    turn.plan.success,
                    self._board.sim_tick(),
                )
                self._board.delete(f"plans.{turn.character_id}")
            else:
                self._store_plan(turn.character_id, turn.plan)
            self._broadcast(turn.character_id, turn.action, protagonist)
            self._world.factions.update_control(self._board.location(turn.character_id))
            return True
        finally:
            self._board.set("scene", previous)

    def _replan_npc(self, turn: PlannedTurn) -> bool:
        if turn.plan is None or not turn.plan.goal_id:
            return False
        plan = self._planner.plan(
            turn.character_id,
            turn.plan.goal_id,
            self._board.sim_tick(),
            turn.scene,
            exclude={turn.action.action_id},
        )
        if not plan.steps:
            return False
        action = self._plan_executor.next_action(turn.character_id, plan, turn.arbitration.dominant)
        if action is None or action.action_id == turn.action.action_id:
            return False
        if (
            action.target_id == turn.action.target_id
            and is_hostile(action.category)
            and is_hostile(turn.action.category)
        ):
            return False
        turn.plan = plan
        turn.action = action
        turn.end_tick = turn.start_tick + max(0.001, float(getattr(action, "actual_duration", 1) or 1))
        turn.interrupted = False
        turn.reason = ""
        turn.notes.append("重规划后重试")
        self._replanned += 1
        return True

    def _record_outcome(self, character_id: str, plan: Plan) -> str:
        category = self._planner.category(plan.goal_id, character_id)
        self._plan_memory.record(
            PlanOutcome(
                goal_id=plan.goal_id,
                steps=[step.action_id for step in plan.steps],
                category=category,
                success=plan.success,
                reason=next((step.reason for step in plan.steps if step.reason), ""),
                tick=self._board.sim_tick(),
                chapter=int(self._board.get("current_chapter", 1) or 1),
            )
        )
        return category

    def _store_plan(self, character_id: str, plan: Plan) -> None:
        if plan.status == "completed":
            self._board.delete(f"plans.{character_id}")
        else:
            self._board.set(f"plans.{character_id}", plan.to_dict())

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
        if is_physical(action.category):
            return "blood"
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
        tone = relation_tone(action.category)
        if tone == "hostile":
            self._relations.adjust(character_id, target, -6, tick, action.action_id)
            self._relations.adjust(target, character_id, -4, tick, action.action_id)
        elif tone == "friendly":
            self._relations.adjust(character_id, target, 2, tick, action.action_id)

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
                loudness=profile.loudness,
                data={
                    "action": action.action_id,
                    "category": action.category,
                    "target": target,
                },
            )
        )
