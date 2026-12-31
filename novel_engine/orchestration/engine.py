"""引擎门面：生命周期、状态、公共指令与章节流水线装配。"""

from __future__ import annotations

import os
import threading
from typing import Any

from novel_engine.agency.categories import GoalCategoryLearner
from novel_engine.agency.conversation import ConversationRenderer
from novel_engine.agency.dialogue import DialogueProfiles
from novel_engine.ai.ab_evaluator import ABEvaluator
from novel_engine.ai.client import LLMClientFactory
from novel_engine.ai.diagnostician import LLMSceneDiagnostician, SceneDiagnostician
from novel_engine.ai.evaluator import EvaluationPolicy, HeuristicEvaluator
from novel_engine.ai.readers import ReaderPanel, load_profiles
from novel_engine.config.repository import ConfigBundle, ConfigRepository
from novel_engine.core.blackboard import Blackboard
from novel_engine.core.conditions import ConditionContext
from novel_engine.core.events import Emit, utc_now
from novel_engine.core.models import Chapter, Checkpoint
from novel_engine.core.rng import Rng
from novel_engine.core.text import count_words
from novel_engine.decision.advisor import DecisionAdvisor
from novel_engine.decision.behavior_tree import BehaviorTreeEngine
from novel_engine.decision.goals import GoalSystem
from novel_engine.decision.memory import MemorySystem
from novel_engine.decision.needs import NeedSystem
from novel_engine.decision.power import PowerSystem, create_power_system
from novel_engine.errors import DecisionPending, EngineStateError
from novel_engine.expression.constraints import ConstraintRepairer
from novel_engine.expression.layer import ExpressionLayer
from novel_engine.expression.lexicon import LexiconRegistry
from novel_engine.expression.llm_renderer import LLMRenderer
from novel_engine.market.beats import BeatLedger
from novel_engine.market.evaluator import MarketEvaluator
from novel_engine.market.feedback import JsonlFeedbackSource
from novel_engine.market.growth import GrowthLedger
from novel_engine.narrative.structure import NarrativeStructure
from novel_engine.orchestration.assembler import ChapterAssembler
from novel_engine.orchestration.assets import AssetService
from novel_engine.orchestration.context import EngineContext, RenderStats
from novel_engine.orchestration.executor import ActionExecutor
from novel_engine.orchestration.intervention import match_intervention
from novel_engine.orchestration.locate import clamp_images, locate_scenes
from novel_engine.orchestration.pov import PovManager
from novel_engine.orchestration.project import CHECKPOINT_VERSION, ProjectStore
from novel_engine.orchestration.runner import ChapterRunner
from novel_engine.orchestration.scene_state import build_condition_context
from novel_engine.orchestration.simulation import WorldSimulation
from novel_engine.orchestration.state import build_initial_state
from novel_engine.orchestration.status import build_status
from novel_engine.reporting import enrich_report
from novel_engine.review.budget import BudgetLimits, BudgetTracker
from novel_engine.review.calibration import FeedbackCalibrator
from novel_engine.review.models import ReviewReport
from novel_engine.review.pipeline import ReviewPipeline
from novel_engine.review.repair import ChapterRepairer, RepairPlanner, review_guidance
from novel_engine.state.clock import SceneClock
from novel_engine.state.names import NameRegistry
from novel_engine.state.props import PropLedger
from novel_engine.tuning.bandit import LinearContextualBandit
from novel_engine.tuning.editorial import EditorialReviewer
from novel_engine.tuning.log import TuningLogger
from novel_engine.tuning.objective import ObjectiveResult, QualityObjective
from novel_engine.tuning.schemas import TuningConfig
from novel_engine.world.layer import WorldLayer
from novel_engine.world.perception import PerceptionSystem
from novel_engine.world.relations import RelationGraph


class Engine:
    def __init__(
        self,
        repository: ConfigRepository,
        store: ProjectStore,
        emit: Emit | None = None,
        rng: Rng | None = None,
        evaluator: Any = None,
        tuning: TuningConfig | None = None,
    ) -> None:
        self._repository = repository
        self._store = store
        self._assets: AssetService | None = None
        self._emit = emit or (lambda event_type, data: None)
        self._rng = rng or Rng()
        self._rng_seeded = rng is not None
        self._evaluator = evaluator
        self._tuning_override = tuning
        self._tuning = tuning or TuningConfig()
        self._policy = EvaluationPolicy()
        self._blocked: dict[str, Any] = {}
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._phase = "idle"
        self._last_error: str | None = None
        self._bundle: ConfigBundle | None = None
        self._blackboard: Blackboard | None = None
        self._meta: dict[str, Any] | None = None
        self._chapters: list[Chapter] = []
        self._critiques: list[dict[str, Any]] = []
        self._style = ""
        self._forced_action_id: str | None = None
        self._interactive_mode = False
        self._pending_choices: list[dict[str, Any]] = []
        self._ab_mode = False
        self._render_stats = RenderStats()
        self._power: PowerSystem | None = None
        self._goals: GoalSystem | None = None
        self._needs: NeedSystem | None = None
        self._memory: MemorySystem | None = None
        self._world: WorldLayer | None = None
        self._behavior: BehaviorTreeEngine | None = None
        self._expression: ExpressionLayer | None = None
        self._narrative: NarrativeStructure | None = None
        self._pov: PovManager | None = None
        self._context: EngineContext | None = None
        self._runner: ChapterRunner | None = None
        self._assembler: ChapterAssembler | None = None
        self._bandit: LinearContextualBandit | None = None
        self._advisor: DecisionAdvisor | None = None
        self._market: MarketEvaluator | None = None
        self._beats: BeatLedger | None = None
        self._growth: GrowthLedger | None = None
        self._diagnosis: SceneDiagnostician | None = None
        self._readers: ReaderPanel | None = None
        self._review: ReviewPipeline | None = None
        self._budget = BudgetTracker()
        self._clients = LLMClientFactory()
        self._run_logger = TuningLogger(None)
        self._repair: RepairPlanner | None = None
        self._calibration: FeedbackCalibrator | None = None
        self._chapter_repair: ChapterRepairer | None = None
        self._objective: QualityObjective | None = None
        self._editorial: EditorialReviewer | None = None
        self._logger = TuningLogger(None)
        self._last_objective: ObjectiveResult | None = None

    @property
    def phase(self) -> str:
        return self._phase

    @property
    def repository(self) -> ConfigRepository:
        return self._repository

    @property
    def store(self) -> ProjectStore:
        return self._store

    @property
    def blackboard(self) -> Blackboard | None:
        return self._blackboard

    @property
    def chapters(self) -> list[Chapter]:
        return list(self._chapters)

    @property
    def critiques(self) -> list[dict[str, Any]]:
        return list(self._critiques)

    @property
    def visual(self):
        """配图配置，未开始新书时为空。"""
        return self._bundle.visual if self._bundle else None

    def assets(self, task: str = "", chapter: int | None = None, scene_id: str = "") -> list[dict[str, Any]]:
        """当前书稿的配图资产。"""
        return self._assets.list(task, chapter, scene_id)

    def asset_path(self, asset_id: str):
        """配图文件路径，资产不存在或文件缺失时返回空。"""
        library = self._assets.library()
        asset = library.find(asset_id)
        if asset is None:
            return None
        path = library.path(asset)
        return path if path.exists() else None

    def generate_asset(
        self,
        task: str,
        chapter: int | None = None,
        scene_id: str = "",
        provider: str = "",
        prompt: str = "",
    ) -> dict[str, Any]:
        """生成一张配图并写入资产库。"""
        self._require_ready()
        asset = self._assets.generate(task, chapter, scene_id, provider, prompt)
        self._emit("asset.generated", {"task": task, "asset": asset["asset_id"]})
        return asset

    def illustrate(self, number: int) -> dict[str, Any]:
        """按场景挑选位置，为某一章插入正文插图。"""
        with self._lock:
            self._require_ready()
            chapter = next((item for item in self._chapters if item.number == number), None)
            if chapter is None:
                raise EngineStateError(f"章节不存在：{number}")
            images = self._assets.illustrate(chapter)
            chapter.images = images
            self._save()
            self._emit("chapter.illustrated", {"chapter": number, "count": len(images)})
            return {"chapter": number, "images": images}

    @property
    def bundle(self) -> ConfigBundle | None:
        return self._bundle

    @property
    def is_generating(self) -> bool:
        return self._phase == "generating"

    @property
    def style(self) -> str:
        return self._style

    @property
    def meta(self) -> dict[str, Any] | None:
        return self._meta

    @property
    def last_error(self) -> str | None:
        return self._last_error

    @property
    def render_stats(self) -> RenderStats:
        return self._render_stats

    @property
    def interactive(self) -> bool:
        return self._interactive_mode

    @property
    def pending_choices(self) -> list[dict[str, Any]]:
        return self._pending_choices

    @property
    def narrative(self) -> NarrativeStructure | None:
        return self._narrative

    @property
    def world(self) -> WorldLayer | None:
        return self._world

    @property
    def expression(self) -> ExpressionLayer | None:
        return self._expression

    @property
    def behavior(self) -> BehaviorTreeEngine | None:
        return self._behavior

    @property
    def runner(self) -> ChapterRunner | None:
        return self._runner

    @property
    def tuning(self) -> TuningConfig:
        return self._tuning

    @property
    def last_objective(self) -> ObjectiveResult | None:
        return self._last_objective

    def restore(self) -> None:
        if not self._store.exists:
            self._phase = "idle"
            return
        project = self._store.load()
        meta = project["meta"]
        bundle = self._repository.load_stack(meta["stack_id"])
        self._bundle = bundle
        self._tuning = self._tuning_override or bundle.tuning
        self._meta = meta
        self._chapters = project["chapters"]
        self._critiques = project["critiques"]
        self._style = meta.get("style") or next(iter(bundle.styles))
        self._blackboard = Blackboard(project["state"])
        self._render_stats = RenderStats()
        self._build_systems()
        self._phase = "ready"
        self._emit("engine.ready", self.status())

    def start(
        self,
        stack_id: str,
        style: str | None = None,
        new_book: bool = False,
        title: str | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            if self._phase == "generating":
                raise EngineStateError("引擎正在生成，不能切换书稿")
            bundle = self._repository.load_stack(stack_id)
            if self._store.exists and not new_book:
                project = self._store.load()
                if project["meta"].get("stack_id") != stack_id:
                    raise EngineStateError("当前书稿属于其他配置堆叠，请新建书稿")
                self._bundle = bundle
                self._tuning = self._tuning_override or bundle.tuning
                self._meta = project["meta"]
                self._chapters = project["chapters"]
                self._critiques = project["critiques"]
                self._style = style or project["meta"].get("style") or next(iter(bundle.styles))
                self._blackboard = Blackboard(project["state"])
            else:
                if self._store.exists:
                    self._store.reset()
                state = build_initial_state(bundle)
                self._meta = {
                    "id": "current",
                    "title": title or bundle.meta.name,
                    "stack_id": stack_id,
                    "style": style or next(iter(bundle.styles)),
                    "created_at": utc_now(),
                    "updated_at": utc_now(),
                }
                self._store.create(self._meta, state)
                self._bundle = bundle
                self._tuning = self._tuning_override or bundle.tuning
                self._chapters = []
                self._critiques = []
                self._style = style or next(iter(bundle.styles))
                self._blackboard = Blackboard(state)
            self._render_stats = RenderStats()
            self._build_systems()
            self._phase = "ready"
            self._last_error = None
            self._stop.clear()
            status = self.status()
            self._emit("engine.ready", status)
            return status

    def generate_chapter(self) -> Chapter | None:
        with self._lock:
            if self._phase == "generating":
                raise EngineStateError("已有章节正在生成")
            if self._phase not in {"ready", "idle", "error"} or self._bundle is None:
                raise EngineStateError("引擎尚未启动，请先选择配置堆叠")
            self._phase = "generating"
            self._last_error = None
            self._stop.clear()
            self._budget.reset()
            if self._conversations is not None:
                self._conversations.reset()
            if self._behavior is not None:
                self._behavior.interactive_mode = self._interactive_mode
            chapter_no = (self._blackboard.current_chapter() if self._blackboard else 0) + 1
            self._emit("generation.started", {"chapter": chapter_no})
            try:
                chapter = self._require_runner().run(chapter_no, self._forced_action_id)
                self._forced_action_id = None
                self._phase = "ready"
                if chapter is None:
                    self._emit("generation.stopped", self.status())
                else:
                    self._emit("chapter.completed", {"chapter": chapter.to_dict(), "status": self.status()})
                return chapter
            except DecisionPending:
                self._phase = "ready"
                self._pending_choices = list(self._blackboard.get("pending_choices", []) or [])
                self._emit(
                    "interactive.pending",
                    {"choices": self._pending_choices, "prompt": self._blackboard.get("pending_prompt", "")},
                )
                return None
            except Exception as exc:
                self._phase = "error"
                self._last_error = str(exc)
                self._emit("engine.error", {"message": str(exc)})
                raise
            finally:
                if self._phase == "generating":
                    self._phase = "ready"

    def _record_market(self, chapter: Chapter, review: ReviewReport) -> None:
        """把市场结果写入黑板，供下一章的大纲读取。"""
        assert self._blackboard is not None and self._bundle is not None
        market = review.perspectives.get("market")
        result = getattr(market, "raw", None) if market is not None else None
        if result is None:
            return
        metrics = dict(getattr(result, "metrics", {}) or {})
        scores = dict(getattr(result, "scores", {}) or {})
        self._blackboard.set(
            "market.last",
            {
                "chapter": chapter.number,
                "retention": float(scores.get("retention", {}).get("value", 0) or 0),
                "market_fit": float(scores.get("market_fit", {}).get("value", 0) or 0),
                "floor": float(self._tuning.market.retention_floor),
                "opening": bool(metrics.get("opening_hook")),
                "closing": bool(metrics.get("closing_hook")),
                "mid_beats": float(metrics.get("mid_beats", 0) or 0),
                "required_beats": float(self._bundle.recipe.contract.mid_beats),
                "scenes": float(metrics.get("scenes", 0) or 0),
                "required_scenes": float(self._bundle.recipe.pace.scenes),
            },
        )

    def generate_batch(self, count: int) -> list[Chapter]:
        if count < 1:
            raise EngineStateError("批量生成数量必须大于零")
        self._stop.clear()
        chapters: list[Chapter] = []
        self._emit("batch.started", {"count": count})
        for index in range(count):
            if self._stop.is_set():
                break
            chapter = self.generate_chapter()
            if chapter is None:
                break
            chapters.append(chapter)
            self._emit("batch.progress", {"index": index + 1, "count": count, "chapter": chapter.number})
            if self._tuning.market.stop_when_unshippable and not chapter.market.get("ship_ready", True):
                self._blocked = {
                    "chapter": chapter.number,
                    "meets_floor": dict(chapter.market.get("meets_floor", {}) or {}),
                }
                if self._meta is not None:
                    self._meta["blocked"] = self._blocked
                self._emit("batch.blocked", self._blocked)
                break
        self._emit("batch.completed", {"count": len(chapters)})
        return chapters

    def request_stop(self) -> None:
        self._stop.set()
        self._emit("generation.stop_requested", {})

    def set_style(self, style_name: str) -> None:
        with self._lock:
            self._require_ready()
            assert self._bundle is not None
            self._bundle.style(style_name)
            self._style = style_name
            assert self._meta is not None
            self._meta["style"] = style_name
            self._emit("style.changed", {"style": style_name})
            self._save()

    def reload_config(self) -> dict[str, Any]:
        with self._lock:
            if self._bundle is None:
                raise EngineStateError("引擎尚未启动")
            if self._phase == "generating":
                raise EngineStateError("生成过程中不能重载配置")
            self._bundle = self._repository.reload_stack(self._bundle.stack_id)
            self._tuning_override = None
            self._tuning = self._bundle.tuning
            self._build_systems()
            self._emit("config.reloaded", {"stack_id": self._bundle.stack_id})
            self._save()
            return self.status()

    def set_flag(self, key: str, value: Any) -> None:
        with self._lock:
            self._require_ready()
            assert self._blackboard is not None
            self._blackboard.set(f"flags.{key}", value)
            self._emit("state.updated", {"changes": [{"op": "set_flag", "summary": f"flags.{key} = {value}"}]})
            self._save()

    def set_character_state(self, character_id: str, attr: str, value: Any) -> None:
        with self._lock:
            self._require_ready()
            assert self._bundle is not None and self._blackboard is not None
            self._bundle.character(character_id)
            self._blackboard.set(f"characters.{character_id}.current.{attr}", value)
            self._emit(
                "state.updated", {"changes": [{"op": "set_state", "summary": f"{character_id}.{attr} = {value}"}]}
            )
            self._save()

    def set_goal_urgency(self, goal_id: str, urgency: float) -> None:
        with self._lock:
            self._require_ready()
            assert self._goals is not None
            self._goals.adjust_urgency(goal_id, urgency - float(self._goals.get_field(goal_id, "urgency") or 0))
            self._emit("state.updated", {"changes": [{"op": "set_goal", "summary": f"{goal_id}.urgency = {urgency}"}]})
            self._save()

    def set_phase(self, phase: str) -> None:
        with self._lock:
            self._require_ready()
            assert self._narrative is not None
            self._narrative.phases.set_phase(phase)
            self._emit("phase.changed", {"phase": phase, "name": self._narrative.phases.get_phase_name(phase)})
            self._save()

    def add_memory(self, character_id: str, entry: dict[str, Any]) -> str:
        with self._lock:
            self._require_ready()
            assert self._memory is not None
            memory_id = self._memory.add(character_id, entry)
            self._emit(
                "state.updated", {"changes": [{"op": "add_memory", "summary": f"{character_id} 获得记忆 {memory_id}"}]}
            )
            self._save()
            return memory_id

    def update_chapter(self, number: int, text: str) -> Chapter:
        with self._lock:
            self._require_ready()
            chapter = next((item for item in self._chapters if item.number == number), None)
            if chapter is None:
                raise EngineStateError(f"章节不存在：{number}")
            chapter.text = text
            chapter.word_count = count_words(text)
            chapter.scenes = locate_scenes(chapter.text, chapter.scenes)
            chapter.images = clamp_images(chapter.images, chapter.text)
            self._save()
            self._emit("chapter.updated", {"chapter": chapter.to_dict()})
            return chapter

    def intervene(self, instruction: str) -> dict[str, Any]:
        with self._lock:
            self._require_ready()
            assert self._bundle is not None and self._blackboard is not None
            action_id = match_intervention(self._bundle, instruction)
            self._forced_action_id = action_id
            self._blackboard.set("last_intervention", instruction)
            message = f"下一段优先执行：{action_id}" if action_id else "已记录干预，但未识别出动作类别。"
            self._emit("intervention.accepted", {"text": instruction, "action_id": action_id, "message": message})
            self._save()
            return {"text": instruction, "action_id": action_id, "message": message}

    def set_interactive(self, enabled: bool) -> dict[str, Any]:
        with self._lock:
            self._interactive_mode = bool(enabled)
            if self._behavior is not None:
                self._behavior.interactive_mode = self._interactive_mode
            self._emit("interactive.changed", {"enabled": self._interactive_mode})
            return {"interactive": self._interactive_mode}

    def set_ab_mode(self, enabled: bool) -> dict[str, Any]:
        with self._lock:
            self._ab_mode = bool(enabled)
            if self._runner is not None:
                self._runner.ab_mode = self._ab_mode
            return {"ab_mode": self._ab_mode}

    def compare_renders(self, chapter_number: int | None = None) -> dict[str, Any]:
        with self._lock:
            self._require_ready()
            assert self._bundle is not None and self._blackboard is not None
            variants = list(self._blackboard.get("render_variants", []) or [])
            if chapter_number is not None:
                variants = [item for item in variants if item.get("chapter") == chapter_number]
            evaluator = ABEvaluator(self._bundle, tuning=self._tuning)
            scenes = []
            for item in variants:
                comparison = evaluator.compare(
                    item.get("variants", {}),
                    item.get("actions", []),
                    item.get("facts", {}),
                    {"intensity": item.get("intensity", 0)},
                )
                scenes.append(
                    {
                        "scene_id": item.get("scene_id"),
                        "chapter": item.get("chapter"),
                        **comparison,
                        "market": self._variant_market(item),
                    }
                )
            return {"scenes": scenes}

    def _variant_market(self, item: dict[str, Any]) -> dict[str, dict[str, float]]:
        assert self._bundle is not None and self._market is not None
        result: dict[str, dict[str, float]] = {}
        for name, text in (item.get("variants") or {}).items():
            if not text:
                continue
            chapter = Chapter(
                number=int(item.get("chapter", 0) or 0),
                title="",
                text=str(text),
                word_count=count_words(str(text)),
                phase="",
                arc="",
                intensity=float(item.get("intensity", 0) or 0) / 100.0,
                actions=list(item.get("actions", []) or []),
            )
            market = self._market.evaluate(chapter, self._bundle.meta.protagonist)
            result[str(name)] = {key: value["value"] for key, value in market.scores.items()}
        return result

    def resolve_choice(self, action_id: str) -> Chapter | None:
        with self._lock:
            if self._phase == "generating":
                raise EngineStateError("已有章节正在生成")
            assert self._blackboard is not None
            pending = self._blackboard.get("pending_chapter")
            if not isinstance(pending, dict):
                raise EngineStateError("没有等待的决策点")
            choices = self._blackboard.get("pending_choices", []) or []
            if action_id not in {str(item.get("action_id", "")) for item in choices}:
                raise EngineStateError("选项不存在")
            self._blackboard.delete("pending_chapter")
            self._blackboard.delete("pending_choices")
            self._blackboard.delete("pending_prompt")
            self._pending_choices = []
            self._forced_action_id = None
            self._phase = "generating"
            try:
                chapter = self._require_runner().continue_pending(pending, action_id)
                self._phase = "ready"
                self._emit("chapter.completed", {"chapter": chapter.to_dict(), "status": self.status()})
                return chapter
            except Exception:
                self._phase = "error"
                raise

    def get_status(self) -> dict[str, Any]:
        return self.status()

    def condition_context(self, character_id: str) -> ConditionContext:
        self._require_ready()
        assert self._context is not None
        return build_condition_context(self._context, character_id)

    def rename_project(self, title: str) -> dict[str, Any]:
        with self._lock:
            if self._meta is None:
                raise EngineStateError("尚未启动书稿")
            self._meta["title"] = title
            self._save()
            self._emit("project.renamed", {"title": title})
            return self.status()

    def evaluate_chapter(self, number: int) -> dict[str, Any]:
        with self._lock:
            self._require_ready()
            chapter = next((item for item in self._chapters if item.number == number), None)
            if chapter is None:
                raise EngineStateError(f"章节不存在：{number}")
            self._evaluate(chapter)
            return self._critiques[-1] if self._critiques else {}

    def evaluate_latest(self) -> dict[str, Any]:
        with self._lock:
            self._require_ready()
            if not self._chapters:
                raise EngineStateError("还没有章节")
            self._evaluate(self._chapters[-1])
            return self._critiques[-1] if self._critiques else {}

    def save_checkpoint(self) -> None:
        with self._lock:
            self._require_ready()
            assert self._blackboard is not None
            checkpoint = Checkpoint(
                checkpoint_version=CHECKPOINT_VERSION,
                saved_at_tick=self._blackboard.sim_tick(),
                saved_chapter=self._blackboard.current_chapter(),
                blackboard=self._blackboard.snapshot(),
                foreshadowing_registry=self._narrative.foreshadowing.snapshot() if self._narrative else [],
            )
            self._store.save_checkpoint(checkpoint)
            self._emit("checkpoint.saved", {"chapter": checkpoint.saved_chapter})

    def status(self) -> dict[str, Any]:
        return build_status(self)

    def export_content(self, format: str = "md") -> tuple[str, str]:
        self._require_ready()
        assert self._bundle is not None and self._meta is not None and self._assembler is not None
        return self._assembler.export(self._chapters, self._meta, self._bundle, self._style, format)

    def shutdown(self) -> None:
        self._stop.set()
        self._clients.close()

    def _close_runtime(self) -> None:
        """注销旧系统的监听，避免热加载累积回调。"""
        simulation = getattr(self, "_simulation", None)
        if simulation is not None:
            simulation.close()
        relations = getattr(self, "_relations", None)
        if relations is not None:
            relations.close()
        perception = getattr(self, "_perception", None)
        if perception is not None:
            perception.close()
        world = getattr(self, "_world", None)
        if world is not None:
            world.close()

    def _build_systems(self) -> None:
        assert self._bundle is not None and self._blackboard is not None
        self._close_runtime()
        if not self._rng_seeded and self._bundle.meta.seed is not None:
            self._rng = Rng(int(self._bundle.meta.seed))
        tuning = self._tuning
        llm_allowed = not os.environ.get("NOVEL_LLM_DISABLED")
        self._budget = BudgetTracker(
            BudgetLimits(
                render=tuning.budget.render,
                dialogue=tuning.budget.dialogue,
                diagnosis=tuning.budget.diagnosis,
                editorial=(
                    max(tuning.review.max_passes, tuning.budget.editorial)
                    if tuning.review.chapter_repair
                    else tuning.budget.editorial
                ),
                readers=tuning.budget.readers,
                decision=tuning.budget.decision,
            )
        )
        self._assets = AssetService(
            self._bundle,
            self._blackboard,
            self._store.assets_dir(),
            self.repository.global_root.parent / self._bundle.visual.cache_dir,
            self._clients,
            budget=self._budget,
            narrative=self._narrative,
            style=lambda: self._style,
            assist=self._bundle.visual.assist,
        )
        self._logger = TuningLogger(self._store.tuning_log_path)
        self._run_logger = TuningLogger(self._store.run_log_path)
        self._advisor = (
            DecisionAdvisor(
                tuning.decision,
                self._logger,
                llm_config=self._bundle.llm,
                budget=self._budget,
                client_factory=self._clients,
            )
            if tuning.decision.mode != "off" and not os.environ.get("NOVEL_LLM_DISABLED")
            else None
        )
        self._bandit = LinearContextualBandit(tuning.bandit, self._rng, self._blackboard.get("bandit_state", {}))
        self._power = create_power_system(
            self._blackboard,
            self._bundle.world.power_system.model_dump(),
            tuning.power.skill_threshold,
        )
        self._beats = BeatLedger(self._blackboard, self._bundle.recipe)
        self._growth = GrowthLedger(self._blackboard, self._bundle.recipe, tuning.market, self._power)
        self._market = MarketEvaluator(
            self._bundle,
            self._bundle.recipe,
            tuning,
            self._blackboard,
            self._growth,
            JsonlFeedbackSource(self._store.feedback_path),
        )
        llm_diagnostician = None
        if tuning.diagnosis.enabled and tuning.diagnosis.mode == "llm" and llm_allowed:
            diagnostic_model = self._bundle.llm.get_model(task="diagnosis")
            llm_diagnostician = LLMSceneDiagnostician(
                self._bundle.llm,
                tuning,
                client=self._clients.get(diagnostic_model.base_url, diagnostic_model.timeout),
                budget=self._budget,
            )
        self._diagnosis = SceneDiagnostician(tuning, llm_diagnostician)
        self._readers = (
            ReaderPanel(
                self._bundle.llm,
                tuning.readers,
                load_profiles(self._repository.global_root / "readers.json"),
                client=self._clients.get(
                    self._bundle.llm.get_model(task="readers").base_url,
                    self._bundle.llm.get_model(task="readers").timeout,
                ),
            )
            if tuning.readers.enabled and llm_allowed
            else None
        )
        self._narrative = NarrativeStructure(self._bundle, self._blackboard, tuning)
        self._goals = GoalSystem(self._bundle, self._blackboard, self._narrative, None, None, self._power)
        self._needs = NeedSystem(self._bundle, self._blackboard, self._goals)
        self._memory = MemorySystem(self._bundle, self._blackboard, tuning)
        self._goals.bind(self._needs, self._memory)
        self._world = WorldLayer(self._bundle, self._blackboard, self._rng)
        self._narrative.bind_world(self._needs, self._world)
        self._props = PropLedger.from_characters(
            self._blackboard,
            self._bundle.characters,
            set(self._bundle.world.world_map.locations),
        )
        self._names = NameRegistry(self._bundle.characters)
        self._clock = SceneClock(self._world.time)
        self._constraints = ConstraintRepairer(
            self._bundle,
            self._names,
            self._clock,
            self._props,
        )
        self._perception = PerceptionSystem(self._bundle, self._blackboard, self._world.map)
        self._relations = RelationGraph.from_blackboard(
            self._blackboard,
            self._bundle.characters,
            bond_follow=self._bundle.world.relation_decay.bond_follow,
        )
        self._relations_voice = DialogueProfiles(
            self._bundle,
            self._blackboard,
            self._relations,
            self._world.factions,
        )
        self._category_learner = GoalCategoryLearner(self._bundle)
        self._category_learner.apply(self._category_learner.learn())
        self._pov = PovManager(self._bundle, self._blackboard)
        self._behavior = BehaviorTreeEngine(
            self._bundle,
            self._blackboard,
            self._goals,
            self._needs,
            self._memory,
            self._power,
            self._narrative,
            self._world.map,
            self._rng,
            tuning,
            self._bandit,
            self._advisor,
        )
        self._behavior.interactive_mode = self._interactive_mode
        self._behavior.bind_relations(self._relations)
        lexicon = LexiconRegistry(self._bundle)
        llm_enabled = self._bundle.llm.renderer == "llm" and not os.environ.get("NOVEL_LLM_DISABLED")
        scene_task = "polish" if tuning.llm.mode == "polish" else "scene"
        scene_model = self._bundle.llm.get_model(task=scene_task)
        llm_renderer = (
            LLMRenderer(
                self._bundle.llm,
                client=self._clients.get(scene_model.base_url, scene_model.timeout),
                budget=self._budget,
                task=scene_task,
            )
            if llm_enabled
            else None
        )
        self._expression = ExpressionLayer(
            self._bundle,
            self._blackboard,
            lexicon,
            self._goals,
            self._needs,
            self._memory,
            self._power,
            self._narrative,
            self._world.map,
            self._world.time,
            self._rng,
            llm_renderer=llm_renderer,
            tuning=tuning,
            props=self._props,
            clock=self._clock,
            constraints=self._constraints,
        )
        self._conversations = ConversationRenderer(
            self._bundle,
            self._blackboard,
            self._relations_voice,
            self._bundle.llm,
            self._clients.get(
                self._bundle.llm.get_model().base_url,
                self._bundle.llm.get_model().timeout,
            ),
            self._budget,
            enabled=llm_allowed and self._bundle.llm.renderer == "llm",
            memory=self._memory,
        )
        self._expression.switch_style(self._style)
        self._context = EngineContext(
            bundle=self._bundle,
            blackboard=self._blackboard,
            goals=self._goals,
            needs=self._needs,
            memory=self._memory,
            power=self._power,
            narrative=self._narrative,
            world=self._world,
            behavior=self._behavior,
            expression=self._expression,
            pov=self._pov,
            market=self._market,
            beats=self._beats,
            growth=self._growth,
            diagnosis=self._diagnosis,
            props=self._props,
            names=self._names,
            clock=self._clock,
            relations=self._relations,
            relations_voice=self._relations_voice,
            conversations=self._conversations,
            perception=self._perception,
            rng=self._rng,
            emit=self._emit,
            stop=self._stop,
            store=self._store,
            chapters=self._chapters,
            critiques=self._critiques,
            meta=self._meta or {},
            render_stats=self._render_stats,
            tuning=tuning,
            evaluate=self._evaluate_if_due,
        )
        self._assembler = ChapterAssembler(self._context)
        executor = ActionExecutor(self._context)
        self._simulation = WorldSimulation(self._context, executor)
        self._context.simulation = self._simulation
        self._context.narrative.skips.set_simulation(self._simulation)
        self._runner = ChapterRunner(self._context, self._assembler, executor)
        self._runner.ab_mode = self._ab_mode
        evaluator = self._evaluator or HeuristicEvaluator(self._bundle, tuning)
        self._editorial = (
            EditorialReviewer(
                self._bundle.llm,
                tuning.editorial,
                client=self._clients.get(
                    self._bundle.llm.get_model(task="editorial").base_url,
                    self._bundle.llm.get_model(task="editorial").timeout,
                ),
            )
            if tuning.editorial.enabled and llm_allowed
            else None
        )
        self._review = ReviewPipeline(
            self._market,
            tuning,
            editorial=self._editorial,
            readers=self._readers,
            budget=self._budget,
        )
        self._repair = RepairPlanner(tuning)
        self._calibration = FeedbackCalibrator(self._store.feedback_path)
        self._chapter_repair = ChapterRepairer(
            self._bundle.llm,
            tuning,
            self._budget,
            self._clients.get(
                self._bundle.llm.get_model(task="repair").base_url,
                self._bundle.llm.get_model(task="repair").timeout,
            ),
        )
        self._objective = QualityObjective(tuning, evaluator, self._market, self._editorial)

    def _require_runner(self) -> ChapterRunner:
        if self._runner is None:
            raise EngineStateError("引擎尚未启动")
        return self._runner

    def _require_ready(self) -> None:
        if self._phase not in {"ready", "generating"}:
            raise EngineStateError("引擎尚未启动，请先选择配置堆叠")
        if self._bundle is None or self._blackboard is None:
            raise EngineStateError("引擎尚未启动")

    def _save(self) -> None:
        if self._meta is None or self._blackboard is None:
            return
        self._meta["updated_at"] = utc_now()
        self._store.save(self._meta, self._blackboard.snapshot(), self._chapters, self._critiques)

    def _evaluate_if_due(self, chapter: Chapter) -> None:
        if self._policy.should_run(chapter, self._critiques):
            self._evaluate(chapter)

    def _evaluate(self, chapter: Chapter) -> None:
        assert self._bundle is not None and self._blackboard is not None
        self._emit("evaluation.started", {"chapter": chapter.number})
        context = {
            "dominant_goal": self._blackboard.get("arbitration.dominant.id", ""),
            "dominant_urgency": self._blackboard.get("arbitration.dominant.urgency", 50),
            "protagonist": self._bundle.meta.protagonist,
        }
        objective = self._require_objective()
        assert self._review is not None and self._repair is not None
        review = self._review.run(
            chapter,
            self._bundle.meta.protagonist,
            self._bundle.recipe.name,
        )
        result = objective.evaluate(chapter, context, review)
        applied: list[dict] = []
        failures: list[dict] = []
        passes = 0
        while self._chapter_repair is not None and passes < self._tuning.review.max_passes:
            actions = self._repair.plan(review)
            if not actions:
                break
            repaired, failed = self._chapter_repair.execute(chapter, actions)
            failures.extend(failed)
            if not repaired:
                break
            applied.extend(repaired)
            passes += 1
            review = self._review.run(
                chapter,
                self._bundle.meta.protagonist,
                self._bundle.recipe.name,
            )
            result = objective.evaluate(chapter, context, review)
        evaluation = result.evaluation
        record = evaluation.to_dict()
        record["chapter_number"] = chapter.number
        record["objective"] = result.composite
        record["components"] = result.components
        record["editorial"] = result.editorial
        record["review"] = review.to_dict()
        chapter.market["ship_ready"] = review.ship_ready
        chapter.market["meets_floor"] = review.meets_floor
        self._record_market(chapter, review)
        record["diagnosis"] = self._blackboard.get(f"diagnoses.{chapter.number}", [])
        readers = review.perspectives.get("readers")
        if readers is not None and readers.raw is not None:
            record["readers"] = readers.raw.to_dict()
        record["repairs"] = applied
        record["repair_failures"] = failures
        record["repair_passes"] = passes
        record["budget"] = self._budget.snapshot()
        record["dialogue_budget"] = self._budget.usage("dialogue")
        record["dialogue_stats"] = self._conversations.stats() if self._conversations else {}
        record["review_stats"] = self._review.stats()
        if self._calibration is not None:
            record["calibration"] = self._calibration.report([*self._critiques, record]).to_dict()
        guidance = list(evaluation.narrative_guidance)
        guidance.extend(
            review_guidance(
                review,
                self._tuning,
                include_readers=self._tuning.readers.mode == "online",
            )
        )
        self._critiques.append(record)
        self._run_logger.record(
            {
                "chapter": chapter.number,
                "objective": result.composite,
                "review_score": record["review"]["score"],
                "perspectives": {key: value["score"] for key, value in record["review"]["perspectives"].items()},
                "issues": [item["type"] for item in record["review"]["issues"]],
                "repairs": record["repairs"],
                "budget": record["budget"],
                "dialogue_budget": self._budget.usage("dialogue"),
                "dialogue_stats": record.get("dialogue_stats"),
                "review_stats": record.get("review_stats"),
                "calibration": record.get("calibration"),
            }
        )
        report = dict(chapter.report or {})
        chapter.report = enrich_report(
            report,
            review,
            applied,
            failures,
            self._budget.snapshot(),
            self._context.render_stats.to_dict(),
        )
        chapter.report["dialogue_stats"] = record.get("dialogue_stats")
        chapter.report["review_stats"] = record.get("review_stats")
        chapter.report["llm_stats"] = {
            "scene": chapter.report.get("render"),
            "dialogue": record.get("dialogue_stats"),
            "editorial": record.get("review_stats"),
        }
        record["llm_stats"] = chapter.report["llm_stats"]
        self._store.save_report(chapter.number, chapter.report)
        chapter.evaluation = record
        self._blackboard.set(
            "evaluation_history",
            (self._blackboard.get("evaluation_history", []) or [])[-20:] + [record],
        )
        self._blackboard.set("weight_adjustments", evaluation.weight_adjustments)
        self._blackboard.set("narrative_guidance", guidance)
        self._last_objective = result
        self._update_bandit(chapter, result.composite)
        self._logger.record(
            {
                "chapter": chapter.number,
                "at": utc_now(),
                "tuning_version": self._tuning.version,
                "objective": result.composite,
                "components": result.components,
                "metrics": result.metrics,
                "scores": {key: value.get("value") for key, value in evaluation.scores.items()},
                "risks": [risk.get("signal") for risk in evaluation.risk_signals],
                "guidance": [item.get("type") for item in guidance],
                "diagnosis": record["diagnosis"],
                "budget": record["budget"],
                "dialogue_budget": self._budget.usage("dialogue"),
                "dialogue_stats": record.get("dialogue_stats"),
                "review_stats": record.get("review_stats"),
                "review": {
                    "score": record["review"]["score"],
                    "summary": record["review"]["summary"],
                    "issues": [item["type"] for item in record["review"]["issues"]],
                },
                "readers": (
                    {
                        "average_score": record["readers"]["average_score"],
                        "retention_rate": record["readers"]["retention_rate"],
                    }
                    if record.get("readers")
                    else None
                ),
                "repairs": record["repairs"],
                "calibration": record.get("calibration"),
                "actions": _count(chapter.actions, "action_id"),
                "templates": _count_metadata(chapter.actions, "template_id"),
                "editorial": result.editorial,
            }
        )
        self._save()
        self._emit(
            "evaluation.completed",
            {"chapter_number": chapter.number, "result": record, "objective": result.composite},
        )

    def _update_bandit(self, chapter: Chapter, composite: float) -> None:
        if self._bandit is None or self._blackboard is None:
            return
        reward = composite / 100.0
        for action in chapter.actions:
            features = (action.get("metadata") or {}).get("bandit_features")
            if features:
                self._bandit.update(
                    str(action.get("action_id", "")),
                    [float(value) for value in features],
                    reward,
                )
        self._blackboard.set("bandit_state", self._bandit.snapshot())

    def _require_objective(self) -> QualityObjective:
        if self._objective is None:
            raise EngineStateError("评估器尚未初始化")
        return self._objective

    def set_tuning(self, tuning: TuningConfig) -> dict[str, Any]:
        with self._lock:
            if self._phase == "generating":
                raise EngineStateError("生成过程中不能修改算法参数")
            self._tuning_override = tuning
            self._tuning = tuning
            if self._bundle is not None and self._blackboard is not None:
                self._build_systems()
                self._save()
            return self.status()


def _count(items: list[dict[str, Any]], key: str) -> dict[str, int]:
    result: dict[str, int] = {}
    for item in items:
        value = str(item.get(key, "") or "")
        if value:
            result[value] = result.get(value, 0) + 1
    return result


def _count_metadata(items: list[dict[str, Any]], key: str) -> dict[str, int]:
    result: dict[str, int] = {}
    for item in items:
        value = str((item.get("metadata") or {}).get(key, "") or "")
        if value:
            result[value] = result.get(value, 0) + 1
    return result
