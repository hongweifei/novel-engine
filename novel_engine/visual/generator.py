"""配图生成：请求图像、缓存与写入资产库。"""

from __future__ import annotations

import base64
import hashlib
import time
from pathlib import Path
from typing import Any

import httpx

from novel_engine.config.env import read_key
from novel_engine.config.schemas import LLMConfig, LLMModelConfig, VisualConfig
from novel_engine.errors import ModelError
from novel_engine.expression.llm_renderer import LLMResponseError
from novel_engine.visual.assets import IMAGE_SUFFIX, Asset, AssetLibrary, now


class ImageResponseError(ModelError):
    """模型响应缺少图像。"""


def request_image(
    client: httpx.Client,
    model: LLMModelConfig,
    prompt: str,
    size: str,
    api_key: str | None = None,
) -> tuple[bytes, str]:
    """请求一张图，返回字节与扩展名。兼容内嵌编码与地址两种返回。"""
    key = api_key if api_key is not None else read_key(model.api_key_env)
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    body: dict[str, Any] = {"model": model.model, "prompt": prompt, "n": 1}
    if size:
        body["size"] = size
    response = client.post(f"{model.base_url.rstrip('/')}/images/generations", headers=headers, json=body)
    response.raise_for_status()
    payload = response.json()
    try:
        entry = payload["data"][0]
    except (KeyError, IndexError, TypeError) as exc:
        raise ImageResponseError(f"模型响应缺少图像：{payload}") from exc
    encoded = entry.get("b64_json")
    if encoded:
        return base64.b64decode(encoded), ".png"
    url = entry.get("url")
    if url:
        image = client.get(url)
        image.raise_for_status()
        return image.content, _suffix(image.headers.get("content-type", ""))
    raise ImageResponseError(f"模型响应缺少图像：{payload}")


def _suffix(content_type: str) -> str:
    for suffix, mime in IMAGE_SUFFIX.items():
        if mime == content_type:
            return suffix
    return ".png"


class ImageGenerator:
    def __init__(
        self,
        config: LLMConfig,
        visual: VisualConfig,
        library: AssetLibrary,
        client: httpx.Client | None = None,
        cache_dir: Path | None = None,
        budget: Any = None,
    ) -> None:
        self._config = config
        self._visual = visual
        self._library = library
        self._cache_dir = cache_dir
        self._budget = budget
        self._client = client or httpx.Client(timeout=config.get_model().timeout * 3)

    def generate(
        self,
        task: str,
        prompt: str,
        chapter: int | None = None,
        scene_id: str = "",
        provider: str = "",
    ) -> Asset:
        model = self._model_for(task, provider)
        size = self._visual.size.get(task, "")
        digest = hashlib.sha1(f"{model.model}|{size}|{prompt}".encode("utf-8")).hexdigest()
        cached = self._cached(digest)
        if cached is not None:
            data, suffix = cached
        else:
            if self._budget is not None:
                self._budget.reserve("image")
            started = time.perf_counter()
            try:
                data, suffix = request_image(self._client, model, prompt, size)
            except Exception as exc:
                if self._budget is not None:
                    self._budget.record(
                        "image",
                        model=model.model,
                        ok=False,
                        latency_ms=round((time.perf_counter() - started) * 1000),
                        error=str(exc),
                    )
                raise
            if self._budget is not None:
                self._budget.record(
                    "image",
                    model=model.model,
                    ok=True,
                    latency_ms=round((time.perf_counter() - started) * 1000),
                )
            if self._cache_dir is not None:
                self._cache_dir.mkdir(parents=True, exist_ok=True)
                (self._cache_dir / f"{digest}{suffix}").write_bytes(data)
        asset = Asset(
            asset_id=digest,
            task=task,
            prompt=prompt,
            model=model.model,
            provider=model.provider or model.base_url,
            size=size,
            file=f"{digest}{suffix}",
            created_at=now(),
            chapter=chapter,
            scene_id=scene_id,
        )
        self._library.root.mkdir(parents=True, exist_ok=True)
        (self._library.root / asset.file).write_bytes(data)
        self._library.add(asset)
        return asset

    def _model_for(self, task: str, provider: str) -> LLMModelConfig:
        if provider:
            for model in self._config.models:
                if model.id == provider or model.provider == provider:
                    if "image" not in model.output_modalities:
                        raise LLMResponseError(f"模型 {model.id} 不支持图像输出")
                    return model
        return model_for(self._config, task)

    def _cached(self, digest: str) -> tuple[bytes, str] | None:
        if self._cache_dir is None:
            return None
        for suffix in IMAGE_SUFFIX:
            path = self._cache_dir / f"{digest}{suffix}"
            if path.exists():
                return path.read_bytes(), suffix
        return None


def model_for(config: LLMConfig, task: str) -> LLMModelConfig:
    """配图任务使用的模型，要求支持图像输出。"""
    model = config.get_model(task=task)
    if "image" not in model.output_modalities:
        raise LLMResponseError(f"模型 {model.id} 不支持图像输出")
    return model
