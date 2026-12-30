"""命令行入口。"""

from __future__ import annotations

import argparse
import csv
import json
import os
from pathlib import Path

from novel_engine import __version__
from novel_engine.ai.config_generator import ConfigGenerator
from novel_engine.ai.readers import apply_reader_tolerance, load_profiles
from novel_engine.ai.style_analyzer import StyleAnalyzer
from novel_engine.config.repository import ConfigRepository
from novel_engine.market.feedback import write_feedback
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.project import ProjectStore
from novel_engine.review.calibration import FeedbackCalibrator, apply_adjustments
from novel_engine.tuning.calibration import run_study


def _project_root(value: str | None) -> Path:
    if value:
        return Path(value)
    if os.environ.get("NOVEL_PROJECT_DIR"):
        return Path(os.environ["NOVEL_PROJECT_DIR"])
    return Path.cwd() / "projects"


def _engine(args: argparse.Namespace) -> Engine:
    repository = ConfigRepository(Path(args.stacks) if getattr(args, "stacks", None) else None)
    store = ProjectStore(_project_root(getattr(args, "projects", None)))
    return Engine(repository, store)


def _default_stack(repository: ConfigRepository) -> str:
    stacks = repository.list_stacks()
    if not stacks:
        raise SystemExit("没有可用的配置堆叠")
    return str(stacks[0]["id"])


def command_tuning(args: argparse.Namespace) -> None:
    repository = ConfigRepository(Path(args.stacks) if getattr(args, "stacks", None) else None)
    print(repository.load_tuning().model_dump_json(indent=2, ensure_ascii=False))


def command_tune(args: argparse.Namespace) -> None:
    repository = ConfigRepository(Path(args.stacks) if getattr(args, "stacks", None) else None)
    stack = args.stack or _default_stack(repository)
    result = run_study(
        repository,
        stack,
        trials=args.trials,
        chapters=args.chapters,
        seed=args.seed,
        write=args.write,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


def command_feedback(args: argparse.Namespace) -> None:
    source = Path(args.input)
    if source.suffix.lower() == ".csv":
        with source.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
    else:
        payload = json.loads(source.read_text(encoding="utf-8"))
        rows = payload.get("rows", payload) if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise SystemExit("反馈文件必须是数组或 CSV")
    projects = Path(args.projects) if args.projects else _project_root(None)
    output = Path(args.output) if args.output else projects / "current" / "feedback.jsonl"
    count = write_feedback(output, rows)
    print(f"已写入 {count} 条市场反馈：{output}")
    if not getattr(args, "apply", False):
        return
    store = ProjectStore(projects)
    critiques = store.load()["critiques"] if store.exists else []
    report = FeedbackCalibrator(output).report(critiques)
    if not report.adjustments:
        print("没有可应用的校准建议")
        return
    repository = ConfigRepository()
    tuning = apply_adjustments(repository.load_tuning(), report.adjustments)
    repository.write_tuning(tuning)
    reader_path = repository.global_root / "readers.json"
    profiles = load_profiles(reader_path)
    if report.reader_bias > 8:
        apply_reader_tolerance(profiles, 1.1)
        repository.write_readers(profiles)
        print("已放宽读者画像的 tolerance")
    elif report.reader_bias < -8:
        apply_reader_tolerance(profiles, 0.9)
        repository.write_readers(profiles)
        print("已收紧读者画像的 tolerance")
    print(json.dumps(report.adjustments, ensure_ascii=False, indent=2))


def command_serve(args: argparse.Namespace) -> None:
    import uvicorn

    os.environ.setdefault("NOVEL_PROJECT_DIR", str(_project_root(args.projects)))
    if args.stacks:
        os.environ["NOVEL_STACKS_DIR"] = str(Path(args.stacks))
    uvicorn.run(
        "novel_engine.access.app:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
    )


def command_stacks(args: argparse.Namespace) -> None:
    engine = _engine(args)
    stacks = engine.repository.list_stacks()
    if not stacks:
        print("没有配置堆叠。使用 --stacks 指向配置目录，目录里每个 JSON 是一个堆叠。")
        return
    for item in stacks:
        print(f"{item['id']:<16} {item['name']}")
        print(f"  {item['tagline']}")
        print(f"  文风：{'、'.join(item['styles'])}")


def command_generate(args: argparse.Namespace) -> None:
    engine = _engine(args)
    stack = args.stack or _default_stack(engine.repository)
    engine.start(stack, style=args.style, new_book=args.new_book, title=args.title)
    chapters = engine.generate_batch(args.chapters)
    for chapter in chapters:
        print(f"\n第{chapter.number}章 {chapter.title}（{chapter.word_count}字，{chapter.phase}）")
        print(chapter.text)
    print(f"\n累计 {len(chapters)} 章，书稿保存在 {_project_root(args.projects)}")


def command_set_flag(args: argparse.Namespace) -> None:
    engine = _engine(args)
    engine.restore()
    engine.set_flag(args.key, args.value)
    print(f"flags.{args.key} = {args.value}")


def command_set_state(args: argparse.Namespace) -> None:
    engine = _engine(args)
    engine.restore()
    engine.set_character_state(args.character, args.attr, args.value)
    print(f"{args.character}.{args.attr} = {args.value}")


def command_set_goal(args: argparse.Namespace) -> None:
    engine = _engine(args)
    engine.restore()
    engine.set_goal_urgency(args.goal, args.urgency)
    print(f"{args.goal}.urgency = {args.urgency}")


def command_add_memory(args: argparse.Namespace) -> None:
    engine = _engine(args)
    engine.restore()
    entry = json.loads(args.entry)
    memory_id = engine.add_memory(args.character, entry)
    print(memory_id)


def command_set_phase(args: argparse.Namespace) -> None:
    engine = _engine(args)
    engine.restore()
    engine.set_phase(args.phase)
    print(f"narrative_phase = {args.phase}")


def command_reload(args: argparse.Namespace) -> None:
    engine = _engine(args)
    engine.restore()
    status = engine.reload_config()
    print(status["stack_name"])


def command_checkpoint(args: argparse.Namespace) -> None:
    engine = _engine(args)
    engine.restore()
    engine.save_checkpoint()
    print("checkpoint saved")


def command_export(args: argparse.Namespace) -> None:
    engine = _engine(args)
    engine.restore()
    content, filename = engine.export_content(args.format)
    path = _project_root(args.projects).parent / "outputs" / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    print(path)


def command_analyze_style(args: argparse.Namespace) -> None:
    text = Path(args.sample).read_text(encoding="utf-8")
    print(json.dumps(StyleAnalyzer().analyze(text), ensure_ascii=False, indent=2))


def command_ab(args: argparse.Namespace) -> None:
    engine = _engine(args)
    stack = args.stack or _default_stack(engine.repository)
    engine.start(stack, new_book=args.new_book)
    engine.set_ab_mode(True)
    chapter = engine.generate_chapter()
    if chapter is None:
        print("生成失败")
        return
    print(json.dumps(engine.compare_renders(chapter.number), ensure_ascii=False, indent=2))


def command_generate_config(args: argparse.Namespace) -> None:
    generated = ConfigGenerator().generate(args.description)
    repository = ConfigRepository(Path(args.stacks) if args.stacks else None)
    bundle = repository.write_stack(
        generated["stack_id"],
        args.name or generated["name"],
        generated["files"],
    )
    print(f"{bundle.stack_id}  {bundle.meta.name}")


def command_evaluate(args: argparse.Namespace) -> None:
    engine = _engine(args)
    engine.restore()
    chapters = engine.chapters
    if not chapters:
        print("没有章节")
        return
    chapter = (
        chapters[-1] if args.chapter is None else next((item for item in chapters if item.number == args.chapter), None)
    )
    if chapter is None:
        print("章节不存在")
        return
    record = engine.evaluate_chapter(chapter.number)
    print(json.dumps(record, ensure_ascii=False, indent=2))


def command_goal_learn(args: argparse.Namespace) -> None:
    from novel_engine.agency.categories import GoalCategoryLearner
    from novel_engine.config.repository import ConfigRepository

    repository = ConfigRepository(Path(args.stacks) if args.stacks else None)
    bundle = repository.load_stack(args.stack)
    learner = GoalCategoryLearner(bundle)
    updates = learner.learn()
    learner.apply(updates)
    path = repository.global_root / "world.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    by_id = {item["id"]: item for item in data.get("goal_categories", [])}
    for category in bundle.world.goal_categories:
        stored = by_id.get(category.id)
        if stored is None:
            continue
        for phrase in list(stored.get("keywords", {})):
            if phrase in category.keywords:
                stored["keywords"][phrase] = category.keywords[phrase]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"updated": len(updates), "path": str(path)}, ensure_ascii=False))


def command_genre(args: argparse.Namespace) -> None:
    from novel_engine.config.repository import ConfigRepository
    from novel_engine.config.validate import validate_bundle

    repository = ConfigRepository(Path(args.stacks) if args.stacks else None)
    bundle = repository.load_stack(args.stack)
    report = validate_bundle(bundle)
    print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="novel-engine", description="目标驱动型小说生成引擎")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    serve = sub.add_parser("serve", help="启动 Web 控制台与 API")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")
    serve.add_argument("--stacks", default=None)
    serve.add_argument("--projects", default=None)
    serve.set_defaults(func=command_serve)

    stacks = sub.add_parser("stacks", help="列出配置堆叠")
    stacks.add_argument("--stacks", default=None)
    stacks.add_argument("--projects", default=None)
    stacks.set_defaults(func=command_stacks)

    generate = sub.add_parser("generate", help="生成章节")
    generate.add_argument("--stack", default=None)
    generate.add_argument("--style", default=None)
    generate.add_argument("--chapters", type=int, default=1)
    generate.add_argument("--title", default=None)
    generate.add_argument("--new-book", action="store_true")
    generate.add_argument("--stacks", default=None)
    generate.add_argument("--projects", default=None)
    generate.set_defaults(func=command_generate)

    set_flag = sub.add_parser("set-flag", help="设置全局标志")
    set_flag.add_argument("key")
    set_flag.add_argument("value")
    set_flag.add_argument("--stacks", default=None)
    set_flag.add_argument("--projects", default=None)
    set_flag.set_defaults(func=command_set_flag)

    set_state = sub.add_parser("set-state", help="修改角色状态")
    set_state.add_argument("character")
    set_state.add_argument("attr")
    set_state.add_argument("value")
    set_state.add_argument("--stacks", default=None)
    set_state.add_argument("--projects", default=None)
    set_state.set_defaults(func=command_set_state)

    set_goal = sub.add_parser("set-goal", help="调整目标紧迫度")
    set_goal.add_argument("goal")
    set_goal.add_argument("urgency", type=float)
    set_goal.add_argument("--stacks", default=None)
    set_goal.add_argument("--projects", default=None)
    set_goal.set_defaults(func=command_set_goal)

    add_memory = sub.add_parser("add-memory", help="添加记忆")
    add_memory.add_argument("character")
    add_memory.add_argument("entry", help="JSON 字符串")
    add_memory.add_argument("--stacks", default=None)
    add_memory.add_argument("--projects", default=None)
    add_memory.set_defaults(func=command_add_memory)

    set_phase = sub.add_parser("set-phase", help="强制切换叙事阶段")
    set_phase.add_argument("phase")
    set_phase.add_argument("--stacks", default=None)
    set_phase.add_argument("--projects", default=None)
    set_phase.set_defaults(func=command_set_phase)

    reload = sub.add_parser("reload-config", help="热加载配置")
    reload.add_argument("--stacks", default=None)
    reload.add_argument("--projects", default=None)
    reload.set_defaults(func=command_reload)

    checkpoint = sub.add_parser("checkpoint", help="保存检查点")
    checkpoint.add_argument("--stacks", default=None)
    checkpoint.add_argument("--projects", default=None)
    checkpoint.set_defaults(func=command_checkpoint)

    export = sub.add_parser("export", help="导出当前书稿")
    export.add_argument("--format", choices=["md", "txt"], default="md")
    export.add_argument("--stacks", default=None)
    export.add_argument("--projects", default=None)
    export.set_defaults(func=command_export)

    analyze = sub.add_parser("ai-analyze-style", help="分析范文风格")
    analyze.add_argument("sample")
    analyze.set_defaults(func=command_analyze_style)

    ab = sub.add_parser("ai-ab", help="对比模板渲染与大模型渲染")
    ab.add_argument("--stack", default=None)
    ab.add_argument("--new-book", action="store_true")
    ab.add_argument("--stacks", default=None)
    ab.add_argument("--projects", default=None)
    ab.set_defaults(func=command_ab)

    generate_config = sub.add_parser("ai-gen-config", help="生成并写入配置堆叠")
    generate_config.add_argument("description")
    generate_config.add_argument("--name", default=None)
    generate_config.add_argument("--stacks", default=None)
    generate_config.set_defaults(func=command_generate_config)

    evaluate = sub.add_parser("ai-evaluate", help="评估章节")
    evaluate.add_argument("--chapter", type=int, default=None)
    evaluate.add_argument("--stacks", default=None)
    evaluate.add_argument("--projects", default=None)
    evaluate.set_defaults(func=command_evaluate)

    tuning = sub.add_parser("tuning", help="查看算法参数")
    tuning.add_argument("--stacks", default=None)
    tuning.set_defaults(func=command_tuning)

    tune = sub.add_parser("tune", help="用 Optuna 标定算法参数")
    tune.add_argument("--stack", default=None)
    tune.add_argument("--trials", type=int, default=5)
    tune.add_argument("--chapters", type=int, default=2)
    tune.add_argument("--seed", type=int, default=1)
    tune.add_argument("--write", action="store_true")
    tune.add_argument("--stacks", default=None)
    tune.set_defaults(func=command_tune)

    goal_learn = sub.add_parser("goal-learn", help="从显式类别标注学习关键词权重")
    goal_learn.add_argument("--stack", required=True)
    goal_learn.add_argument("--stacks", default=None)
    goal_learn.set_defaults(func=command_goal_learn)

    genre = sub.add_parser("genre", help="校验类型包")
    genre.add_argument("--stack", required=True)
    genre.add_argument("--stacks", default=None)
    genre.set_defaults(func=command_genre)

    feedback = sub.add_parser("feedback", help="导入平台市场反馈")
    feedback.add_argument("--input", required=True)
    feedback.add_argument("--output", default=None)
    feedback.add_argument("--projects", default=None)
    feedback.add_argument("--apply", action="store_true")
    feedback.set_defaults(func=command_feedback)
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
