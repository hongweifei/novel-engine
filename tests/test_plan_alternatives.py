from __future__ import annotations

from novel_engine.agency.memory import PlanOutcome
from novel_engine.config.schemas import GoalPlanStepConfig
from novel_engine.orchestration.engine import Engine


def _configure(engine: Engine) -> tuple:
    goal = engine.bundle.characters["lin_mo"].goals[0]
    goal.plan_steps = [
        GoalPlanStepConfig(goal="查看现场", action="investigate", alternatives=["search_place"]),
    ]
    return goal


def test_planner_prefers_successful_alternative(engine: Engine) -> None:
    goal = _configure(engine)
    planner = engine._simulation._planner
    category = planner.category(goal.id, "lin_mo")
    engine._simulation._plan_memory.record(PlanOutcome(goal.id, ["search_place"], True, category=category, tick=0))
    plan = planner.plan("lin_mo", goal.id, 0)
    assert plan.steps[0].action_id == "search_place"


def test_planner_defaults_without_evidence(engine: Engine) -> None:
    goal = _configure(engine)
    plan = engine._simulation._planner.plan("lin_mo", goal.id, 0)
    assert plan.steps[0].action_id == "investigate"
