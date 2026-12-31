"""局势：把世界事件、计划、信念与关系整理成章节可以认领的局面。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from novel_engine.core.action_categories import CONFRONTATION, INVESTIGATION, MOVEMENT, REST

KIND_HOSTILE = "hostile_present"
KIND_THREAT = "threat_afoot"
KIND_CLUE = "fresh_clue"
KIND_COST = "cost_due"
KIND_CALM = "calm"

CATEGORY_BY_KIND = {
    KIND_HOSTILE: CONFRONTATION,
    KIND_THREAT: MOVEMENT,
    KIND_CLUE: INVESTIGATION,
    KIND_COST: REST,
    KIND_CALM: "",
}

OBSTACLE_BY_KIND = {
    KIND_HOSTILE: "hostile_present",
    KIND_THREAT: "distance",
    KIND_CLUE: "missing_piece",
    KIND_COST: "cost",
    KIND_CALM: "none",
}

URGENCY_BY_KIND = {
    KIND_HOSTILE: 0.9,
    KIND_THREAT: 0.75,
    KIND_COST: 0.7,
    KIND_CLUE: 0.55,
    KIND_CALM: 0.2,
}


@dataclass
class Situation:
    """一个时刻的局面：发生了什么、谁在场、下一步该做什么。"""

    kind: str = KIND_CALM
    actor: str = ""
    actor_name: str = ""
    location: str = ""
    event: str = ""
    thread_goal: str = ""
    participants: list[str] = field(default_factory=list)
    obstacle: str = "none"
    category: str = ""
    urgency: float = 0.2

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Situation:
        return cls(**data)


def build_situation(context: Any, protagonist: str, since_tick: int) -> Situation:
    """按威胁、线索与代价的顺序认领当前局面。"""
    board = context.blackboard
    world = context.world
    location = str(board.location(protagonist))
    present = [item for item in world.get_present_characters(location) if item != protagonist]
    events = _events(context, protagonist, since_tick)

    actor = _hostile_present(context, protagonist, present)
    if actor:
        return _compose(
            context,
            protagonist,
            KIND_HOSTILE,
            actor=actor,
            location=location,
            event=_event_content(_latest_event(events, actor)),
            participants=present,
        )

    thread = _moving_thread(context, protagonist)
    if thread is not None:
        return _compose(
            context,
            protagonist,
            KIND_THREAT,
            actor=thread["actor"],
            location=thread["location"],
            event=thread["goal"],
            participants=present,
            thread_goal=thread["goal"],
        )

    latest = _latest_event(events, "")
    if latest is not None:
        return _compose(
            context,
            protagonist,
            KIND_CLUE,
            actor=str(latest.get("source", "")),
            location=str(latest.get("location", "")),
            event=_event_content(latest),
            participants=present,
        )

    if _cost_due(context, protagonist):
        return _compose(context, protagonist, KIND_COST, location=location, participants=present)

    return _compose(context, protagonist, KIND_CALM, location=location, participants=present)


def _compose(
    context: Any,
    protagonist: str,
    kind: str,
    actor: str = "",
    location: str = "",
    event: str = "",
    participants: list[str] | None = None,
    thread_goal: str = "",
) -> Situation:
    name = context.blackboard.name(actor) if actor else ""
    return Situation(
        kind=kind,
        actor=actor,
        actor_name=name,
        location=location or str(context.blackboard.location(protagonist)),
        event=event,
        thread_goal=thread_goal,
        participants=list(participants or []),
        obstacle=OBSTACLE_BY_KIND[kind],
        category=CATEGORY_BY_KIND[kind],
        urgency=URGENCY_BY_KIND[kind],
    )


def _events(context: Any, protagonist: str, since_tick: int) -> list[dict[str, Any]]:
    perception = context.perception
    if perception is None:
        return []
    events = perception.peek(protagonist, since_tick)
    return sorted(events, key=lambda item: float(item.get("tick", 0) or 0), reverse=True)


def _latest_event(events: list[dict[str, Any]], actor: str) -> dict[str, Any] | None:
    for event in events:
        if not event.get("content"):
            continue
        if actor and event.get("source") != actor:
            continue
        return event
    return None


def _event_content(event: dict[str, Any] | None) -> str:
    return str(event.get("content", "")) if event else ""


def _hostile_present(context: Any, protagonist: str, present: list[str]) -> str:
    if not present:
        return ""
    intents = context.intents.snapshot(protagonist) if context.intents is not None else []
    suspect = {intent.actor for intent in intents if intent.hostile and intent.confidence >= 0.4}
    known = {edge.target for edge in context.relations.hostiles(protagonist)}
    for actor in present:
        if actor in suspect or actor in known:
            return actor
    faction = context.world.factions
    for actor in present:
        if faction.attitude(protagonist, actor) <= -0.4:
            return actor
    return ""


def _moving_thread(context: Any, protagonist: str) -> dict[str, str] | None:
    board = context.blackboard
    current = str(board.location(protagonist))
    plans = board.get("plans", {}) or {}
    best: dict[str, str] | None = None
    for actor, data in plans.items():
        if actor == protagonist or not isinstance(data, dict):
            continue
        if str(data.get("status", "")) not in {"", "active"}:
            continue
        step = _current_step(data)
        if step is None:
            continue
        target = str(step.get("location", "") or "")
        if not target or target == current:
            continue
        goal = str(step.get("goal", "") or "")
        if not goal:
            continue
        candidate = {"actor": str(actor), "location": target, "goal": goal}
        if best is None or _thread_rank(context, protagonist, actor) > _thread_rank(
            context, protagonist, best["actor"]
        ):
            best = candidate
    return best


def _current_step(plan: dict[str, Any]) -> dict[str, Any] | None:
    for step in plan.get("steps", []) or []:
        if isinstance(step, dict) and step.get("status") in {"pending", "running"}:
            return step
    return None


def _thread_rank(context: Any, protagonist: str, actor: str) -> int:
    if actor in {edge.target for edge in context.relations.hostiles(protagonist)}:
        return 2
    intents = context.intents.snapshot(protagonist) if context.intents is not None else []
    if any(intent.actor == actor and intent.hostile for intent in intents):
        return 1
    return 0


def _cost_due(context: Any, protagonist: str) -> bool:
    character = context.blackboard.current(protagonist)
    if int(character.get("hp", 100) or 0) <= 25:
        return True
    needs = context.blackboard.get(f"characters.{protagonist}.needs", {}) or {}
    return any(float(entry.get("value", 100) or 0) <= 10 for entry in needs.values() if isinstance(entry, dict))
