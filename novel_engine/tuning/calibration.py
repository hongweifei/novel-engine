"""离线标定：用 Optuna 搜索 tuning 参数，目标为章节质量分均值。"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import optuna

from novel_engine.config.repository import ConfigRepository
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.project import ProjectStore
from novel_engine.tuning.schemas import TuningConfig

TUNING_SPACE: tuple[tuple[str, float, float, str], ...] = (
    ("action.repeat_penalty", 0.1, 0.6, "float"),
    ("action.need_boost", 1.0, 2.0, "float"),
    ("action.critical_boost", 1.0, 1.5, "float"),
    ("action.chapter_soft_limit", 2, 8, "int"),
    ("action.chapter_hard_limit", 4, 12, "int"),
    ("action.category_soft_limit", 5, 15, "int"),
    ("action.category_hard_limit", 8, 20, "int"),
    ("evaluation.tension_base", 20.0, 60.0, "float"),
    ("evaluation.coherence_repetition", 80.0, 250.0, "float"),
    ("evaluation.variety_unique", 30.0, 100.0, "float"),
    ("evaluation.variety_template_reuse", 5.0, 40.0, "float"),
    ("scene.goal_change_actions", 3, 10, "int"),
    ("scene.threshold", 0.5, 2.0, "float"),
    ("novelty.penalty", 0.0, 0.8, "float"),
    ("novelty.window", 8, 48, "int"),
    ("llm.retry_threshold", 0.1, 0.4, "float"),
    ("pacing.emotion_scale", 0.2, 1.2, "float"),
    ("memory.cooldown_base", 4, 20, "int"),
    ("dialogue.pause_chance", 0.2, 0.7, "float"),
)


def apply_trial(base: TuningConfig, trial: optuna.Trial) -> TuningConfig:
    candidate = base.model_copy(deep=True)
    for path, low, high, kind in TUNING_SPACE:
        value = (
            trial.suggest_int(path, int(low), int(high))
            if kind == "int"
            else trial.suggest_float(path, low, high)
        )
        _set(candidate, path, value)
    return candidate


def evaluate_config(repository: ConfigRepository, stack: str, tuning: TuningConfig, chapters: int) -> float:
    scores: list[float] = []
    for _ in range(chapters):
        with tempfile.TemporaryDirectory() as name:
            store = ProjectStore(Path(name) / "projects")
            engine = Engine(repository, store, tuning=tuning)
            engine.start(stack, new_book=True)
            chapter = engine.generate_chapter()
            if chapter is None or engine.last_objective is None:
                continue
            scores.append(engine.last_objective.composite)
    return sum(scores) / len(scores) if scores else 0.0


def run_study(
    repository: ConfigRepository,
    stack: str,
    trials: int = 5,
    chapters: int = 2,
    seed: int = 1,
    write: bool = False,
) -> dict[str, Any]:
    base = repository.load_tuning()
    baseline = evaluate_config(repository, stack, base, chapters)

    def objective(trial: optuna.Trial) -> float:
        candidate = apply_trial(base, trial)
        return evaluate_config(repository, stack, candidate, chapters)

    optuna.logging.set_verbosity(optuna.logging.ERROR)
    sampler = optuna.samplers.TPESampler(seed=seed)
    study = optuna.create_study(direction="maximize", sampler=sampler)
    study.optimize(objective, n_trials=trials)
    best = base.model_copy(deep=True)
    for path, value in study.best_params.items():
        _set(best, path, value)
    if write:
        repository.write_tuning(best)
    return {
        "baseline": round(baseline, 2),
        "best_score": round(study.best_value, 2),
        "best_params": study.best_params,
        "trials": len(study.trials),
        "tuning": best.model_dump() if write else None,
    }


def _set(model: TuningConfig, path: str, value: Any) -> None:
    parts = path.split(".")
    target: Any = model
    for part in parts[:-1]:
        target = getattr(target, part)
    setattr(target, parts[-1], value)
