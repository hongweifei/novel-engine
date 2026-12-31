"""FastAPI 接入层。REST 负责指令与读取，WebSocket 负责实时事件。"""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from novel_engine import __version__
from novel_engine.access.schemas import (
    ABRequest,
    AssetRequest,
    ChapterEditRequest,
    CharacterStateRequest,
    ChoiceRequest,
    ConfigGenerateRequest,
    ConfigWriteRequest,
    ConfigWriteStackRequest,
    CritiqueRequest,
    FlagRequest,
    GenerateRequest,
    GoalUrgencyRequest,
    InteractiveRequest,
    InterveneRequest,
    LLMSettingsRequest,
    LLMTestRequest,
    MemoryRequest,
    ProjectTitleRequest,
    StartRequest,
    StyleAnalyzeRequest,
    StyleRequest,
)
from novel_engine.ai.config_generator import ConfigGenerator
from novel_engine.ai.style_analyzer import StyleAnalyzer
from novel_engine.config.env import key_source, read_key, write_key
from novel_engine.config.repository import ConfigRepository
from novel_engine.config.schemas import LLM_TASKS, MODALITIES, LLMConfig
from novel_engine.core.events import EventHub, utc_now
from novel_engine.core.models import Chapter
from novel_engine.errors import ConfigError, EngineStateError, NovelEngineError
from novel_engine.expression.llm_renderer import probe_model
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.project import ProjectStore
from novel_engine.tuning.log import TuningLogger
from novel_engine.tuning.schemas import TuningConfig

STATIC_DIR = Path(__file__).resolve().parent / "static"


def _default_project_root() -> Path:
    if os.environ.get("NOVEL_PROJECT_DIR"):
        return Path(os.environ["NOVEL_PROJECT_DIR"])
    return Path(__file__).resolve().parents[2] / "projects"


def _chapter_summary(chapter: Chapter) -> dict[str, Any]:
    return {
        "number": chapter.number,
        "title": chapter.title,
        "word_count": chapter.word_count,
        "phase": chapter.phase,
        "arc": chapter.arc,
        "intensity": chapter.intensity,
        "created_at": chapter.created_at,
        "summary": chapter.summary(120),
        "actions_count": len(chapter.actions),
        "memories": chapter.memories,
        "ship_ready": bool((chapter.market or {}).get("ship_ready")),
        "meets_floor": dict((chapter.market or {}).get("meets_floor") or {}),
        "images": len(chapter.images or []),
        "scenes": len(chapter.scenes or []),
    }


TASK_LABELS = {
    "scene": "场景正文",
    "polish": "语言提升",
    "dialogue": "对白",
    "diagnosis": "场景诊断",
    "readers": "虚拟读者",
    "editorial": "编辑评审",
    "repair": "章节重写",
    "visual": "配图辅助",
}


def _llm_view(config: LLMConfig) -> dict[str, Any]:
    models = []
    for model in config.models:
        entry = model.model_dump()
        entry["has_api_key"] = bool(read_key(model.api_key_env))
        entry["api_key_source"] = key_source(model.api_key_env)
        models.append(entry)
    return {
        "renderer": config.renderer,
        "prompting": config.prompting,
        "active_model": config.active_model,
        "providers": [provider.model_dump() for provider in config.providers],
        "models": models,
        "tasks": dict(config.tasks),
        "continuation": config.continuation.model_dump(),
        "task_options": [
            {"id": task, "label": TASK_LABELS.get(task, task), "model": config.tasks.get(task, "")}
            for task in LLM_TASKS
        ],
        "modalities": [{"id": key, "label": label} for key, label in MODALITIES],
        "cache": config.cache,
        "cache_dir": config.cache_dir,
        "structured_capable": config.structured_capable,
    }


class Runtime:
    def __init__(self, stacks_root: Path | None = None, project_root: Path | None = None) -> None:
        self.repository = ConfigRepository(stacks_root)
        self.store = ProjectStore(project_root or _default_project_root())
        self.hub = EventHub()
        self.engine = Engine(self.repository, self.store, emit=self.hub.publish)
        self._task: asyncio.Task | None = None
        self._task_lock = asyncio.Lock()

    def restore(self) -> None:
        self.engine.restore()

    def snapshot(self) -> dict[str, Any]:
        return {
            "status": self.engine.status(),
            "chapters": [_chapter_summary(chapter) for chapter in self.engine.chapters],
            "blackboard": self.engine.blackboard.snapshot() if self.engine.blackboard else None,
            "critiques": self.engine.critiques,
            "events": self.hub.recent(20),
        }

    async def start_generation(self, count: int) -> None:
        async with self._task_lock:
            if self._task is not None and not self._task.done():
                raise HTTPException(status_code=409, detail="已有生成任务正在运行")
            if self.engine.is_generating:
                raise HTTPException(status_code=409, detail="引擎正在生成")
            self._task = asyncio.create_task(self._run(count))
            self._task.add_done_callback(self._on_task_done)

    async def _run(self, count: int) -> None:
        if count <= 1:
            await asyncio.to_thread(self.engine.generate_chapter)
        else:
            await asyncio.to_thread(self.engine.generate_batch, count)

    def _on_task_done(self, task: asyncio.Task) -> None:
        if task.cancelled():
            return
        exception = task.exception()
        if exception is not None:
            self.hub.publish("engine.task_error", {"message": str(exception)})

    async def stop(self) -> None:
        self.engine.request_stop()

    async def shutdown(self) -> None:
        self.engine.request_stop()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=10)
            except Exception:
                self._task.cancel()
        self.engine.shutdown()


def create_app(runtime: Runtime | None = None) -> FastAPI:
    runtime = runtime or Runtime()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        runtime.restore()
        yield
        await runtime.shutdown()

    app = FastAPI(title="墨机 · 小说生成引擎", version=__version__, lifespan=lifespan)
    app.state.runtime = runtime
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(EngineStateError)
    async def engine_state_handler(_, exc: EngineStateError):
        return Response(content=str(exc), status_code=409)

    @app.exception_handler(ConfigError)
    async def config_handler(_, exc: ConfigError):
        return Response(content=str(exc), status_code=422)

    @app.exception_handler(NovelEngineError)
    async def engine_error_handler(_, exc: NovelEngineError):
        return Response(content=str(exc), status_code=400)

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        return {"status": "ok", "version": __version__}

    @app.get("/health")
    async def health_alias() -> dict[str, Any]:
        return {"status": "ok", "version": __version__}

    @app.get("/favicon.ico")
    async def favicon() -> FileResponse:
        return FileResponse(STATIC_DIR / "favicon.svg", media_type="image/svg+xml")

    @app.get("/api/status")
    async def status() -> dict[str, Any]:
        return runtime.engine.status()

    @app.get("/api/stacks")
    async def stacks() -> dict[str, Any]:
        return {"stacks": runtime.repository.list_stacks()}

    @app.get("/api/stacks/{stack_id}")
    async def stack_detail(stack_id: str) -> dict[str, Any]:
        bundle = runtime.repository.load_stack(stack_id)
        return {
            "id": bundle.stack_id,
            "name": bundle.meta.name,
            "meta": bundle.meta.model_dump(),
            "world": bundle.world.model_dump(),
            "characters": [character.model_dump() for character in bundle.characters.values()],
            "styles": list(bundle.styles.keys()),
            "arcs": [arc.model_dump() for arc in bundle.arcs.values()],
            "foreshadowing": [item.model_dump() for item in bundle.foreshadowing.values()],
        }

    @app.post("/api/engine/start")
    async def start(request: StartRequest) -> dict[str, Any]:
        if runtime.engine.is_generating:
            raise HTTPException(status_code=409, detail="引擎正在生成，不能切换书稿")
        return runtime.engine.start(
            request.stack_id,
            style=request.style,
            new_book=request.new_book,
            title=request.title,
        )

    @app.post("/api/engine/generate")
    async def generate(request: GenerateRequest) -> dict[str, Any]:
        await runtime.start_generation(request.count)
        return {"accepted": True, "count": request.count}

    @app.post("/api/engine/generate-sync")
    async def generate_sync() -> dict[str, Any]:
        chapter = await asyncio.to_thread(runtime.engine.generate_chapter)
        return {
            "chapter": chapter.to_dict() if chapter else None,
            "status": runtime.engine.status(),
        }

    @app.post("/api/engine/stop")
    async def stop() -> dict[str, Any]:
        await runtime.stop()
        return {"stopped": True}

    @app.post("/api/engine/intervene")
    async def intervene(request: InterveneRequest) -> dict[str, Any]:
        return runtime.engine.intervene(request.text)

    @app.post("/api/engine/interactive")
    async def interactive(request: InteractiveRequest) -> dict[str, Any]:
        return runtime.engine.set_interactive(request.enabled)

    @app.post("/api/engine/choice")
    async def choice(request: ChoiceRequest) -> dict[str, Any]:
        chapter = await asyncio.to_thread(runtime.engine.resolve_choice, request.action_id)
        return {
            "chapter": chapter.to_dict() if chapter else None,
            "status": runtime.engine.status(),
        }

    @app.post("/api/engine/style")
    async def style(request: StyleRequest) -> dict[str, Any]:
        runtime.engine.set_style(request.style)
        return runtime.engine.status()

    @app.post("/api/engine/reload")
    async def reload_config() -> dict[str, Any]:
        return runtime.engine.reload_config()

    @app.post("/api/engine/checkpoint")
    async def checkpoint() -> dict[str, Any]:
        runtime.engine.save_checkpoint()
        return {"saved": True}

    @app.get("/api/blackboard")
    async def blackboard() -> dict[str, Any]:
        board = runtime.engine.blackboard
        return board.snapshot() if board else {}

    @app.patch("/api/blackboard/flag")
    async def set_flag(request: FlagRequest) -> dict[str, Any]:
        runtime.engine.set_flag(request.key, request.value)
        return {"ok": True}

    @app.patch("/api/blackboard/character")
    async def set_character_state(request: CharacterStateRequest) -> dict[str, Any]:
        runtime.engine.set_character_state(request.character_id, request.attr, request.value)
        return {"ok": True}

    @app.patch("/api/blackboard/goal")
    async def set_goal_urgency(request: GoalUrgencyRequest) -> dict[str, Any]:
        runtime.engine.set_goal_urgency(request.goal_id, request.urgency)
        return {"ok": True}

    @app.post("/api/memory")
    async def add_memory(request: MemoryRequest) -> dict[str, Any]:
        memory_id = runtime.engine.add_memory(request.character_id, request.entry)
        return {"memory_id": memory_id}

    @app.get("/api/stats/llm")
    async def llm_stats() -> dict[str, Any]:
        return runtime.engine.status()["review"]["llm_stats"]

    @app.get("/api/chapters")
    async def chapters() -> dict[str, Any]:
        return {"chapters": [_chapter_summary(chapter) for chapter in runtime.engine.chapters]}

    @app.get("/api/chapters/{number}/report")
    async def chapter_report(number: int) -> dict[str, Any]:
        report = runtime.engine.store.load_report(number)
        if report is None:
            raise HTTPException(status_code=404, detail="章节报告不存在")
        return report

    @app.get("/api/chapters/{number}")
    async def chapter(number: int) -> dict[str, Any]:
        for item in runtime.engine.chapters:
            if item.number == number:
                return item.to_dict()
        raise HTTPException(status_code=404, detail="章节不存在")

    @app.put("/api/chapters/{number}")
    async def edit_chapter(number: int, request: ChapterEditRequest) -> dict[str, Any]:
        chapter = runtime.engine.update_chapter(number, request.text)
        return chapter.to_dict()

    @app.get("/api/critiques")
    async def critiques() -> dict[str, Any]:
        return {"critiques": runtime.engine.critiques}

    @app.post("/api/critiques")
    async def critique(request: CritiqueRequest) -> dict[str, Any]:
        if request.chapter_number is not None:
            return runtime.engine.evaluate_chapter(request.chapter_number)
        return runtime.engine.evaluate_latest()

    @app.patch("/api/project")
    async def rename_project(request: ProjectTitleRequest) -> dict[str, Any]:
        return runtime.engine.rename_project(request.title)

    @app.get("/api/export")
    async def export(format: str = "md") -> Response:
        if format not in {"md", "txt"}:
            raise HTTPException(status_code=422, detail="导出格式只支持 md 或 txt")
        content, filename = runtime.engine.export_content(format)
        media_type = "text/markdown; charset=utf-8" if format == "md" else "text/plain; charset=utf-8"
        return Response(
            content=content,
            media_type=media_type,
            headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
        )

    @app.get("/api/config/files")
    async def config_files(stack_id: str) -> dict[str, Any]:
        return {"stack_id": stack_id, "files": runtime.repository.files(stack_id)}

    @app.get("/api/config/file")
    async def config_file(stack_id: str, path: str) -> dict[str, Any]:
        return {
            "stack_id": stack_id,
            "path": path,
            "content": runtime.repository.read_file(stack_id, path),
        }

    @app.put("/api/config/file")
    async def write_config_file(request: ConfigWriteRequest) -> dict[str, Any]:
        if runtime.engine.is_generating:
            raise HTTPException(status_code=409, detail="生成过程中不能修改配置")
        runtime.repository.write_file(request.stack_id, request.path, request.content)
        if runtime.engine.bundle and runtime.engine.bundle.stack_id == request.stack_id:
            runtime.engine.reload_config()
        return {"ok": True, "status": runtime.engine.status()}

    @app.get("/api/ai/status")
    async def ai_status() -> dict[str, Any]:
        config = runtime.repository.load_llm()
        return {
            "evaluator": "本地规则评估器",
            "style_analyzer": "本地规则分析器",
            "renderer": config.renderer,
            "model": config.get_model().model if config.renderer == "llm" else "",
        }

    @app.post("/api/ai/analyze-style")
    async def analyze_style(request: StyleAnalyzeRequest) -> dict[str, Any]:
        return StyleAnalyzer().analyze(request.sample_text)

    @app.post("/api/ai/generate-config")
    async def generate_config(request: ConfigGenerateRequest) -> dict[str, Any]:
        return ConfigGenerator().generate(request.description)

    @app.post("/api/ai/write-config")
    async def write_config(request: ConfigWriteStackRequest) -> dict[str, Any]:
        if runtime.engine.is_generating:
            raise HTTPException(status_code=409, detail="生成过程中不能写入配置堆叠")
        generated = ConfigGenerator().generate(request.description)
        bundle = runtime.repository.write_stack(
            generated["stack_id"],
            request.name or generated["name"],
            generated["files"],
        )
        return {
            "stack_id": bundle.stack_id,
            "name": bundle.meta.name,
            "stacks": runtime.repository.list_stacks(),
        }

    @app.post("/api/ai/ab")
    async def ab(request: ABRequest) -> dict[str, Any]:
        if request.stack_id:
            runtime.engine.start(request.stack_id, new_book=True)
        runtime.engine.set_ab_mode(True)
        chapter = await asyncio.to_thread(runtime.engine.generate_chapter)
        if chapter is None:
            raise HTTPException(status_code=409, detail="生成失败")
        return runtime.engine.compare_renders(request.chapter_number or chapter.number)

    @app.get("/api/tuning")
    async def tuning() -> dict[str, Any]:
        return runtime.repository.load_tuning().model_dump()

    @app.get("/api/tuning/default")
    async def default_tuning() -> dict[str, Any]:
        return TuningConfig().model_dump()

    @app.put("/api/tuning")
    async def save_tuning(tuning: TuningConfig) -> dict[str, Any]:
        if runtime.engine.is_generating:
            raise HTTPException(status_code=409, detail="生成过程中不能修改算法参数")
        runtime.repository.write_tuning(tuning)
        if runtime.engine.bundle is not None:
            runtime.engine.set_tuning(tuning)
        return tuning.model_dump()

    @app.get("/api/tuning/log")
    async def tuning_log(limit: int = 50) -> dict[str, Any]:
        logger = TuningLogger(runtime.store.tuning_log_path)
        return {"records": logger.recent(limit)}

    @app.get("/api/assets")
    async def assets(
        task: str = "",
        chapter: int | None = None,
        scene_id: str = "",
    ) -> dict[str, Any]:
        return {"assets": runtime.engine.assets(task, chapter, scene_id)}

    @app.post("/api/assets/generate")
    async def generate_asset(request: AssetRequest) -> dict[str, Any]:
        if runtime.engine.is_generating:
            raise HTTPException(status_code=409, detail="生成过程中不能生成配图")
        return await asyncio.to_thread(
            runtime.engine.generate_asset,
            request.task,
            request.chapter,
            request.scene_id,
            request.provider,
            request.prompt,
        )

    @app.post("/api/chapters/{number}/illustrate")
    async def illustrate_chapter(number: int) -> dict[str, Any]:
        if runtime.engine.is_generating:
            raise HTTPException(status_code=409, detail="生成过程中不能插入插图")
        return await asyncio.to_thread(runtime.engine.illustrate, number)

    @app.get("/api/assets/{asset_id}")
    async def asset_file(asset_id: str) -> FileResponse:
        path = runtime.engine.asset_path(asset_id)
        if path is None:
            raise HTTPException(status_code=404, detail="配图不存在")
        return FileResponse(path)

    @app.get("/api/llm/config")
    async def llm_config() -> dict[str, Any]:
        return _llm_view(runtime.repository.load_llm())

    @app.put("/api/llm/config")
    async def save_llm_config(request: LLMSettingsRequest) -> dict[str, Any]:
        if runtime.engine.is_generating:
            raise HTTPException(status_code=409, detail="生成过程中不能修改模型配置")
        config = request.config()
        updates = {
            config.get_model(model_id).api_key_env: key for model_id, key in request.secrets.items() if key.strip()
        }
        for name, key in updates.items():
            write_key(name, key)
        runtime.repository.write_llm(config)
        if runtime.engine.bundle is not None:
            runtime.engine.reload_config()
        return _llm_view(runtime.repository.load_llm())

    @app.post("/api/llm/test")
    async def test_llm(request: LLMTestRequest) -> dict[str, Any]:
        return await asyncio.to_thread(probe_model, request.model, request.api_key)

    @app.websocket("/ws")
    async def websocket(websocket: WebSocket) -> None:
        await websocket.accept()
        await websocket.send_json({"type": "snapshot", "at": utc_now(), "data": runtime.snapshot()})
        try:
            async for event in runtime.hub.subscribe():
                await websocket.send_json(event)
        except WebSocketDisconnect:
            return

    app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
    return app


app = create_app()
