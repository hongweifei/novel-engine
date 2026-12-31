"""配置模型。引擎只理解少量字段，其余字段允许用户自定义。"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from novel_engine.errors import ConfigError


class FlexibleModel(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)


class ConfigStackLayer(FlexibleModel):
    name: str
    path: str
    required: bool = True


class MergeStrategy(FlexibleModel):
    arrays: Literal["append", "override"] = "append"
    objects: Literal["deep_merge", "override"] = "deep_merge"
    scalars: Literal["override"] = "override"


class ConfigStack(FlexibleModel):
    layers: list[ConfigStackLayer] = Field(min_length=1)
    merge_strategy: MergeStrategy = Field(default_factory=MergeStrategy)


class PhaseConfig(FlexibleModel):
    id: str
    name: str
    description: str = ""
    goal_factor: float = 1.0


class PhaseTransition(FlexibleModel):
    from_phase: str = Field(alias="from")
    to: str
    condition: dict[str, Any]
    priority: int = 10


class ChapterMode(FlexibleModel):
    mode: Literal["single", "alternating", "convergence"] = "single"
    min_pov_paragraphs: int = 3
    pov_switch_marker: str = "***"


class MetaConfig(FlexibleModel):
    id: str
    name: str
    tagline: str = ""
    description: str = ""
    protagonist: str
    target_words: int = Field(default=1800, ge=300, le=10000)
    min_words: int = Field(default=1200, ge=200, le=8000)
    max_words: int = Field(default=2600, ge=400, le=12000)
    seed: int | None = None
    phases: list[PhaseConfig] = Field(default_factory=list)
    phase_transitions: list[PhaseTransition] = Field(default_factory=list)
    chapter_modes: ChapterMode = Field(default_factory=ChapterMode)
    cover_glyph: str = "墨"
    palette: list[str] = Field(default_factory=lambda: ["#10141a", "#b23a2f", "#c9a25e"])
    initial_flags: dict[str, Any] = Field(default_factory=dict)
    initial_scene: dict[str, Any] = Field(default_factory=dict)
    instance_mode: bool = False
    hub_location: str = "hub"

    @model_validator(mode="after")
    def check_words(self) -> MetaConfig:
        if not self.min_words <= self.target_words <= self.max_words:
            raise ValueError("target_words 必须位于 min_words 与 max_words 之间")
        return self


class PowerSystemConfig(FlexibleModel):
    type: Literal["none", "level_based", "skill_based", "custom"] = "none"
    config: dict[str, Any] = Field(default_factory=dict)


class WorldMapLocation(FlexibleModel):
    type: str = "town"
    connections: dict[str, int] = Field(default_factory=dict)
    views: list[str] = Field(default_factory=list)
    view_directions: dict[str, str] = Field(default_factory=dict)
    scent: bool = True
    sealed: bool = False
    media: dict[str, float] = Field(default_factory=dict)
    x: float = 0.0
    y: float = 0.0
    elevation: float = 0.0
    ceiling: float | None = None
    obstructions: dict[str, float] = Field(default_factory=dict)
    placement_radius: float = Field(default=3.0, ge=0.0)


class WorldMapConfig(FlexibleModel):
    locations: dict[str, WorldMapLocation] = Field(min_length=1)


class TimeConfig(FlexibleModel):
    start_tick: int = 0
    periods: list[str] = Field(
        default_factory=lambda: [
            "子时",
            "丑时",
            "寅时",
            "卯时",
            "辰时",
            "巳时",
            "午时",
            "未时",
            "申时",
            "酉时",
            "戌时",
            "亥时",
        ]
    )
    ticks_per_period: int = 2


class SimulationFrequencyConfig(FlexibleModel):
    near_distance: int = 1
    near: int = 1
    mid_distance: int = 3
    mid: int = 3
    far: int = 6


class GoalCategoryConfig(FlexibleModel):
    id: str
    label: str = ""
    priority: int = 0
    keywords: dict[str, int] = Field(default_factory=dict)


class FactionDynamicsConfig(FlexibleModel):
    reputation_to_stance: float = Field(default=0.0, ge=0.0, le=2.0)
    reputation_threshold: float = Field(default=50.0, ge=0.0, le=100.0)
    reputation_weight: float = Field(default=0.5, ge=0.0, le=2.0)
    recruit_enabled: bool = True
    recruit_threshold: float = Field(default=40.0, ge=0.0, le=100.0)
    join_enabled: bool = True
    leave_enabled: bool = True


class RelationDecayConfig(FlexibleModel):
    enabled: bool = False
    per_tick: float = Field(default=0.05, ge=0.0, le=5.0)
    bond_per_tick: float = Field(default=0.002, ge=0.0, le=5.0)
    bond_follow: float = Field(default=0.25, ge=0.0, le=1.0)
    idle_ticks: int = Field(default=48, ge=1, le=100000)
    floor: float = Field(default=0.0, ge=0.0, le=100.0)


class FactionConfig(FlexibleModel):
    id: str
    name: str = ""
    kind: Literal["faction", "gang", "family", "sect", "nation", "organization", "school"] = "faction"
    symbol: str = ""
    territory: list[str] = Field(default_factory=list)
    stance: dict[str, float] = Field(default_factory=dict)
    goals: list[str] = Field(default_factory=list)
    dynamics: FactionDynamicsConfig = Field(default_factory=FactionDynamicsConfig)


class ResourceConfig(FlexibleModel):
    id: str
    label: str = ""
    initial: float = Field(default=0.0, ge=0.0)
    minimum: float = Field(default=0.0)
    maximum: float | None = None
    decay_per_tick: float = 0.0
    critical_below: float | None = None
    critical_cooldown: int = Field(default=24, ge=1, le=10000)
    on_critical: dict[str, Any] = Field(default_factory=dict)
    on_depleted: dict[str, Any] = Field(default_factory=dict)


class IntentRuleConfig(FlexibleModel):
    id: str
    intent: str
    categories: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    target_self: bool = False
    hostile: bool = False
    confidence: float = Field(default=0.6, ge=0.0, le=1.0)
    urgency: float = 0.0
    relation_delta: float = 0.0


class IntentLabelConfig(FlexibleModel):
    label: str
    hostile: bool = False
    urgency: float = 0.0
    relation_delta: float = 0.0


class IntentLearningConfig(FlexibleModel):
    enabled: bool = False
    window: int = Field(default=40, ge=1, le=1000)
    decay: float = Field(default=0.9, gt=0.0, le=1.0)
    min_evidence: int = Field(default=2, ge=1, le=100)
    labels: dict[str, IntentLabelConfig] = Field(default_factory=dict)


class ProductionConfig(FlexibleModel):
    id: str
    location: str = ""
    inputs: dict[str, float] = Field(default_factory=dict)
    outputs: dict[str, float] = Field(default_factory=dict)
    ticks: int = Field(default=1, ge=1, le=1000)


class MerchantConfig(FlexibleModel):
    character: str
    resources: dict[str, float] = Field(default_factory=dict)
    capacity: float = Field(default=100.0, ge=0.0)
    markup: float = Field(default=0.0, ge=0.0, le=5.0)
    discount: float = Field(default=0.0, ge=0.0, le=1.0)
    stock: dict[str, float] = Field(default_factory=dict)


class EconomyConfig(FlexibleModel):
    enabled: bool = False
    currency: str = ""
    prices: dict[str, float] = Field(default_factory=dict)
    equilibrium: dict[str, float] = Field(default_factory=dict)
    production: list[ProductionConfig] = Field(default_factory=list)
    merchants: list[MerchantConfig] = Field(default_factory=list)
    elasticity: float = Field(default=0.05, ge=0.0, le=1.0)
    stock_elasticity: float = Field(default=0.0, ge=0.0, le=1.0)
    drift: float = Field(default=0.0, ge=0.0, le=1.0)
    spread: float = Field(default=0.1, ge=0.0, le=1.0)
    min_price: float = Field(default=0.1, gt=0.0)
    max_price: float = Field(default=1000.0, gt=0.0)
    stock_locations: list[str] = Field(default_factory=list)


class RelationAxisConfig(FlexibleModel):
    id: str
    label: str = ""
    high: float = Field(default=40.0, ge=0.0, le=100.0)
    low: float = Field(default=-40.0, ge=-100.0, le=0.0)
    tone: str = ""
    topics: list[str] = Field(default_factory=list)
    avoid: list[str] = Field(default_factory=list)


class WeatherStateConfig(FlexibleModel):
    id: str
    label: str = ""
    sight: float = Field(default=1.0, ge=0.0, le=2.0)
    sound: float = Field(default=1.0, ge=0.0, le=2.0)
    scent: float = Field(default=1.0, ge=0.0, le=2.0)
    movement: float = Field(default=1.0, ge=0.1, le=5.0)


class WeatherConfig(FlexibleModel):
    enabled: bool = False
    start: str = "clear"
    transition: float = Field(default=0.2, ge=0.0, le=1.0)
    states: list[WeatherStateConfig] = Field(default_factory=list)


class DeceptionConfig(FlexibleModel):
    enabled: bool = False
    dissonance: float = Field(default=0.3, ge=0.0, le=1.0)
    decay: float = Field(default=0.98, gt=0.0, le=1.0)
    threshold: float = Field(default=0.6, ge=0.0, le=1.0)


class BriefConfig(FlexibleModel):
    enabled: bool = True
    include_factions: bool = True
    include_resources: bool = True
    include_beliefs: bool = True
    include_intents: bool = True
    max_items: int = Field(default=6, ge=1, le=50)


class ConflictConfig(FlexibleModel):
    hostile_target: Literal["highest_priority", "all"] = "highest_priority"
    movement_capacity: int = Field(default=0, ge=0, le=1000)


class DriftConfig(FlexibleModel):
    path: list[list[float]] = Field(default_factory=list)
    speed: float = Field(default=1.0, ge=0.0)
    loop: bool = False


class OpeningConfig(FlexibleModel):
    width: float = Field(default=1.0, gt=0.0)
    offset: float = 0.0
    bottom: float = 0.0
    height: float = Field(default=2.0, gt=0.0)


class OccluderConfig(FlexibleModel):
    occluder_id: str
    label: str = ""
    location: str = ""
    x: float = 0.0
    y: float = 0.0
    length: float = Field(default=1.0, gt=0.0)
    width: float = Field(default=1.0, gt=0.0)
    orientation: float = 0.0
    height: float = Field(default=2.0, ge=0.0)
    base: float = 0.0
    opacity: dict[str, float] = Field(default_factory=dict)
    mobile: bool = False
    born: float = 0.0
    lifetime: float | None = Field(default=None, ge=0.0)
    drift: DriftConfig | None = None
    openings: list[OpeningConfig] = Field(default_factory=list)


class WorldConfig(FlexibleModel):
    name: str
    tagline: str = ""
    power_system: PowerSystemConfig = Field(default_factory=PowerSystemConfig)
    world_map: WorldMapConfig
    occluders: list[OccluderConfig] = Field(default_factory=list)
    time: TimeConfig = Field(default_factory=TimeConfig)
    npc_schedules: dict[str, Any] = Field(default_factory=dict)
    rumor_settings: dict[str, Any] = Field(default_factory=dict)
    event_settings: dict[str, Any] = Field(default_factory=dict)
    reaction_settings: dict[str, Any] = Field(default_factory=dict)
    belief_settings: dict[str, Any] = Field(default_factory=dict)
    status_duration_modifiers: dict[str, float] = Field(default_factory=dict)
    location_lexicon: dict[str, str] = Field(default_factory=dict)
    perception: dict[str, Any] = Field(default_factory=dict)
    goal_categories: list[GoalCategoryConfig] = Field(default_factory=list)
    factions: list[FactionConfig] = Field(default_factory=list)
    resources: list[ResourceConfig] = Field(default_factory=list)
    intent_rules: list[IntentRuleConfig] = Field(default_factory=list)
    intent_learning: IntentLearningConfig = Field(default_factory=IntentLearningConfig)
    economy: EconomyConfig = Field(default_factory=EconomyConfig)
    conflict: ConflictConfig = Field(default_factory=ConflictConfig)
    brief: BriefConfig = Field(default_factory=BriefConfig)
    relation_axes: list[RelationAxisConfig] = Field(default_factory=list)
    relation_decay: RelationDecayConfig = Field(default_factory=RelationDecayConfig)
    deception: DeceptionConfig = Field(default_factory=DeceptionConfig)
    weather: WeatherConfig = Field(default_factory=WeatherConfig)
    sight_hops: int = Field(default=1, ge=1, le=8)
    alertness: float = Field(default=1.0, ge=0.0, le=2.0)
    facing_enabled: bool = False
    max_skip_ticks: int = Field(default=240, ge=1, le=10000)
    default_location_lexicon: str = "default"
    simulation_frequency: SimulationFrequencyConfig = Field(default_factory=SimulationFrequencyConfig)


class GoalPlanStepConfig(FlexibleModel):
    goal: str = ""
    action: str = ""
    alternatives: list[str] = Field(default_factory=list)
    when: dict[str, Any] | None = None


class GoalConfig(FlexibleModel):
    id: str
    owner: str = ""
    priority: int = 5
    lifetime: Literal["persistent", "episode"] = "persistent"
    statement: str = ""
    category: str = ""
    plan_steps: list[GoalPlanStepConfig] = Field(default_factory=list)
    scene_goal: str = ""
    scene_goals: list[str] = Field(default_factory=list)
    scene_goals_by_location: dict[str, list[str]] = Field(default_factory=dict)
    origin: dict[str, Any] | None = None
    activation: dict[str, Any] = Field(default_factory=dict)
    taboo: list[str] = Field(default_factory=list)
    completion: dict[str, Any] = Field(default_factory=dict)


class NeedConfig(FlexibleModel):
    id: str
    owner: str = ""
    kind: Literal["physiological", "safety", "social", "esteem", "psychological"] = "psychological"
    value: float = Field(default=50, ge=0, le=100)
    consumes: dict[str, float] = Field(default_factory=dict)
    decay: dict[str, Any] = Field(default_factory=lambda: {"per_tick": 1})
    satisfy: list[str] = Field(default_factory=list)
    threshold: dict[str, float] = Field(default_factory=lambda: {"urgent": 30, "critical": 15})
    on_urgent: dict[str, Any] = Field(default_factory=dict)
    on_critical: dict[str, Any] = Field(default_factory=dict)


class MemoryConfig(FlexibleModel):
    memory_id: str
    owner: str = ""
    type: Literal["episodic", "hearsay", "inferred", "origin"] = "episodic"
    tick: int = 0
    location: str = ""
    participants: list[str] = Field(default_factory=list)
    content: str = ""
    importance: float = Field(default=50, ge=0, le=100)
    trigger: dict[str, Any] = Field(default_factory=dict)
    effects: dict[str, Any] = Field(default_factory=dict)
    decay: dict[str, Any] = Field(default_factory=dict)


class VoiceConfig(FlexibleModel):
    verbs: list[str] = Field(default_factory=list)
    descriptors: list[str] = Field(default_factory=list)
    speech: list[str] = Field(default_factory=list)


class CharacterConfig(FlexibleModel):
    id: str
    name: str
    role: Literal["protagonist", "ally", "rival", "antagonist", "mentor", "npc"] = "npc"
    tier: int = Field(default=0, ge=0, le=3)
    persistent: dict[str, Any] = Field(default_factory=dict)
    current: dict[str, Any] = Field(default_factory=dict)
    known: dict[str, Any] = Field(default_factory=dict)
    goals: list[GoalConfig] = Field(default_factory=list)
    needs: list[NeedConfig] = Field(default_factory=list)
    language_fingerprint: dict[str, Any] = Field(default_factory=dict)
    perception: dict[str, Any] = Field(default_factory=dict)
    address: str = ""
    faction: str = ""
    pov_weight: float = Field(default=0.0, ge=0.0, le=5.0)
    voice: VoiceConfig = Field(default_factory=VoiceConfig)
    behavior_tree_id: str | None = None

    @model_validator(mode="after")
    def fill_owners(self) -> CharacterConfig:
        for goal in self.goals:
            goal.owner = goal.owner or self.id
        for need in self.needs:
            need.owner = need.owner or self.id
        for memory in self.known.get("memory", []):
            if isinstance(memory, dict):
                memory["owner"] = memory.get("owner") or self.id
        return self


class CharactersFile(FlexibleModel):
    characters: list[CharacterConfig] = Field(min_length=1)


class EffectConfig(FlexibleModel):
    type: str
    target: str | None = None
    goal_id: str | None = None
    amount: float | None = None
    content: str | None = None
    owner: str | None = None
    importance: float | None = None
    to: str | None = None
    status: str | None = None
    need_id: str | None = None
    delta: float | None = None
    key: str | None = None
    location: str = ""
    axis: str = ""
    threshold: float | None = None
    rounds: int | None = None
    concession: float | None = None
    concession_curve: list[float] | None = None
    leverage: float | None = None
    gain: float | None = None
    patience: float | None = None
    patience_decay: float | None = None
    pressure_gain: float | None = None
    walkaway_pressure: float | None = None
    concede_relief: float | None = None
    success_flag: str = ""
    failure_flag: str = ""
    confidence: float | None = None
    value: Any = None
    x: float | None = None
    y: float | None = None
    length: float | None = None
    width: float | None = None
    orientation: float | None = None
    height: float | None = None
    medium: str = ""
    path: list[list[float]] | None = None
    speed: float | None = None
    loop: bool = False
    openings: list[OpeningConfig] | None = None
    label: str = ""
    lifetime: float | None = None


class SceneEffectConfig(FlexibleModel):
    target: Literal["scene", "flags", "character"] = "scene"
    key: str
    value: Any = None
    character_id: str = ""


class StateTransitionConfig(FlexibleModel):
    clear: list[str] = Field(default_factory=list)
    keep: list[str] = Field(default_factory=list)
    migrate: list[str] = Field(default_factory=list)


class ActionProfile(FlexibleModel):
    label: str = ""
    category: str = "action"
    tags: list[str] = Field(default_factory=list)
    base_duration: int = Field(default=1, ge=1, le=48)
    min_duration: int = Field(default=1, ge=1, le=48)
    max_duration: int = Field(default=8, ge=1, le=96)
    render_mode: Literal["narrative", "montage", "panel", "custom"] = "narrative"
    triggers_dialogue_manager: bool = False
    triggers_rule_check: bool = False
    default_template_pool: str = ""
    goal_affinity: dict[str, float] = Field(default_factory=dict)
    completion_effects: list[EffectConfig] = Field(default_factory=list)
    state_transition: StateTransitionConfig | None = None
    target: str = ""
    target_role: str = ""
    scent: str = ""
    loudness: float = Field(default=1.0, ge=0.0, le=10.0)
    required_items: list[str] = Field(default_factory=list)
    consumes_items: list[str] = Field(default_factory=list)
    intervention_keywords: list[str] = Field(default_factory=list)
    scene_effects: list[SceneEffectConfig] = Field(default_factory=list)

    @model_validator(mode="after")
    def check_duration(self) -> ActionProfile:
        if self.min_duration > self.max_duration:
            raise ValueError("min_duration 不能大于 max_duration")
        return self


class ActionsFile(FlexibleModel):
    action_profiles: dict[str, ActionProfile] = Field(min_length=1)


class BTNode(FlexibleModel):
    type: str
    name: str | None = None
    comment: str | None = None
    condition: dict[str, Any] | str | None = None
    children: list[BTNode] = Field(default_factory=list)
    action_id: str | None = None
    params: dict[str, Any] = Field(default_factory=dict)
    base_duration: int | None = None
    style_tags: list[str] = Field(default_factory=list)
    weight: float = Field(default=1.0, gt=0)
    goal_binding: str | None = None
    max_iterations: int = Field(default=3, ge=1, le=20)
    interactive: bool = False
    interactive_prompt: str = ""


class BehaviorTreeConfig(FlexibleModel):
    id: str
    goal_bindings: dict[str, str] = Field(default_factory=dict)
    default_root: str
    roots: dict[str, BTNode] = Field(min_length=1)


class BehaviorTreesFile(FlexibleModel):
    trees: list[BehaviorTreeConfig] = Field(min_length=1)


class ConvergenceConfig(FlexibleModel):
    required: list[str] = Field(default_factory=list)
    by_chapter: int = 0
    mechanism: Literal["natural", "forced"] = "natural"


class ArcForeshadowingConfig(FlexibleModel):
    plants: list[str] = Field(default_factory=list)
    reaps: list[str] = Field(default_factory=list)


class ArcConfig(FlexibleModel):
    id: str
    name: str
    target_chapters: list[int] = Field(default_factory=list)
    phases: dict[str, list[int]] = Field(default_factory=dict)
    phase_intensity: dict[str, float] = Field(default_factory=dict)
    required_characters: list[str] = Field(default_factory=list)
    key_events: list[str] = Field(default_factory=list)
    foreshadowing: ArcForeshadowingConfig = Field(default_factory=ArcForeshadowingConfig)
    convergence: ConvergenceConfig | None = None


class ArcsFile(FlexibleModel):
    arcs: list[ArcConfig] = Field(default_factory=list)


class ForeshadowingConfig(FlexibleModel):
    id: str
    content: str
    planted_chapter: int = 0
    planted_by: str = ""
    reap_in_arc: str = ""
    deadline_chapter: int = 0
    candidate_actions: list[str] = Field(default_factory=list)
    status: Literal["pending", "reaped", "overdue", "orphaned"] = "pending"


class ForeshadowingFile(FlexibleModel):
    foreshadowing: list[ForeshadowingConfig] = Field(default_factory=list)


class ValueOppositionConfig(FlexibleModel):
    pole_a: str
    pole_b: str


class MotifConfig(FlexibleModel):
    id: str
    description: str = ""
    recurrence_interval: int = Field(default=6, ge=1)
    action_ids: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class ImageConfig(FlexibleModel):
    id: str
    object: str
    meaning: str = ""


class AuthorialIntentConfig(FlexibleModel):
    theme: str = ""
    value_opposition: list[ValueOppositionConfig] = Field(default_factory=list)
    motifs: list[MotifConfig] = Field(default_factory=list)
    images: list[ImageConfig] = Field(default_factory=list)


class EmotionPointConfig(FlexibleModel):
    chapter: int = Field(ge=1)
    emotion: str
    intensity: float = Field(ge=0.0, le=1.0)


class EmotionCurveConfig(FlexibleModel):
    id: str
    arc_id: str = ""
    points: list[EmotionPointConfig] = Field(default_factory=list)


class TimeSpanConfig(FlexibleModel):
    ticks: int = Field(default=0, ge=0)
    days: int = Field(default=0, ge=0)
    months: int = Field(default=0, ge=0)
    years: int = Field(default=0, ge=0)


class TimeSkipConfig(FlexibleModel):
    from_chapter: int = Field(ge=0)
    to_chapter: int = Field(ge=1)
    span: TimeSpanConfig = Field(default_factory=TimeSpanConfig)
    render: Literal["omit", "summary", "montage"] = "summary"
    sync: list[str] = Field(default_factory=lambda: ["needs", "relationships", "world_events"])
    forbid_events: list[str] = Field(default_factory=list)


class NarrationConfig(FlexibleModel):
    reliability: Literal["reliable", "biased", "withholding"] = "reliable"
    bias_source: str = ""
    withhold: list[str] = Field(default_factory=list)
    bias_rendering: dict[str, str] = Field(default_factory=dict)


class TrapTriggerConfig(FlexibleModel):
    condition: dict[str, Any] | None = None
    chapter_range: list[int] = Field(default_factory=list)
    probability: float = Field(default=1.0, ge=0.0, le=1.0)


class TwistEffectConfig(FlexibleModel):
    type: str
    item: str = ""
    actual_effect: str = ""
    reveal_delay_ticks: int = Field(default=0, ge=0)
    content: str = ""
    key: str = ""
    value: Any = None
    target: str = ""
    delta: float = 0.0
    action_id: str = ""
    category: str = ""
    params: dict[str, Any] = Field(default_factory=dict)


class TwistEventConfig(FlexibleModel):
    id: str
    name: str = ""
    trigger: TrapTriggerConfig = Field(default_factory=TrapTriggerConfig)
    effect: TwistEffectConfig
    foreshadowing: dict[str, Any] = Field(default_factory=dict)


class HiddenRuleConfig(FlexibleModel):
    id: str
    surface_rule: str = ""
    actual_rule: str = ""
    discovery: dict[str, Any] = Field(default_factory=dict)
    narrative_on_discovery: str = ""
    consequence_if_not_discovered: dict[str, Any] = Field(default_factory=dict)


class BetrayalEventConfig(FlexibleModel):
    id: str
    character: str
    narration: str = ""
    trigger: TrapTriggerConfig = Field(default_factory=TrapTriggerConfig)
    effect: dict[str, Any] = Field(default_factory=dict)
    retroactive_foreshadowing: dict[str, Any] = Field(default_factory=dict)


class InstanceWorldRulesConfig(FlexibleModel):
    setting: str = ""
    physics: str = "normal"
    power_restriction: str = "none"
    map: dict[str, Any] = Field(default_factory=dict)
    surface_rule: str = ""
    hidden_rules: list[dict[str, Any]] = Field(default_factory=list)
    twist_events: list[dict[str, Any]] = Field(default_factory=list)
    npcs: list[dict[str, Any]] = Field(default_factory=list)
    boss: dict[str, Any] | None = None


class InstanceRewardConfig(FlexibleModel):
    base: dict[str, Any] = Field(default_factory=dict)
    hidden_rule_discovered: dict[str, Any] = Field(default_factory=dict)
    all_npcs_saved: dict[str, Any] = Field(default_factory=dict)


class InstanceFailureConfig(FlexibleModel):
    death: str = ""
    timeout: str = ""


class InstanceTemplateConfig(FlexibleModel):
    instance_id: str
    instance_name: str = ""
    difficulty: int = Field(default=1, ge=1, le=10)
    world_rules: InstanceWorldRulesConfig = Field(default_factory=InstanceWorldRulesConfig)
    entry_condition: dict[str, Any] | None = None
    reward: InstanceRewardConfig = Field(default_factory=InstanceRewardConfig)
    failure_consequence: InstanceFailureConfig = Field(default_factory=InstanceFailureConfig)


class InstancesFile(FlexibleModel):
    instances: list[InstanceTemplateConfig] = Field(default_factory=list)


class PovConfig(FlexibleModel):
    base_weight: float = 1.0
    side_weight: float = 0.7
    phase_factors: dict[str, float] = Field(default_factory=lambda: {"setup": 0.8, "climax": 1.5})
    urgent_threshold: float = 30.0
    urgent_statuses: list[str] = Field(default_factory=list)
    freshness_span: float = 10.0


class SceneSettingsConfig(FlexibleModel):
    max_actions: int = 30
    category_change_after: int = 16
    location_change_after: int = 12
    max_scenes: int = 3
    max_chapter_actions: int = 60
    clues_per_scene: int = 2
    completion_flag: str = ""
    completion_action: str = ""
    situation_boost: float = Field(default=1.6, ge=1.0, le=4.0)
    situation_probe_ticks: int = Field(default=2, ge=1, le=12)
    situation_scan_ticks: int = Field(default=8, ge=1, le=48)
    simulated_min_ratio: float = Field(default=0.6, ge=0.2, le=1.0)
    simulated_scene_actions: int = Field(default=8, ge=2, le=40)


class ObstacleRuleConfig(FlexibleModel):
    condition: dict[str, Any]
    text: str


class SceneTextConfig(FlexibleModel):
    obstacle_rules: list[ObstacleRuleConfig] = Field(default_factory=list)
    default_obstacle: str = "没有明显阻碍，但信息还不完整"
    default_goal: str = "观察现场，确认下一步"
    default_goals: list[str] = Field(default_factory=list)
    opening_hooks: list[str] = Field(default_factory=list)
    closing_hooks: list[str] = Field(default_factory=list)
    release_goals: list[str] = Field(default_factory=list)
    release_obstacles: list[str] = Field(default_factory=list)
    release_closes: list[str] = Field(default_factory=list)
    frame_template: str = "{time}，{location}。{protagonist}要{goal}，{obstacle}。"
    frame_templates: list[str] = Field(default_factory=list)
    revisit_frame_templates: list[str] = Field(default_factory=list)
    continuation_frame_templates: list[str] = Field(default_factory=list)
    turn_texts: dict[str, str | list[str]] = Field(default_factory=dict)
    turn_text: str = "张力到达临界点，结果偏离了原本的预期。"
    turn_text_pool: list[str] = Field(default_factory=list)
    exit_text: str = "场景结束，世界状态发生变化。"
    exit_texts: list[str] = Field(default_factory=list)
    transition_templates: list[str] = Field(default_factory=list)
    category_labels: dict[str, str] = Field(default_factory=dict)
    situation_goals: dict[str, list[str]] = Field(default_factory=dict)
    situation_obstacles: dict[str, list[str]] = Field(default_factory=dict)
    situation_turns: dict[str, list[str]] = Field(default_factory=dict)
    situation_exits: dict[str, list[str]] = Field(default_factory=dict)


class NarrativeConfig(FlexibleModel):
    phases: list[PhaseConfig] = Field(default_factory=list)
    phase_transitions: list[PhaseTransition] = Field(default_factory=list)
    chapter_source: Literal["outline", "situation", "simulated"] = "situation"
    chapter_modes: ChapterMode = Field(default_factory=ChapterMode)
    authorial_intent: AuthorialIntentConfig | None = None
    emotion_curves: list[EmotionCurveConfig] = Field(default_factory=list)
    time_skips: list[TimeSkipConfig] = Field(default_factory=list)
    narration: NarrationConfig | None = None
    twist_events: list[TwistEventConfig] = Field(default_factory=list)
    hidden_rules: list[HiddenRuleConfig] = Field(default_factory=list)
    betrayal_events: list[BetrayalEventConfig] = Field(default_factory=list)
    pov: PovConfig = Field(default_factory=PovConfig)
    scene_settings: SceneSettingsConfig = Field(default_factory=SceneSettingsConfig)
    scene_text: SceneTextConfig = Field(default_factory=SceneTextConfig)


class SentenceStyle(FlexibleModel):
    max_length: int = Field(default=24, ge=6, le=200)
    llm_max_length: int = Field(default=42, ge=12, le=120)
    prefer_period: bool = True
    prefer_exclamation: bool = False


class LexiconStyle(FlexibleModel):
    descriptor_pool: str = "default"
    verb_pool: str = "default"
    replacements: dict[str, str] = Field(default_factory=dict)


class ImageryStyle(FlexibleModel):
    domain: str = "default"
    density: float = Field(default=0.3, ge=0.0, le=1.0)


class PunctuationStyle(FlexibleModel):
    period_ratio: float = Field(default=0.7, ge=0.0, le=1.0)
    exclamation_ratio: float = Field(default=0.1, ge=0.0, le=1.0)
    ellipsis_ratio: float = Field(default=0.2, ge=0.0, le=1.0)


class WeaverStyle(FlexibleModel):
    connector_style: Literal["minimal", "explicit", "literary"] = "minimal"
    connectors: dict[str, list[str]] = Field(default_factory=dict)


class StyleProfile(FlexibleModel):
    description: str = ""
    detail_chance: float = Field(default=0.35, ge=0.0, le=1.0)
    samples: list[str] = Field(default_factory=list)
    sentence: SentenceStyle = Field(default_factory=SentenceStyle)
    lexicon: LexiconStyle = Field(default_factory=LexiconStyle)
    imagery: ImageryStyle = Field(default_factory=ImageryStyle)
    punctuation: PunctuationStyle = Field(default_factory=PunctuationStyle)
    weaver: WeaverStyle = Field(default_factory=WeaverStyle)


class StyleProfilesFile(FlexibleModel):
    styles: dict[str, StyleProfile] = Field(min_length=1)


MODALITIES: tuple[tuple[str, str], ...] = (
    ("text", "文本"),
    ("image", "图像"),
    ("audio", "音频"),
    ("video", "视频"),
    ("file", "文件"),
)
Modality = Literal["text", "image", "audio", "video", "file"]
_ENV_NAME = r"^[A-Za-z_][A-Za-z0-9_]*$"


class DemonstrationConfig(FlexibleModel):
    facts: str = Field(min_length=1)
    text: str = Field(min_length=1)


class ContinuationConfig(FlexibleModel):
    suffix: str = ""
    stop: list[str] = Field(default_factory=lambda: ["\n\n【", "\n\n\n"])
    drop_prefixes: list[str] = Field(default_factory=lambda: ["事实边界", "场景目标", "写法：", "提升要求"])
    demonstrations: list[DemonstrationConfig] = Field(default_factory=list)


VISUAL_TASKS = ("cover", "chapter", "scene")

VISUAL_TEMPLATES = {
    "cover": "{genre} 小说封面，书名《{title}》，{style}，{medium}，构图留出书名位置",
    "chapter": "第 {chapter} 章题图，{arc}，{phase}，地点是{location}，{mood}，{style}，{medium}",
    "scene": "{location}，{action}，{participants}，{mood}，{style}，{medium}",
}

TAG_SOURCES = ("genre", "location", "phase", "mood")

TAG_TASKS = {
    "cover": ["book cover", "vertical composition"],
    "chapter": ["scene illustration", "wide shot"],
    "scene": ["scene illustration"],
}


class TaggingConfig(FlexibleModel):
    """标签式图像模型的提示词配置。只使用题材、地点、时段与情绪这些枚举事实。"""

    prefix: list[str] = Field(default_factory=lambda: ["masterpiece", "best quality"])
    suffix: list[str] = Field(default_factory=lambda: ["highly detailed"])
    sources: list[str] = Field(default_factory=lambda: list(TAG_SOURCES))
    mapping: dict[str, dict[str, list[str]]] = Field(default_factory=dict)
    fallback: dict[str, list[str]] = Field(default_factory=dict)
    task_tags: dict[str, list[str]] = Field(default_factory=lambda: dict(TAG_TASKS))
    separator: str = ", "

    @model_validator(mode="after")
    def _check_sources(self) -> TaggingConfig:
        unknown = [item for item in self.sources if item not in TAG_SOURCES]
        if unknown:
            raise ValueError(f"标签来源不受支持：{'、'.join(unknown)}")
        return self

    def tags(self, task: str, values: dict[str, str]) -> list[str]:
        """按来源顺序取标签，未映射的值用兜底标签，仍没有就当场失败。"""
        result: list[str] = list(self.prefix)
        result.extend(self.task_tags.get(task, []))
        for source in self.sources:
            value = (values.get(source) or "").strip()
            if not value:
                continue
            mapped = self.mapping.get(source, {}).get(value)
            if mapped is None:
                mapped = self.fallback.get(source)
            if mapped is None:
                raise KeyError(f"标签词表缺少 {source} 的取值：{value}")
            result.extend(mapped)
        result.extend(self.suffix)
        return list(dict.fromkeys(item for item in result if item))


class VisualConfig(FlexibleModel):
    enabled: bool = False
    prompting: Literal["natural", "tags"] = "natural"
    tagging: TaggingConfig = Field(default_factory=TaggingConfig)
    medium: str = "电影剧照质感，自然光，克制配色"
    suffix: str = ""
    negative: str = ""
    size: dict[str, str] = Field(
        default_factory=lambda: {"cover": "1024x1536", "chapter": "1536x864", "scene": "1536x864"}
    )
    templates: dict[str, str] = Field(default_factory=lambda: dict(VISUAL_TEMPLATES))
    empty: dict[str, str] = Field(
        default_factory=lambda: {
            "title": "未定书名",
            "genre": "长篇",
            "tagline": "一段尚未写定的故事",
            "protagonist": "主角",
            "arc": "未定卷",
            "phase": "铺陈",
            "location": "室内",
            "mood": "平静",
            "action": "日常动作",
            "participants": "无人",
        }
    )
    inline_enabled: bool = False
    inline_max: int = Field(default=2, ge=1, le=6)
    assist: bool = False
    assist_template: str = ""
    assist_style: str = ""
    cache: bool = True
    cache_dir: str = ".cache/images"

    @model_validator(mode="after")
    def _check_templates(self) -> VisualConfig:
        missing = [task for task in VISUAL_TASKS if not self.templates.get(task)]
        if missing:
            raise ValueError(f"缺少配图模板：{'、'.join(missing)}")
        for task in self.templates:
            if task not in VISUAL_TASKS:
                raise ValueError(f"未知配图任务：{task}")
        return self


class LLMProviderConfig(FlexibleModel):
    id: str = Field(min_length=1, max_length=64)
    label: str = Field(default="", max_length=80)
    base_url: str = Field(min_length=1, max_length=256)
    api_key_env: str = Field(default="OPENAI_API_KEY", pattern=_ENV_NAME)
    endpoint: Literal["chat", "completion"] = "chat"
    timeout: float = Field(default=30.0, gt=0.0, le=600.0)


class LLMModelConfig(FlexibleModel):
    id: str = Field(min_length=1, max_length=64)
    provider: str = Field(default="", max_length=64)
    label: str = Field(default="", max_length=80)
    base_url: str = "https://api.openai.com/v1"
    model: str = Field(default="gpt-4o-mini", min_length=1, max_length=128)
    api_key_env: str = Field(default="OPENAI_API_KEY", pattern=_ENV_NAME)
    input_modalities: list[Modality] = Field(default_factory=lambda: ["text"], min_length=1)
    output_modalities: list[Modality] = Field(default_factory=lambda: ["text"], min_length=1)
    temperature: float = Field(default=0.7, ge=0.0, le=2.0)
    max_tokens: int = Field(default=800, ge=64, le=262144)
    timeout: float = Field(default=30.0, gt=0.0, le=600.0)
    thinking: Literal["auto", "enabled", "disabled"] = "auto"
    endpoint: Literal["chat", "completion"] = "chat"

    @property
    def text_capable(self) -> bool:
        return "text" in self.input_modalities and "text" in self.output_modalities


LLM_TASKS = ("scene", "polish", "dialogue", "diagnosis", "readers", "editorial", "repair", "cover", "chapter", "visual")


class LLMConfig(FlexibleModel):
    renderer: Literal["template", "llm"] = "template"
    prompting: Literal["instructions", "demonstration"] = "instructions"
    continuation: ContinuationConfig = Field(default_factory=ContinuationConfig)
    active_model: str = "default"
    models: list[LLMModelConfig] = Field(
        default_factory=lambda: [LLMModelConfig(id="default", label="默认模型")],
        min_length=1,
    )
    providers: list[LLMProviderConfig] = Field(default_factory=list)
    tasks: dict[str, str] = Field(default_factory=dict)
    cache: bool = True
    cache_dir: str = ".cache/llm"

    @model_validator(mode="before")
    @classmethod
    def _inherit_providers(cls, data: Any) -> Any:
        """模型只写归属与差异，连接参数从供应商继承。"""
        if not isinstance(data, dict):
            return data
        providers = {str(item.get("id", "")): item for item in data.get("providers") or [] if isinstance(item, dict)}
        if data.get("models") is None:
            return data
        models: list[Any] = []
        for raw in data["models"]:
            if not isinstance(raw, dict):
                models.append(raw)
                continue
            provider_id = str(raw.get("provider") or "")
            merged = dict(raw)
            if provider_id:
                provider = providers.get(provider_id)
                if provider is None:
                    raise ValueError(f"模型 {raw.get('id')} 引用了不存在的供应商：{provider_id}")
                for key in ("base_url", "api_key_env", "endpoint", "timeout"):
                    if not merged.get(key):
                        merged[key] = provider.get(key)
            models.append(merged)
        return {**data, "models": models}

    @model_validator(mode="after")
    def _check_models(self) -> LLMConfig:
        ids = [model.id for model in self.models]
        if len(set(ids)) != len(ids):
            raise ValueError("模型 id 重复")
        if self.active_model not in ids:
            raise ValueError(f"当前模型不存在：{self.active_model}")
        if self.renderer == "llm" and not self.get_model().text_capable:
            raise ValueError("大模型渲染要求当前模型支持文本输入与文本输出")
        if self.endpoint_style == "completion" and self.prompting != "demonstration":
            raise ValueError("补全接口没有指令通道，prompting 必须是 demonstration")
        if self.prompting == "demonstration" and not self.continuation.demonstrations:
            raise ValueError("续写模式至少需要一组示例，否则模型不知道要写什么")
        ids = {model.id for model in self.models}
        for task, model_id in self.tasks.items():
            if task not in LLM_TASKS:
                raise ValueError(f"未知的任务：{task}")
            if model_id not in ids:
                raise ValueError(f"任务 {task} 指向不存在的模型：{model_id}")
        return self

    @property
    def endpoint_style(self) -> str:
        return self.get_model().endpoint

    @property
    def structured_capable(self) -> bool:
        """结构化任务要求对话接口加指令式提示，续写模型做不到。"""
        return self.prompting == "instructions" and self.endpoint_style == "chat"

    def get_model(self, model_id: str | None = None, task: str = "") -> LLMModelConfig:
        """按模型编号取模型；给了任务名时先查任务分配。"""
        target = model_id or self.tasks.get(task) or self.active_model
        for model in self.models:
            if model.id == target:
                return model
        raise ConfigError(f"模型不存在：{target}")


class TemplateVariable(FlexibleModel):
    source: str
    required: bool = False
    fallback: str | None = None


class TemplateEntry(FlexibleModel):
    template_id: str
    category: Literal["action", "dialogue", "description", "transition"] = "action"
    tags: list[str] = Field(default_factory=list)
    template: str
    variables: dict[str, TemplateVariable] = Field(default_factory=dict)
    conditions: list[dict[str, Any]] = Field(default_factory=list)
    weight: float = Field(default=1.0, gt=0)
    cooldown_turns: int = Field(default=0, ge=0)
    variants: list[str] = Field(default_factory=list)


BTNode.model_rebuild()
