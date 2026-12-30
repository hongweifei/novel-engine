"""类型配方：按题材声明的市场参数与结构约束。"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class RecipeModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RecipePace(RecipeModel):
    words: int = Field(default=2400, ge=600, le=6000)
    min_words_ratio: float = Field(default=0.7, ge=0.3, le=1)
    scenes: int = Field(default=4, ge=2, le=8)
    actions_per_scene: int = Field(default=3, ge=1, le=8)
    dialogue_ratio: float = Field(default=0.35, ge=0, le=1)


class RecipeMarket(RecipeModel):
    retention: float = Field(default=0.6, ge=0, le=1)
    flush_density: float = Field(default=0.35, ge=0, le=1)
    info_gap: float = Field(default=0.5, ge=0, le=1)
    relationship_tension: float = Field(default=0.2, ge=0, le=1)
    growth: bool = False
    levels_per_chapter: float = Field(default=1.0, ge=0.1, le=10)
    antagonist_ratio: float = Field(default=1.0, ge=0.1, le=5)
    cost_actions: list[str] = Field(default_factory=lambda: ["combat", "fire_weapon"])


class RecipeContract(RecipeModel):
    opening_hook: bool = True
    mid_beats: int = Field(default=2, ge=1, le=6)
    closing_hook: bool = True
    min_scenes: int = Field(default=2, ge=1, le=8)


class RecipeBeats(RecipeModel):
    release_every: int = Field(default=1, ge=1, le=5)
    repression_ratio: float = Field(default=0.65, ge=0, le=1)


class GenreRecipe(RecipeModel):
    id: str = ""
    name: str = ""
    audience: str = ""
    pace: RecipePace = Field(default_factory=RecipePace)
    market: RecipeMarket = Field(default_factory=RecipeMarket)
    contract: RecipeContract = Field(default_factory=RecipeContract)
    beats: RecipeBeats = Field(default_factory=RecipeBeats)
