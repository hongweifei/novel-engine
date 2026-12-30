"""编排条件上下文：把引擎持有的系统装进条件求值需要的对象。"""

from __future__ import annotations

from novel_engine.core.conditions import ConditionContext
from novel_engine.orchestration.context import EngineContext


def build_condition_context(context: EngineContext, protagonist: str) -> ConditionContext:
    return ConditionContext(
        blackboard=context.blackboard,
        character_id=protagonist,
        scene=context.blackboard.scene(),
        power_system=context.power,
        narrative=context.narrative,
        goals=context.goals,
        needs=context.needs,
        memory=context.memory,
    )
