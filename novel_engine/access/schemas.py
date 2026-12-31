"""接入层请求模型。"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from novel_engine.config.schemas import (
    ContinuationConfig,
    LLMConfig,
    LLMModelConfig,
    LLMProviderConfig,
)
from novel_engine.errors import ConfigError


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StartRequest(StrictModel):
    stack_id: str
    style: str | None = None
    new_book: bool = False
    title: str | None = None


class GenerateRequest(StrictModel):
    count: int = Field(default=1, ge=1, le=50)


class InterveneRequest(StrictModel):
    text: str = Field(min_length=1, max_length=200)


class StyleRequest(StrictModel):
    style: str


class InteractiveRequest(StrictModel):
    enabled: bool = True


class ChoiceRequest(StrictModel):
    action_id: str


class CharacterStateRequest(StrictModel):
    character_id: str
    attr: str
    value: Any


class FlagRequest(StrictModel):
    key: str
    value: Any = True


class GoalUrgencyRequest(StrictModel):
    goal_id: str
    urgency: float = Field(ge=0, le=200)


class MemoryRequest(StrictModel):
    character_id: str
    entry: dict[str, Any]


class ChapterEditRequest(StrictModel):
    text: str = Field(min_length=1, max_length=200000)


class CritiqueRequest(StrictModel):
    chapter_number: int | None = Field(default=None, ge=1)


class ConfigWriteRequest(StrictModel):
    stack_id: str
    path: str
    content: str


class StyleAnalyzeRequest(StrictModel):
    sample_text: str = Field(min_length=20, max_length=200000)


class ConfigGenerateRequest(StrictModel):
    description: str = Field(min_length=4, max_length=300)


class ABRequest(StrictModel):
    stack_id: str | None = None
    chapter_number: int | None = Field(default=None, ge=1)


class LLMSettingsRequest(StrictModel):
    renderer: Literal["template", "llm"]
    prompting: Literal["instructions", "demonstration"] = "instructions"
    active_model: str
    providers: list[LLMProviderConfig] = Field(default_factory=list)
    models: list[LLMModelConfig]
    tasks: dict[str, str] = Field(default_factory=dict)
    continuation: ContinuationConfig = Field(default_factory=ContinuationConfig)
    cache: bool = True
    cache_dir: str = ".cache/llm"
    secrets: dict[str, str] = Field(default_factory=dict)

    def config(self) -> LLMConfig:
        try:
            return LLMConfig(
                renderer=self.renderer,
                prompting=self.prompting,
                active_model=self.active_model,
                providers=self.providers,
                models=self.models,
                tasks=self.tasks,
                continuation=self.continuation,
                cache=self.cache,
                cache_dir=self.cache_dir,
            )
        except ValidationError as exc:
            error = exc.errors()[0]
            detail = error.get("ctx", {}).get("error") or error["msg"]
            raise ConfigError(f"大模型配置校验失败：{detail}") from exc


class AssetRequest(StrictModel):
    task: Literal["cover", "chapter", "scene"] = "cover"
    chapter: int | None = None
    scene_id: str = ""
    provider: str = ""
    prompt: str = ""


class LLMTestRequest(StrictModel):
    model: LLMModelConfig
    api_key: str | None = None


class ConfigWriteStackRequest(StrictModel):
    description: str = Field(min_length=4, max_length=300)
    name: str | None = Field(default=None, min_length=1, max_length=80)


class ProjectTitleRequest(StrictModel):
    title: str = Field(min_length=1, max_length=80)
