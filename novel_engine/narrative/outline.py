"""章节大纲：把一章拆成有目标、决策、代价与证据变化的节拍。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.locations import location_type as resolve_location_type
from novel_engine.core.models import Goal


@dataclass
class Beat:
    index: int
    goal: str
    decision: str
    cost: str
    evidence: str
    primary_action: str = ""
    release: bool = False
    completed: bool = False
    stalled: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Beat:
        return cls(**data)


@dataclass
class ChapterOutline:
    chapter: int
    beats: list[Beat] = field(default_factory=list)
    hook: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "chapter": self.chapter,
            "hook": self.hook,
            "beats": [beat.to_dict() for beat in self.beats],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChapterOutline:
        return cls(
            chapter=int(data.get("chapter", 0) or 0),
            hook=str(data.get("hook", "")),
            beats=[Beat.from_dict(item) for item in data.get("beats", [])],
        )

    def current(self) -> Beat | None:
        for beat in self.beats:
            if not beat.completed:
                return beat
        return None


CONSEQUENCE_GOALS = [
    "把刚拿到的证据带出山门",
    "处理这一场的代价",
    "确认身后的跟踪者",
    "把伤处理完再走",
]


class OutlinePlanner:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard) -> None:
        self._bundle = bundle
        self._blackboard = blackboard

    def _directive(self) -> tuple[int, bool]:
        """读上一章的市场结果，决定本章增加几个节拍与是否提前释放伏笔。"""
        last = self._blackboard.get("market.last")
        if not isinstance(last, dict) or not last:
            return 0, False
        floor = float(last.get("floor", 0) or 0)
        retention = float(last.get("retention", 0) or 0)
        if retention >= floor:
            return 0, False
        shortfall = float(last.get("required_beats", 0) or 0) - float(last.get("mid_beats", 0) or 0)
        extra = 0 if shortfall <= 0 else min(2, max(1, int(shortfall)))
        return extra, not bool(last.get("closing", False))

    def plan(
        self,
        chapter: int,
        protagonist: str,
        dominant: Goal | None,
        release: bool = False,
    ) -> ChapterOutline:
        location = self._blackboard.location(protagonist)
        goals = self._scene_goals(protagonist, dominant, location)
        decisions = self._decisions()
        costs = self._costs()
        evidence = self._evidence()
        actions = self._primary_actions(dominant)
        extra, forced = self._directive()
        release = release or forced
        beats: list[Beat] = []
        for index in range(max(4, int(self._bundle.recipe.pace.scenes)) + extra):
            beats.append(
                Beat(
                    index=index,
                    goal=goals[index] if index < len(goals) else CONSEQUENCE_GOALS[index % len(CONSEQUENCE_GOALS)],
                    decision=decisions[index % len(decisions)],
                    cost=costs[index % len(costs)],
                    evidence=evidence[index % len(evidence)],
                    primary_action=actions[index % len(actions)],
                    release=release and index == 2,
                )
            )
        return ChapterOutline(chapter=chapter, beats=beats)

    def extend(
        self,
        outline: ChapterOutline,
        protagonist: str,
        dominant: Goal | None,
    ) -> Beat:
        location = self._blackboard.location(protagonist)
        pool = self._scene_goals(protagonist, dominant, location)
        used = {beat.goal for beat in outline.beats}
        candidates = [goal for goal in pool if goal not in used] or pool
        index = len(outline.beats)
        beat = Beat(
            index=index,
            goal=candidates[index] if index < len(candidates) else CONSEQUENCE_GOALS[index % len(CONSEQUENCE_GOALS)],
            decision=self._decisions()[index % 3],
            cost=self._costs()[index % 3],
            evidence=self._evidence()[index % 3],
            primary_action=self._primary_actions(dominant)[index % 3],
        )
        outline.beats.append(beat)
        return beat

    def _scene_goals(self, protagonist: str, dominant: Goal | None, location: str) -> list[str]:
        if dominant is None:
            return [self._bundle.narrative.scene_text.default_goal]
        config = next(
            (item for item in self._bundle.character(protagonist).goals if item.id == dominant.id),
            None,
        )
        if config is None:
            return [dominant.scene_goal or dominant.statement]
        location_key = resolve_location_type(self._bundle, self._blackboard, location)
        pool = config.scene_goals_by_location.get(location_key) or config.scene_goals
        return list(pool) or [config.scene_goal or dominant.statement]

    def _decisions(self) -> list[str]:
        intent = self._bundle.narrative.authorial_intent
        if intent and intent.value_opposition:
            pole = intent.value_opposition[0]
            return [
                f"在{pole.pole_a}与{pole.pole_b}之间选一个",
                f"为{pole.pole_a}付出一次代价",
                f"把{pole.pole_b}的底线说清楚",
            ]
        return ["把证据摊到对方面前", "先问清对方的来意", "用一次交手逼出真话"]

    def _costs(self) -> list[str]:
        return ["暴露自己的行踪", "失去一个可以回旋的盟友", "让对方先一步离开"]

    def _evidence(self) -> list[str]:
        return ["拿到一件能对上时间的物证", "确认一个名字与现场的对应", "让一件物证改变持有人"]

    def _primary_actions(self, dominant: Goal | None) -> list[str]:
        if dominant is None:
            return self._generic_actions()
        scored: list[tuple[float, str]] = []
        for action_id, profile in self._bundle.actions.items():
            affinity = float(profile.goal_affinity.get(dominant.id, 0.0))
            if affinity > 0:
                scored.append((affinity, action_id))
        scored.sort(reverse=True)
        return [action_id for _, action_id in scored[:4]] or self._generic_actions()

    def _generic_actions(self) -> list[str]:
        actions = [
            action_id
            for action_id, profile in self._bundle.actions.items()
            if not profile.target and not profile.target_role
        ]
        return actions[:4]
