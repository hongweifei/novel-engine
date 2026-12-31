"""可选的大模型场景渲染器。默认关闭，失败时回退到模板渲染。"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from novel_engine.config.env import read_key
from novel_engine.config.schemas import LLMConfig, LLMModelConfig, StyleProfile
from novel_engine.core.models import ActionResult, Scene
from novel_engine.errors import ModelError


class LLMResponseError(ModelError):
    """模型响应缺少对话内容。"""


class LLMUnsupportedError(ModelError):
    """续写模型不能执行需要指令遵循的结构化任务。"""


def require_structured(config: LLMConfig) -> None:
    """结构化任务要求对话接口加指令式提示，续写模型做不到，当场拒绝。"""
    if not config.structured_capable:
        raise LLMUnsupportedError(
            "当前模型使用续写式提示或补全接口，无法执行需要输出结构的任务；请改用对话接口与指令式提示，或关闭该功能"
        )


@dataclass
class SceneRenderContext:
    scene: Scene
    actions: list[ActionResult]
    paragraphs: list[str]
    style: StyleProfile
    protagonist: str
    facts: dict[str, Any] = field(default_factory=dict)
    location_props: list[str] = field(default_factory=list)
    forbidden_locations: list[str] = field(default_factory=list)
    forbidden_props: list[str] = field(default_factory=list)
    participant_voices: list[str] = field(default_factory=list)
    protagonist_profile: str = ""
    brief: Any = None
    revisit: bool = False
    evidence_budget: int = 2
    reader_notes: list[str] = field(default_factory=list)
    draft: str = ""
    recent_phrases: list[str] = field(default_factory=list)
    frame: str = ""
    close: list[str] = field(default_factory=list)


@dataclass
class LLMRenderResult:
    text: str | None = None
    error: str | None = None


class LLMCache:
    def __init__(self, directory: str) -> None:
        self._directory = Path(directory)

    def get(self, key: str) -> str | None:
        path = self._directory / f"{key}.txt"
        return path.read_text(encoding="utf-8") if path.exists() else None

    def set(self, key: str, text: str) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        (self._directory / f"{key}.txt").write_text(text, encoding="utf-8")


def request_text(
    client: httpx.Client,
    model: LLMModelConfig,
    prompt: str,
    max_tokens: int | None = None,
    api_key: str | None = None,
    temperature: float | None = None,
    thinking: str | None = None,
    stop: list[str] | None = None,
) -> str:
    """按模型声明的接口请求文本。补全接口没有指令通道，只接收续写前缀。"""
    key = api_key if api_key is not None else read_key(model.api_key_env)
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    base = model.base_url.rstrip("/")
    if model.endpoint == "completion":
        body: dict[str, Any] = {
            "model": model.model,
            "prompt": prompt,
            "temperature": model.temperature if temperature is None else temperature,
            "max_tokens": max_tokens or model.max_tokens,
        }
        if stop:
            body["stop"] = stop
        response = client.post(f"{base}/completions", headers=headers, json=body)
        response.raise_for_status()
        payload = response.json()
        try:
            content = payload["choices"][0]["text"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMResponseError(f"模型响应缺少补全内容：{payload}") from exc
        if not content:
            raise LLMResponseError(f"模型响应缺少补全内容：{payload}")
        return str(content).strip()
    body = {
        "model": model.model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": model.temperature if temperature is None else temperature,
        "max_tokens": max_tokens or model.max_tokens,
    }
    mode = thinking if thinking is not None else model.thinking
    if mode != "auto":
        body["thinking"] = {"type": mode}
    if stop:
        body["stop"] = stop
    response = client.post(f"{base}/chat/completions", headers=headers, json=body)
    response.raise_for_status()
    payload = response.json()
    try:
        choice = payload["choices"][0]
        message = choice["message"]
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMResponseError(f"模型响应缺少候选列表首项：{payload}") from exc
    content = message.get("content")
    if not content:
        reasoning = message.get("reasoning_content")
        finish = choice.get("finish_reason")
        if reasoning:
            raise LLMResponseError(
                f"模型只返回思考内容（finish_reason={finish}，思考 {len(str(reasoning))} 字）；"
                "请提高 max_tokens 或关闭思考模式"
            )
        raise LLMResponseError(f"模型响应缺少正文：{payload}")
    return str(content).strip()


def probe_model(
    model: LLMModelConfig,
    api_key: str | None = None,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    connection = client or httpx.Client(timeout=model.timeout)
    try:
        prefix = "夜色落在青石板上" if model.endpoint == "completion" else "只回复四个字：连接正常"
        content = request_text(connection, model, prefix, max_tokens=16384, api_key=api_key)
    except (httpx.HTTPError, LLMResponseError) as exc:
        return {"ok": False, "error": str(exc)}
    return {
        "ok": True,
        "latency_ms": round((time.perf_counter() - started) * 1000),
        "reply": content[:200],
    }


class LLMRenderer:
    def __init__(
        self,
        config: LLMConfig,
        client: httpx.Client | None = None,
        budget: Any = None,
        task: str = "scene",
    ) -> None:
        self._config = config
        self._model = config.get_model(task=task)
        self._client = client or httpx.Client(timeout=self._model.timeout)
        self._cache = LLMCache(config.cache_dir) if config.cache else None
        self._budget = budget

    def render(
        self,
        context: SceneRenderContext,
        force: bool = False,
        retry: bool = False,
        polish: bool = False,
        diagnosis: list[dict] | None = None,
    ) -> LLMRenderResult:
        if not force and self._config.renderer != "llm":
            return LLMRenderResult()
        if self._config.prompting == "demonstration":
            prompt = self._build_continuation(context)
        else:
            prompt = self._build_prompt(context, retry=retry, polish=polish, diagnosis=diagnosis)
        key = self._cache_key(prompt)
        if self._cache:
            cached = self._cache.get(key)
            if cached:
                return LLMRenderResult(text=cached)
        if self._budget is not None:
            try:
                self._budget.reserve("render")
            except Exception as exc:
                return LLMRenderResult(error=str(exc))
        started = time.perf_counter()
        try:
            text = request_text(self._client, self._model, prompt, stop=self._stop())
        except Exception as exc:
            if self._budget is not None:
                self._budget.record(
                    "render",
                    model=self._model.model,
                    ok=False,
                    latency_ms=round((time.perf_counter() - started) * 1000),
                    error=str(exc),
                )
            return LLMRenderResult(error=str(exc))
        if self._budget is not None:
            self._budget.record(
                "render",
                model=self._model.model,
                ok=True,
                latency_ms=round((time.perf_counter() - started) * 1000),
            )
        if self._config.prompting == "demonstration":
            text = self._clean_continuation(text)
        if not text:
            return LLMRenderResult(error="模型返回空内容")
        if self._cache:
            self._cache.set(key, text)
        return LLMRenderResult(text=text)

    def _stop(self) -> list[str] | None:
        """续写模式用停止序列截断，指令模式不设置。"""
        if self._config.prompting != "demonstration":
            return None
        return list(self._config.continuation.stop)

    def _clean_continuation(self, text: str) -> str:
        """截掉停止序列之后的内容，去掉模型复述的事实边界。"""
        value = text
        for stop in self._config.continuation.stop:
            if not stop:
                continue
            index = value.find(stop)
            if index >= 0:
                value = value[:index]
        prefixes = self._config.continuation.drop_prefixes
        lines = [line for line in value.splitlines() if not any(line.strip().startswith(item) for item in prefixes)]
        cleaned = "\n".join(lines).strip()
        return cleaned.strip("`").strip()

    def _build_continuation(self, context: SceneRenderContext) -> str:
        """续写式提示：只给示例、事实边界与续写锚点，不给指令。"""
        config = self._config.continuation
        blocks: list[str] = []
        for index, sample in enumerate(config.demonstrations, start=1):
            blocks.append(f"【样例{index}】\n事实边界：\n{sample.facts}\n续写：\n{sample.text}")
        actions = "\n".join(
            f"- {action.action_id}：{paragraph}"
            for action, paragraph in zip(context.actions, context.paragraphs, strict=False)
        )
        blocks.append(
            "事实边界：\n"
            f"{actions}\n"
            f"场景目标：{context.scene.goal}\n"
            f"阻碍：{context.scene.obstacle}\n"
            f"地点：{context.scene.location}\n"
            f"在场人物：{'、'.join(context.scene.participants) or '无'}\n"
            f"{config.suffix}"
        )
        return "\n\n".join(blocks)

    def _cache_key(self, prompt: str) -> str:
        identity = f"{self._model.base_url}|{self._model.model}|{self._model.temperature}|{self._model.max_tokens}"
        return hashlib.sha1(f"{identity}\n{prompt}".encode("utf-8")).hexdigest()

    def _build_prompt(
        self,
        context: SceneRenderContext,
        retry: bool = False,
        polish: bool = False,
        diagnosis: list[dict] | None = None,
    ) -> str:
        actions = "\n".join(
            f"- {action.action_id}: {paragraph or '（叙述保留）'}"
            for action, paragraph in zip(context.actions, context.paragraphs, strict=False)
        )
        style = context.style
        facts = context.facts
        imagery = (
            f"意象领域：{style.imagery.domain}，密度：{style.imagery.density}\n"
            if style.imagery.domain != "default"
            else ""
        )
        connector = f"连接词风格：{style.weaver.connector_style}\n" if style.weaver.connector_style != "minimal" else ""
        samples = "\n".join(f"  - {item}" for item in style.samples[:2]) or "  无"
        recent = "、".join(item for item in context.recent_phrases[:6] if item) or "无"
        revisit_line = (
            "本场景是同一地点在本章的再次进入：用可见的变化交代时间已经过去，"
            "例如光线、天气、物件位置；不要写「隔了几天」「几个小时后」这类笼统的时间副词，"
            "也不要重复上一版的布景与动作。\n"
            if context.revisit
            else ""
        )
        revision = "这次请换一种句式与观察角度，避免重复近期短语与比喻。\n" if retry else ""
        frame = (
            f"场景开场（可以改写措辞，保留时间、地点与开场钩子里的信息）：{context.frame}\n" if context.frame else ""
        )
        close = f"场景收束（正文要落在这一拍）：{'；'.join(context.close)}\n" if context.close else ""
        brief_block = context.brief.prompt_block() if context.brief is not None else ""
        facts_block = (
            f"场景目标：{context.scene.goal}\n"
            f"阻碍：{context.scene.obstacle}\n"
            f"地点：{context.scene.location}（整个场景只发生在这里）\n"
            f"本地点可用物件：{'、'.join(context.location_props) or '无'}\n"
            f"本场景禁止出现的地点：{'、'.join(context.forbidden_locations) or '无'}\n"
            f"本场景禁止出现的物件：{'、'.join(context.forbidden_props) or '无'}\n"
            f"在场人物：{'、'.join(context.scene.participants) or '无'}\n"
            f"在场人物说话方式：{'；'.join(context.participant_voices) or '按场景自然表达'}\n"
            f"证据预算：本场景最多新出现 {context.evidence_budget} 条物证；其余细节必须回扣已经出现的证据，不要写成线索清单。\n"
            f"{revisit_line}"
            f"{brief_block}\n"
            f"主角随身携带：{'、'.join(facts.get('items', [])) or '无'}\n"
            f"主角当前状态：{'、'.join(facts.get('status_effects', [])) or '正常'}\n"
            f"{frame}{close}"
        )
        diagnosis_block = ""
        if diagnosis:
            lines = "\n".join(
                f"- {item.get('type', '')}（严重度 {item.get('severity', 0)}）：{item.get('evidence', '')}"
                for item in diagnosis[:4]
            )
            diagnosis_block = f"上一版诊断（必须修复）：\n{lines}\n"
        reader_block = ""
        if context.reader_notes:
            lines = "\n".join(f"- {item}" for item in context.reader_notes[:2])
            reader_block = f"上一章读者反馈（本章要回应）：\n{lines}\n"
        if polish:
            return (
                "你是小说编辑。下面的场景草稿已经确定事件顺序、结果与关键动作，请只做语言层面的提升。\n\n"
                f"风格：{style.description}\n"
                f"句式：长短交错，单句多在 15 到 {style.sentence.llm_max_length} 字；短句只用在停顿、判断或冲击上，不要连续三个短句。\n"
                f"叙述视角：第三人称，紧贴主角。\n"
                f"{imagery}{connector}"
                f"主角姓名：{context.protagonist}（全篇只用这一种写法，不要写同音字）\n"
                f"主角的表达习惯：{context.protagonist_profile or '按场景自然表达'}\n"
                f"{facts_block}{diagnosis_block}{reader_block}"
                f"参考句式（只模仿节奏与用词，不要照抄内容）：\n{samples}\n"
                f"近期已用短语（避免重复）：{recent}\n"
                f"{revision}\n"
                "提升要求：\n"
                "1. 保留草稿里的事件顺序、关键动作与结果，不新增人物、地点、道具或结果。\n"
                "2. 提升句式、感官细节、节奏与信息密度；删除重复与没有推进的句子。\n"
                "3. 场景设施只用「本地点可用物件」里列出的东西，不出现其他地点的设施。\n"
                "4. 输出 3 到 5 段，每段 4 到 6 句，本场景 400 到 700 字。\n"
                "5. 同一个物件在同一场景只写一次；每段最多一次以主角名字开头；同一人物的台词要有可辨认的句式差异。\n"
                "6. 回忆、闪前与转场都要写明时间；不要在同一时间线上插入没有时间标记的回忆。\n"
                "7. 不要解释、不要标题、不要列表、不要 markdown。\n"
                f"8. 全文只允许出现「{context.protagonist}」这个姓名写法，不要写同音字。\n\n"
                f"草稿：\n{context.draft}\n"
            )
        return (
            "你是小说编辑，不是动作记录员。下面是一个场景的事实边界，请写成一个有推进的叙事场景。\n\n"
            f"风格：{style.description}\n"
            f"句式：长短交错，单句多在 15 到 {style.sentence.llm_max_length} 字；短句只用在停顿、判断或冲击上，不要连续三个短句。\n"
            f"叙述视角：第三人称，紧贴主角。\n"
            f"{imagery}{connector}"
            f"主角姓名：{context.protagonist}（全篇只用这一种写法，不要写同音字）\n"
            f"主角的表达习惯：{context.protagonist_profile or '按场景自然表达'}\n"
            f"{facts_block}{diagnosis_block}{reader_block}"
            f"参考句式（只模仿节奏与用词，不要照抄内容）：\n{samples}\n"
            f"近期已用短语（避免重复）：{recent}\n"
            f"{revision}\n"
            "写法：\n"
            "1. 先确定这个场景的情绪与节奏，再动笔。\n"
            "2. 选 1 到 2 个关键动作详写，其余动作压缩成一句或融入环境；不要逐条复述。\n"
            "3. 用一个具体动作让场景目标前进一步；不要逐个检查物件，也不要把场景写成证据清单。\n"
            "4. 场景设施只用「本地点可用物件」里列出的东西；不要出现其他地点的设施，也不要把上一个场景的物件带进来。\n"
            "5. 物件的归属与位置以事实边界为准；改变位置要写出动作，不要前后矛盾。\n"
            "6. 不要引入事实边界之外的新证据；本场景的新物证必须服务于场景目标。\n"
            "7. 输出 3 到 5 段，每段 4 到 6 句，本场景 400 到 700 字。\n"
            "8. 同一个物件在同一场景只写一次；每段最多一次以主角名字开头；同一人物的台词要有可辨认的句式差异。\n"
            "9. 回忆、闪前与转场都要写明时间；不要在同一时间线上插入没有时间标记的回忆。\n"
            "10. 不要解释、不要标题、不要列表、不要 markdown。\n"
            f"11. 全文只允许出现「{context.protagonist}」这个姓名写法，不要写同音字。\n\n"
            "事实边界（可以合并、省略次要动作、调整叙述顺序；不能新增事实、不能改变结果）：\n"
            f"{actions}\n"
        )
