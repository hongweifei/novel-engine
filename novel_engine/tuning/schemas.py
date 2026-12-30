"""算法参数。内容参数在配置堆叠里，算法参数在这里，两者分开管理。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

TUNING_VERSION = 1


class TuningModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ActionTuning(TuningModel):
    need_boost: float = Field(default=1.3, gt=0, le=5)
    critical_boost: float = Field(default=1.15, gt=0, le=5)
    repeat_penalty: float = Field(default=0.28, ge=0, le=2)
    repeat_window: int = Field(default=10, ge=1, le=100)
    repeat_floor: float = Field(default=0.08, ge=0, le=1)
    random_spread: float = Field(default=0.1, ge=0, le=1)
    chapter_soft_limit: int = Field(default=4, ge=1, le=50)
    chapter_soft_factor: float = Field(default=0.35, gt=0, le=2)
    chapter_hard_limit: int = Field(default=6, ge=1, le=50)
    chapter_hard_factor: float = Field(default=0.15, gt=0, le=2)
    category_soft_limit: int = Field(default=5, ge=1, le=100)
    category_soft_factor: float = Field(default=0.7, gt=0, le=2)
    category_hard_limit: int = Field(default=8, ge=1, le=100)
    movement_limit: int = Field(default=2, ge=1, le=20)
    clue_limit: int = Field(default=4, ge=1, le=20)
    category_hard_factor: float = Field(default=0.5, gt=0, le=2)
    adjustment_min: float = Field(default=0.01, gt=0, le=1)
    adjustment_max: float = Field(default=4.0, ge=1, le=20)


class BanditTuning(TuningModel):
    enabled: bool = True
    prior: float = Field(default=1.0, gt=0, le=100)
    temperature: float = Field(default=0.35, ge=0, le=5)
    min_factor: float = Field(default=0.2, gt=0, le=2)
    max_factor: float = Field(default=3.0, ge=1, le=20)


class EvaluationTuning(TuningModel):
    tension_base: float = Field(default=38, ge=0, le=100)
    tension_intensity: float = Field(default=0.35, ge=0, le=2)
    tension_action: float = Field(default=8, ge=0, le=50)
    tension_dialogue: float = Field(default=8, ge=0, le=50)
    tension_cliffhanger: float = Field(default=6, ge=0, le=50)
    coherence_base: float = Field(default=100, ge=0, le=200)
    coherence_repetition: float = Field(default=150, ge=0, le=500)
    coherence_opening: float = Field(default=6, ge=0, le=50)
    coherence_repeat_ratio: float = Field(default=30, ge=0, le=200)
    coherence_repeat_threshold: float = Field(default=0.3, ge=0, le=1)
    variety_base: float = Field(default=26, ge=0, le=100)
    variety_unique: float = Field(default=60, ge=0, le=200)
    variety_category: float = Field(default=4, ge=0, le=50)
    variety_variance: float = Field(default=12, ge=0, le=100)
    variety_variance_divisor: float = Field(default=10, gt=0, le=100)
    variety_template_reuse: float = Field(default=18, ge=0, le=100)
    motivation_base: float = Field(default=60, ge=0, le=100)
    motivation_urgency_divisor: float = Field(default=5, gt=0, le=50)
    action_overused_threshold: float = Field(default=0.2, ge=0, le=1)
    category_overused_threshold: float = Field(default=0.42, ge=0, le=1)
    phrase_repetition_threshold: float = Field(default=0.08, ge=0, le=1)
    template_reuse_threshold: float = Field(default=0.25, ge=0, le=1)
    action_adjust_factor: float = Field(default=0.4, gt=0, le=2)
    category_adjust_factor: float = Field(default=0.5, gt=0, le=2)
    dialogue_adjust_factor: float = Field(default=0.7, gt=0, le=2)
    dialogue_slow_threshold: float = Field(default=0.5, ge=0, le=1)
    dialogue_slow_factor: float = Field(default=0.55, ge=0, le=2)
    description_boost: float = Field(default=1.6, ge=1, le=4)
    repetition_recent_window: int = Field(default=24, ge=1, le=100)
    tension_gap: float = Field(default=0.15, ge=0, le=1)


class ObjectiveTuning(TuningModel):
    tension: float = Field(default=0.15, ge=0, le=1)
    coherence: float = Field(default=0.2, ge=0, le=1)
    variety: float = Field(default=0.15, ge=0, le=1)
    motivation: float = Field(default=0.1, ge=0, le=1)
    retention: float = Field(default=0.25, ge=0, le=1)
    market_fit: float = Field(default=0.15, ge=0, le=1)
    fact_weight: float = Field(default=0.2, ge=0, le=1)
    repetition_penalty: float = Field(default=0.5, ge=0, le=5)

    @model_validator(mode="after")
    def _weights(self) -> ObjectiveTuning:
        total = self.tension + self.coherence + self.variety + self.motivation + self.retention + self.market_fit
        if abs(total - 1.0) > 1e-6:
            raise ValueError("目标权重之和必须为 1")
        return self


class MarketTuning(TuningModel):
    opening_words: int = Field(default=320, ge=80, le=1200)
    closing_words: int = Field(default=260, ge=80, le=1200)
    hook_marks: list[str] = Field(default_factory=lambda: ["？", "?", "……", "…", "！", "!"])
    turn_words: list[str] = Field(
        default_factory=lambda: ["但", "可是", "然而", "却", "突然", "忽然", "没想到", "不对", "错了", "不是"]
    )
    info_pattern: str = r"[0-9０-９]"
    growth_max_jump: int = Field(default=1, ge=0, le=10)
    growth_cost_required: bool = True
    feedback_weight: float = Field(default=0.3, ge=0, le=1)
    gate_market: float = Field(default=70.0, ge=0, le=100)
    gate_editorial: float = Field(default=55.0, ge=0, le=100)
    gate_readers: float = Field(default=55.0, ge=0, le=100)


class DiagnosisTuning(TuningModel):
    enabled: bool = True
    model: str = ""
    mode: Literal["rules", "llm"] = "rules"
    min_severity: int = Field(default=60, ge=0, le=100)
    repair_budget: int = Field(default=1, ge=0, le=5)
    llm_budget: int = Field(default=2, ge=1, le=10)
    max_evidence: int = Field(default=80, ge=20, le=300)


class ReaderTuning(TuningModel):
    enabled: bool = False
    model: str = ""
    calibration: float = Field(default=0.0, ge=-20, le=20)
    temperature: float = Field(default=0.8, ge=0, le=2)
    mode: Literal["shadow", "online"] = "shadow"
    interval: int = Field(default=3, ge=1, le=20)
    budget: int = Field(default=3, ge=1, le=8)
    timeout: float = Field(default=90.0, gt=0, le=300)
    thinking: Literal["auto", "enabled", "disabled"] = "auto"
    rubric: str = (
        "你是网络小说读者。读完这一章，只输出 JSON："
        '{"score":0,"would_read_next":false,"drop_point":"","expectation":"","comment":"","evidence":""}'
    )


class ReviewTuning(TuningModel):
    chapter_repair: bool = False
    max_passes: int = Field(default=2, ge=1, le=5)
    max_guidance: int = Field(default=5, ge=1, le=12)


class BudgetTuning(TuningModel):
    render: int = Field(default=8, ge=1, le=30)
    dialogue: int = Field(default=8, ge=0, le=30)
    diagnosis: int = Field(default=8, ge=1, le=30)
    editorial: int = Field(default=1, ge=0, le=5)
    readers: int = Field(default=3, ge=0, le=10)
    decision: int = Field(default=4, ge=0, le=20)


class SceneTuning(TuningModel):
    goal_change_actions: int = Field(default=6, ge=1, le=50)
    min_actions: int = Field(default=6, ge=1, le=50)
    category_weight: float = Field(default=1.0, ge=0, le=5)
    location_weight: float = Field(default=1.0, ge=0, le=5)
    goal_weight: float = Field(default=1.0, ge=0, le=5)
    tension_weight: float = Field(default=0.25, ge=0, le=5)
    clue_weight: float = Field(default=0.6, ge=0, le=5)
    length_weight: float = Field(default=0.0, ge=0, le=5)
    threshold: float = Field(default=1.0, gt=0, le=10)
    max_pov_blocks: int = Field(default=6, ge=1, le=20)
    max_pov_actions: int = Field(default=6, ge=1, le=20)


class NoveltyTuning(TuningModel):
    ngram_size: int = Field(default=8, ge=2, le=32)
    window: int = Field(default=24, ge=1, le=200)
    hard_window: bool = False
    penalty: float = Field(default=0.35, ge=0, le=1)
    tag_boost: float = Field(default=1.3, ge=1, le=3)


class AssemblyTuning(TuningModel):
    max_group: int = Field(default=3, ge=1, le=10)
    max_paragraph: int = Field(default=220, ge=80, le=800)


class LLMTuning(TuningModel):
    mode: Literal["rewrite", "polish"] = "rewrite"
    retry: bool = True
    error_retry: int = Field(default=1, ge=0, le=3)
    retry_threshold: float = Field(default=0.22, ge=0, le=1)
    fallback_threshold: float = Field(default=0.3, ge=0, le=1)


class DecisionTuning(TuningModel):
    mode: Literal["off", "shadow", "cascade"] = "off"
    primary: Literal["llm", "jev"] = "llm"
    fallback: Literal["llm", "jev", "bandit"] = "jev"
    llm_budget: int = Field(default=4, ge=1, le=30)
    thinking: Literal["auto", "enabled", "disabled"] = "auto"
    endpoint: str = "https://api.typesafe.ai/v1/systemone"
    model: str = "jev-latest"
    api_key_env: str = "TYPESAFE_API_KEY"
    threshold: float = Field(default=0.75, ge=0, le=1)
    timeout: float = Field(default=10.0, gt=0, le=120)
    cache: bool = True
    cache_dir: str = ".cache/decisions"
    max_options: int = Field(default=12, ge=2, le=64)
    log_shadow: bool = True


class EditorialTuning(TuningModel):
    enabled: bool = False
    model: str = ""
    weight: float = Field(default=0.5, ge=0, le=1)
    max_tokens: int = Field(default=16384, ge=64, le=262144)
    thinking: Literal["auto", "enabled", "disabled"] = "auto"
    temperature: float = Field(default=0.2, ge=0, le=2)
    timeout: float = Field(default=60.0, gt=0, le=300)
    persona: str = "资深连载编辑，读过许多同类作品，判断直接，给建设性意见。"
    rubric: str = (
        "你是小说编辑。读完这一章，按你的职业判断输出 JSON，不要套用固定评分维度。"
        "给出 0 到 100 的总分、结论、具体问题与修改建议。结论只能是 continue、revise、drop。"
        "只输出 JSON："
        '{"score":0,"verdict":"continue","issues":[{"scene_id":"","text":""}],"suggestions":["..."],"comment":""}'
    )


class PacingTuning(TuningModel):
    emotion_base: float = Field(default=1.0, ge=0, le=2)
    emotion_scale: float = Field(default=0.6, ge=0, le=2)
    emotion_min: float = Field(default=0.5, ge=0, le=2)
    emotion_max: float = Field(default=1.4, ge=0, le=3)


class MemoryTuning(TuningModel):
    cooldown_base: int = Field(default=10, ge=1, le=100)
    cooldown_importance_divisor: float = Field(default=10.0, gt=0, le=100)


class DialogueTuning(TuningModel):
    pause_chance: float = Field(default=0.45, ge=0, le=1)


class ConsistencyTuning(TuningModel):
    low_hp: int = Field(default=30, ge=0, le=100)


class WeaverTuning(TuningModel):
    climax_duration: int = Field(default=4, ge=1, le=20)


class PowerTuning(TuningModel):
    skill_threshold: float = Field(default=100, gt=0, le=1000)


class ListenerTuning(TuningModel):
    timeout: float = Field(default=0.05, ge=0.0, le=10.0)
    budget: float = Field(default=0.5, ge=0.0, le=60.0)
    disable_after: int = Field(default=3, ge=0, le=100)


class SimulationTuning(TuningModel):
    enabled: bool = True
    near_ticks: int = Field(default=2, ge=1, le=24)
    mid_ticks: int = Field(default=4, ge=1, le=48)
    far_ticks: int = Field(default=8, ge=1, le=96)
    actions_per_chapter: int = Field(default=12, ge=1, le=100)
    window: float = Field(default=0.0, ge=0.0, le=10.0)
    isolate: bool = True


class TuningConfig(TuningModel):
    version: int = TUNING_VERSION
    action: ActionTuning = Field(default_factory=ActionTuning)
    bandit: BanditTuning = Field(default_factory=BanditTuning)
    evaluation: EvaluationTuning = Field(default_factory=EvaluationTuning)
    objective: ObjectiveTuning = Field(default_factory=ObjectiveTuning)
    scene: SceneTuning = Field(default_factory=SceneTuning)
    novelty: NoveltyTuning = Field(default_factory=NoveltyTuning)
    assembly: AssemblyTuning = Field(default_factory=AssemblyTuning)
    llm: LLMTuning = Field(default_factory=LLMTuning)
    editorial: EditorialTuning = Field(default_factory=EditorialTuning)
    decision: DecisionTuning = Field(default_factory=DecisionTuning)
    market: MarketTuning = Field(default_factory=MarketTuning)
    diagnosis: DiagnosisTuning = Field(default_factory=DiagnosisTuning)
    readers: ReaderTuning = Field(default_factory=ReaderTuning)
    review: ReviewTuning = Field(default_factory=ReviewTuning)
    budget: BudgetTuning = Field(default_factory=BudgetTuning)
    pacing: PacingTuning = Field(default_factory=PacingTuning)
    memory: MemoryTuning = Field(default_factory=MemoryTuning)
    dialogue: DialogueTuning = Field(default_factory=DialogueTuning)
    consistency: ConsistencyTuning = Field(default_factory=ConsistencyTuning)
    weaver: WeaverTuning = Field(default_factory=WeaverTuning)
    power: PowerTuning = Field(default_factory=PowerTuning)
    simulation: SimulationTuning = Field(default_factory=SimulationTuning)
    listener: ListenerTuning = Field(default_factory=ListenerTuning)
