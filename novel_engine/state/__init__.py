"""运行时状态层：道具账本、姓名登记与场景时钟。"""

from novel_engine.state.clock import SceneClock, SceneTime, TimeConflict
from novel_engine.state.names import NameConflict, NameRegistry
from novel_engine.state.props import PropConflict, PropLedger, PropState

__all__ = [
    "NameConflict",
    "NameRegistry",
    "PropConflict",
    "PropLedger",
    "PropState",
    "SceneClock",
    "SceneTime",
    "TimeConflict",
]
