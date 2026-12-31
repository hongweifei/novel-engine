"""配图服务：提示词拼装、图像生成与资产库读写。"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard
from novel_engine.errors import EngineStateError
from novel_engine.narrative.structure import NarrativeStructure
from novel_engine.visual.assets import AssetLibrary, public
from novel_engine.visual.assist import PromptAssist
from novel_engine.visual.generator import ImageGenerator
from novel_engine.visual.illustrate import plan as plan_illustrations
from novel_engine.visual.prompts import chapter_prompt, cover_prompt, scene_prompt


class AssetService:
    def __init__(
        self,
        bundle: ConfigBundle,
        blackboard: Blackboard,
        store_root: Path,
        cache_root: Path,
        clients: Any,
        budget: Any = None,
        narrative: NarrativeStructure | None = None,
        style: Callable[[], str] | None = None,
        assist: bool = False,
    ) -> None:
        self._bundle = bundle
        self._board = blackboard
        self._root = store_root
        self._cache_root = cache_root
        self._clients = clients
        self._budget = budget
        self._narrative = narrative
        self._style = style or (lambda: "")
        self._assist = (
            PromptAssist(bundle.llm, bundle.visual, clients, cache_root if bundle.visual.cache else None)
            if assist or bundle.visual.assist
            else None
        )

    @property
    def visual(self):
        return self._bundle.visual

    def library(self) -> AssetLibrary:
        return AssetLibrary.load(self._root)

    def list(self, task: str = "", chapter: int | None = None, scene_id: str = "") -> list[dict[str, Any]]:
        return [public(item) for item in self.library().query(task, chapter, scene_id)]

    def generate(
        self,
        task: str,
        chapter: int | None = None,
        scene_id: str = "",
        provider: str = "",
        prompt: str = "",
    ) -> dict[str, Any]:
        if not self._bundle.visual.enabled:
            raise EngineStateError("配图未启用，请在配图配置中打开 enabled")
        text = prompt.strip() or self._prompt(task, chapter)
        text = self._rewrite(text, task)
        generator = self._generator(task)
        asset = generator.generate(task, text, chapter=chapter, scene_id=scene_id, provider=provider)
        return public(asset)

    def illustrate(self, chapter: Any) -> list[dict[str, Any]]:
        if not self._bundle.visual.inline_enabled:
            raise EngineStateError("正文插图未启用，请在配图配置中打开 inline_enabled")
        mood = str(self._board.get("emotion.emotion", "") or "")
        style = self._style_profile()
        plans = plan_illustrations(
            chapter.text,
            chapter.scenes,
            self._bundle.visual.inline_max,
            lambda scene: self._rewrite(self._scene_prompt(scene, style, mood), "scene"),
        )
        if not plans:
            return []
        generator = self._generator("scene")
        result: list[dict[str, Any]] = []
        for item in plans:
            asset = generator.generate("scene", item.prompt, chapter=chapter.number, scene_id=item.scene_id)
            result.append(
                {
                    "asset_id": asset.asset_id,
                    "after": item.after,
                    "caption": item.caption,
                    "scene_id": item.scene_id,
                    "url": f"/api/assets/{asset.asset_id}",
                }
            )
        return result

    def _rewrite(self, prompt: str, task: str) -> str:
        """配图辅助开启时，用文本模型把提示词改成目标模型偏好的形式。"""
        if self._assist is None:
            return prompt
        return self._assist.rewrite(prompt, task)

    def _prompt(self, task: str, chapter: int | None) -> str:
        style = self._style_profile()
        if task == "cover":
            return cover_prompt(self._bundle, style, self._board.get("book.title", ""))
        if task == "chapter":
            return chapter_prompt(
                self._bundle,
                style,
                chapter or self._board.current_chapter(),
                self._arc_name(),
                self._board.get("narrative_phase", ""),
                self._board.location(self._bundle.meta.protagonist),
                self._board.get("emotion.emotion", ""),
            )
        if task == "scene":
            return self._scene_prompt(
                self._board.scene(),
                style,
                str(self._board.get("emotion.emotion", "") or ""),
            )
        raise EngineStateError(f"未知配图任务：{task}")

    def _scene_prompt(self, scene: dict[str, Any], style: Any, mood: str) -> str:
        body = str(scene.get("text", ""))
        return scene_prompt(
            self._bundle,
            style,
            {
                "location": scene.get("location", ""),
                "goal": (body.split("。")[0] if body else "") or str(scene.get("goal", "")),
                "participants": scene.get("participants", []),
            },
            mood,
        )

    def _style_profile(self) -> Any:
        return self._bundle.style(self._style())

    def _arc_name(self) -> str:
        arc = self._narrative.get_current_arc() if self._narrative else None
        return arc.name if arc else ""

    def _generator(self, task: str) -> ImageGenerator:
        model = self._bundle.llm.get_model(task=task)
        return ImageGenerator(
            self._bundle.llm,
            self._bundle.visual,
            self.library(),
            client=self._clients.get(model.base_url, model.timeout),
            cache_dir=self._cache_root if self._bundle.visual.cache else None,
            budget=self._budget,
        )
