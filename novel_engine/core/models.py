"""运行时数据模型。所有跨层对象都在这里定义，序列化方法供检查点使用。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from novel_engine.core.events import utc_now


@dataclass
class Goal:
    id: str
    owner: str
    priority: int
    lifetime: str
    statement: str
    activation: dict[str, Any]
    completion: dict[str, Any]
    origin: dict[str, Any] | None = None
    scene_goal: str = ""
    taboo: list[str] = field(default_factory=list)
    state: str = "latent"
    urgency: float = 0.0
    last_dominant_chapter: int = -999
    completed_at: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Goal:
        return cls(
            id=data["id"],
            owner=data["owner"],
            priority=int(data["priority"]),
            lifetime=data.get("lifetime", "persistent"),
            statement=data.get("statement", ""),
            activation=data.get("activation", {}),
            completion=data.get("completion", {}),
            origin=data.get("origin"),
            scene_goal=data.get("scene_goal", ""),
            taboo=list(data.get("taboo", [])),
            state=data.get("state", "latent"),
            urgency=float(data.get("urgency", 0.0)),
            last_dominant_chapter=int(data.get("last_dominant_chapter", -999)),
            completed_at=data.get("completed_at"),
        )


@dataclass
class Need:
    id: str
    owner: str
    kind: str
    value: float
    decay: dict[str, Any] = field(default_factory=dict)
    satisfy: list[str] = field(default_factory=list)
    threshold: dict[str, float] = field(default_factory=dict)
    on_urgent: dict[str, Any] = field(default_factory=dict)
    on_critical: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Need:
        return cls(
            id=data["id"],
            owner=data["owner"],
            kind=data.get("kind", "psychological"),
            value=float(data.get("value", 50)),
            decay=data.get("decay", {}),
            satisfy=list(data.get("satisfy", [])),
            threshold=data.get("threshold", {"urgent": 30, "critical": 15}),
            on_urgent=data.get("on_urgent", {}),
            on_critical=data.get("on_critical", {}),
        )


@dataclass
class MemoryEntry:
    memory_id: str
    owner: str
    type: str
    tick: int
    location: str
    participants: list[str]
    content: str
    importance: float
    trigger: dict[str, Any] = field(default_factory=dict)
    effects: dict[str, Any] = field(default_factory=dict)
    decay: dict[str, Any] = field(default_factory=dict)
    triggered_chapter: int | None = None
    recall_count: int = 0
    summary: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MemoryEntry:
        return cls(
            memory_id=data["memory_id"],
            owner=data["owner"],
            type=data.get("type", "episodic"),
            tick=int(data.get("tick", 0)),
            location=data.get("location", ""),
            participants=list(data.get("participants", [])),
            content=data.get("content", ""),
            importance=float(data.get("importance", 50)),
            trigger=data.get("trigger", {}),
            effects=data.get("effects", {}),
            decay=data.get("decay", {}),
            triggered_chapter=data.get("triggered_chapter"),
            recall_count=int(data.get("recall_count", 0)),
            summary=data.get("summary"),
        )


@dataclass
class CharacterState:
    id: str
    name: str
    role: str
    tier: int
    persistent: dict[str, Any] = field(default_factory=dict)
    current: dict[str, Any] = field(default_factory=dict)
    known: dict[str, Any] = field(default_factory=dict)
    goals: list[Goal] = field(default_factory=list)
    needs: list[Need] = field(default_factory=list)
    language_fingerprint: dict[str, Any] = field(default_factory=dict)
    behavior_tree_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "role": self.role,
            "tier": self.tier,
            "persistent": self.persistent,
            "current": self.current,
            "known": self.known,
            "goals": [goal.to_dict() for goal in self.goals],
            "needs": [need.to_dict() for need in self.needs],
            "language_fingerprint": self.language_fingerprint,
            "behavior_tree_id": self.behavior_tree_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CharacterState:
        return cls(
            id=data["id"],
            name=data["name"],
            role=data.get("role", "npc"),
            tier=int(data.get("tier", 0)),
            persistent=data.get("persistent", {}),
            current=data.get("current", {}),
            known=data.get("known", {}),
            goals=[Goal.from_dict(item) for item in data.get("goals", [])],
            needs=[Need.from_dict(item) for item in data.get("needs", [])],
            language_fingerprint=data.get("language_fingerprint", {}),
            behavior_tree_id=data.get("behavior_tree_id"),
        )


@dataclass
class ActionResult:
    action_id: str
    character_id: str
    params: dict[str, Any] = field(default_factory=dict)
    style_tags: list[str] = field(default_factory=list)
    base_duration: int = 1
    actual_duration: int = 1
    category: str = ""
    render_mode: str = "narrative"
    triggers_dialogue_manager: bool = False
    triggers_rule_check: bool = False
    target_id: str | None = None
    scene: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ActionResult:
        return cls(**data)


@dataclass
class WorldEvent:
    event_id: str
    type: str
    source: str
    location: str
    tick: float
    content: str
    visibility: str = "public"
    scent: str = ""
    loudness: float = 1.0
    importance: float = 50.0
    causes: list[str] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WorldEvent:
        return cls(**data)


@dataclass
class Rumor:
    rumor_id: str
    content: str
    origin: dict[str, Any]
    path: list[str] = field(default_factory=list)
    current_reach: list[str] = field(default_factory=list)
    spread_radius: int = 2
    reliability: float = 1.0
    carriers: list[str] = field(default_factory=list)
    mutations: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Rumor:
        return cls(**data)


@dataclass
class Chapter:
    number: int
    title: str
    text: str
    word_count: int
    phase: str
    arc: str
    intensity: float
    created_at: str = field(default_factory=utc_now)
    actions: list[dict[str, Any]] = field(default_factory=list)
    memories: list[str] = field(default_factory=list)
    events: list[str] = field(default_factory=list)
    evaluation: dict[str, Any] | None = None
    market: dict[str, Any] = field(default_factory=dict)
    scenes: list[dict[str, Any]] = field(default_factory=list)
    images: list[dict[str, Any]] = field(default_factory=list)
    outline: dict[str, Any] | None = None
    report: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Chapter:
        return cls(**data)

    def summary(self, length: int = 120) -> str:
        plain = "".join(self.text.split())
        return plain[:length] + ("…" if len(plain) > length else "")


@dataclass
class EvaluationResult:
    scores: dict[str, dict[str, Any]]
    risk_signals: list[dict[str, Any]]
    weight_adjustments: list[dict[str, Any]]
    narrative_guidance: list[dict[str, Any]]
    comment: str
    source: str = "heuristic"
    model: str = "本地规则评估器"
    created_at: str = field(default_factory=utc_now)
    metrics: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> EvaluationResult:
        return cls(**data)


@dataclass
class Checkpoint:
    checkpoint_version: int
    saved_at_tick: int
    saved_chapter: int
    blackboard: dict[str, Any]
    active_dialogue_sessions: list[dict[str, Any]] = field(default_factory=list)
    foreshadowing_registry: list[dict[str, Any]] = field(default_factory=list)
    excluded_from_checkpoint: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Checkpoint:
        return cls(**data)


@dataclass
class ArbitrationResult:
    dominant: Goal | None
    constraints: list[Goal]
    forbidden_actions: set[str]
    tone_limits: list[str]
    avoid_topics: list[str]
    avoid_register: list[str]

    def to_dict(self) -> dict[str, Any]:
        return {
            "dominant": self.dominant.to_dict() if self.dominant else None,
            "constraints": [goal.to_dict() for goal in self.constraints],
            "forbidden_actions": sorted(self.forbidden_actions),
            "tone_limits": self.tone_limits,
            "avoid_topics": self.avoid_topics,
            "avoid_register": self.avoid_register,
        }


@dataclass
class MemoryHit:
    entry: MemoryEntry
    score: float
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"entry": self.entry.to_dict(), "score": self.score, "reasons": self.reasons}


@dataclass
class ValidationResult:
    text: str
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


@dataclass
class Scene:
    scene_id: str
    chapter: int
    protagonist: str
    goal: str
    obstacle: str
    location: str
    participants: list[str] = field(default_factory=list)
    tick_start: int = 0
    tick_end: int = 0
    tension_curve: list[float] = field(default_factory=list)
    turn: str = ""
    exit: str = ""
    status: str = "planned"
    goal_id: str = ""
    action_ids: list[str] = field(default_factory=list)
    release: bool = False
    beat_index: int = 0
    primary_action: str = ""
    situation: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Scene:
        return cls(**data)
