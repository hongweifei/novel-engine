from __future__ import annotations

from novel_engine.config.schemas import GoalPlanStepConfig
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.phases import SimulationReport
from novel_engine.orchestration.resolver import PlannedTurn


def _configure(engine: Engine, character_id: str = "heijiake"):
    goal = next(goal for goal in engine.bundle.characters[character_id].goals)
    goal.plan_steps = [
        GoalPlanStepConfig(goal="调查", action="investigate"),
        GoalPlanStepConfig(goal="搜查", action="search_place"),
    ]
    return goal


def test_report_has_replanned_field() -> None:
    assert SimulationReport().replanned == 0


def test_planner_excludes_action(engine: Engine) -> None:
    goal = _configure(engine, "lin_mo")
    plan = engine._simulation._planner.plan("lin_mo", goal.id, 0, exclude={"investigate"})
    assert [step.action_id for step in plan.steps] == ["search_place"]


def test_replan_picks_alternative(engine: Engine) -> None:
    simulation = engine._simulation
    goal = _configure(engine)
    plan = simulation._planner.plan("heijiake", goal.id, 0)
    action = simulation._plan_executor.next_action("heijiake", plan, None)
    turn = PlannedTurn(
        character_id="heijiake",
        priority=1,
        action=action,
        plan=plan,
        arbitration=engine._goals.arbitrate("heijiake"),
        scene={},
        interrupted=True,
        reason="目标已被占用",
    )
    assert simulation._replan_npc(turn)
    assert turn.action.action_id == "search_place"
    assert simulation._replanned == 1


def test_replan_without_alternative_fails(engine: Engine) -> None:
    simulation = engine._simulation
    goal = engine.bundle.characters["heijiake"].goals[0]
    goal.plan_steps = [GoalPlanStepConfig(goal="调查", action="investigate")]
    plan = simulation._planner.plan("heijiake", goal.id, 0)
    action = simulation._plan_executor.next_action("heijiake", plan, None)
    turn = PlannedTurn(
        character_id="heijiake",
        priority=1,
        action=action,
        plan=plan,
        arbitration=engine._goals.arbitrate("heijiake"),
        scene={},
        interrupted=True,
        reason="目标已被占用",
    )
    assert not simulation._replan_npc(turn)
    assert simulation._replanned == 0
