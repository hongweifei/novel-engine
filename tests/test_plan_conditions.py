from __future__ import annotations

from novel_engine.config.schemas import GoalPlanStepConfig
from novel_engine.orchestration.engine import Engine


def _configure(engine: Engine) -> object:
    goal = engine.bundle.characters["lin_mo"].goals[0]
    goal.plan_steps = [
        GoalPlanStepConfig(
            goal="有许可才调查",
            action="investigate",
            when={"path": "flags.allow", "op": "==", "value": True},
        ),
        GoalPlanStepConfig(goal="总是查看", action="search_place"),
    ]
    return goal


def test_conditional_step_runs_when_condition_holds(engine: Engine) -> None:
    goal = _configure(engine)
    engine.blackboard.set_flag("allow", True)
    plan = engine._simulation._planner.plan("lin_mo", goal.id, 0)
    assert [step.action_id for step in plan.steps] == ["investigate", "search_place"]


def test_conditional_step_skipped_when_condition_fails(engine: Engine) -> None:
    goal = _configure(engine)
    engine.blackboard.set_flag("allow", False)
    plan = engine._simulation._planner.plan("lin_mo", goal.id, 0)
    assert [step.action_id for step in plan.steps] == ["search_place"]


def test_conditional_step_reads_scene(engine: Engine) -> None:
    goal = engine.bundle.characters["lin_mo"].goals[0]
    goal.plan_steps = [
        GoalPlanStepConfig(
            goal="现场有人才调查",
            action="investigate",
            when={"path": "scene.has_witness", "op": "==", "value": True},
        )
    ]
    plan = engine._simulation._planner.plan("lin_mo", goal.id, 0, {"has_witness": True})
    assert [step.action_id for step in plan.steps] == ["investigate"]
    empty = engine._simulation._planner.plan("lin_mo", goal.id, 0, {"has_witness": False})
    assert empty.steps == []
