"""叙事结构公开接口。"""

from novel_engine.narrative.arcs import (
    ArcManager,
    ConvergenceManager,
    ForeshadowingRegistry,
)
from novel_engine.narrative.emotion import EmotionSystem
from novel_engine.narrative.instances import InstanceSystem
from novel_engine.narrative.intent import AuthorialIntentSystem
from novel_engine.narrative.phases import PhaseMachine
from novel_engine.narrative.scenes import SceneLayer
from novel_engine.narrative.skips import TimeSkipSystem
from novel_engine.narrative.structure import NarrativeStructure
from novel_engine.narrative.traps import NarrativeTrapSystem, TrapResult

__all__ = [
    "ArcManager",
    "AuthorialIntentSystem",
    "ConvergenceManager",
    "EmotionSystem",
    "ForeshadowingRegistry",
    "InstanceSystem",
    "NarrativeStructure",
    "NarrativeTrapSystem",
    "PhaseMachine",
    "SceneLayer",
    "TimeSkipSystem",
    "TrapResult",
]
