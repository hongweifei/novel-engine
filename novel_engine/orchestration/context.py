"""编排上下文：把引擎持有的领域系统与运行时状态传给章节流水线。"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Any, Callable

from novel_engine.agency.conversation import ConversationRenderer
from novel_engine.agency.dialogue import DialogueProfiles
from novel_engine.ai.diagnostician import SceneDiagnostician
from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.events import Emit, utc_now
from novel_engine.core.models import Chapter
from novel_engine.core.rng import Rng
from novel_engine.decision.behavior_tree import BehaviorTreeEngine
from novel_engine.decision.goals import GoalSystem
from novel_engine.decision.memory import MemorySystem
from novel_engine.decision.needs import NeedSystem
from novel_engine.decision.power import PowerSystem
from novel_engine.expression.layer import ExpressionLayer
from novel_engine.market.beats import BeatLedger
from novel_engine.market.evaluator import MarketEvaluator
from novel_engine.market.growth import GrowthLedger
from novel_engine.narrative.structure import NarrativeStructure
from novel_engine.orchestration.pov import PovManager
from novel_engine.orchestration.project import ProjectStore
from novel_engine.state.clock import SceneClock
from novel_engine.state.names import NameRegistry
from novel_engine.state.props import PropLedger
from novel_engine.tuning.schemas import TuningConfig
from novel_engine.world.layer import WorldLayer
from novel_engine.world.perception import PerceptionSystem
from novel_engine.world.relations import RelationGraph


@dataclass
class RenderStats:
    llm_scenes: int = 0
    template_scenes: int = 0
    fallbacks: int = 0
    last_error: str | None = None

    def record(self, source: str, error: str | None = None) -> None:
        if source == "llm":
            self.llm_scenes += 1
            return
        self.template_scenes += 1
        if error:
            self.fallbacks += 1
            self.last_error = error

    def to_dict(self) -> dict[str, Any]:
        return {
            "llm_scenes": self.llm_scenes,
            "template_scenes": self.template_scenes,
            "fallbacks": self.fallbacks,
            "last_error": self.last_error,
        }


@dataclass
class EngineContext:
    bundle: ConfigBundle
    blackboard: Blackboard
    goals: GoalSystem
    needs: NeedSystem
    memory: MemorySystem
    power: PowerSystem
    narrative: NarrativeStructure
    world: WorldLayer
    behavior: BehaviorTreeEngine
    expression: ExpressionLayer
    pov: PovManager
    market: MarketEvaluator
    beats: BeatLedger
    growth: GrowthLedger
    diagnosis: SceneDiagnostician
    props: PropLedger
    names: NameRegistry
    clock: SceneClock
    relations: RelationGraph
    relations_voice: DialogueProfiles
    conversations: ConversationRenderer
    perception: PerceptionSystem
    rng: Rng
    emit: Emit
    stop: threading.Event
    store: ProjectStore
    chapters: list[Chapter] = field(default_factory=list)
    critiques: list[dict[str, Any]] = field(default_factory=list)
    meta: dict[str, Any] = field(default_factory=dict)
    render_stats: RenderStats = field(default_factory=RenderStats)
    tuning: TuningConfig = field(default_factory=TuningConfig)
    evaluate: Callable[[Chapter], None] = lambda chapter: None
    simulation: Any = None
    beliefs: Any = None
    intents: Any = None

    def persist(self) -> None:
        self.meta["updated_at"] = utc_now()
        self.store.save(self.meta, self.blackboard.snapshot(), self.chapters, self.critiques)
