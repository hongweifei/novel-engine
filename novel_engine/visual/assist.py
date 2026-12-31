"""提示词辅助：用文本模型把引擎拼出的配图需求改写成目标模型偏好的形式。"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from novel_engine.config.env import read_key
from novel_engine.config.schemas import LLMConfig, VisualConfig
from novel_engine.expression.llm_renderer import request_text

ASSIST_TASK = "visual"


class PromptAssist:
    """把确定性拼出的提示词交给文本模型改写，结果按提示词摘要缓存。"""

    def __init__(
        self,
        config: LLMConfig,
        visual: VisualConfig,
        client_factory: Any,
        cache_dir: Path | None = None,
    ) -> None:
        self._config = config
        self._visual = visual
        self._clients = client_factory
        self._cache_dir = cache_dir
        self._model = config.get_model(task=ASSIST_TASK)
        self._client = client_factory.get(self._model.base_url, self._model.timeout)

    def rewrite(self, prompt: str, task: str) -> str:
        template = self._visual.assist_template
        if not template:
            raise KeyError("配图辅助需要 assist_template")
        missing = [key for key in ("{prompt}", "{task}") if key not in template]
        if missing:
            raise KeyError(f"配图辅助模板缺少占位符：{'、'.join(missing)}")
        text = template.format(prompt=prompt, task=task)
        digest = hashlib.sha1(f"{self._model.model}|{task}|{text}".encode("utf-8")).hexdigest()
        cached = self._read(digest)
        if cached is not None:
            return cached
        key = read_key(self._model.api_key_env)
        result = request_text(
            self._client,
            self._model,
            text,
            api_key=key or None,
            temperature=min(self._model.temperature, 0.4),
        )
        if not result:
            raise ValueError("配图辅助返回空内容")
        self._write(digest, result)
        return result

    def _read(self, digest: str) -> str | None:
        if self._cache_dir is None:
            return None
        path = self._cache_dir / f"{digest}.txt"
        if not path.exists():
            return None
        value = path.read_text(encoding="utf-8").strip()
        return value or None

    def _write(self, digest: str, value: str) -> None:
        if self._cache_dir is None:
            return
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        (self._cache_dir / f"{digest}.txt").write_text(value, encoding="utf-8")
