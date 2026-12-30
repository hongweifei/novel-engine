"""情绪曲线：章节基调、强度与描写密度修正。"""

from __future__ import annotations

import itertools
from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.config.schemas import EmotionCurveConfig, EmotionPointConfig
from novel_engine.core.blackboard import Blackboard
from novel_engine.tuning.schemas import TuningConfig


class EmotionSystem:
    def __init__(self, bundle: ConfigBundle, blackboard: Blackboard, tuning: TuningConfig | None = None) -> None:
        self._bundle = bundle
        self._curves = list(bundle.narrative.emotion_curves)
        self._blackboard = blackboard
        self._pacing = (tuning or TuningConfig()).pacing

    def get_emotion(self, chapter: int) -> dict[str, Any]:
        curve = self._select_curve()
        if curve is None:
            intensity = self._default_intensity()
            return {"emotion": self._emotion_label(intensity), "intensity": intensity, "source": "arc"}
        point = self._interpolate(curve, chapter)
        return {"emotion": point.emotion, "intensity": round(point.intensity, 3), "source": curve.id}

    def get_chapter_emotion(self, chapter: int) -> dict[str, Any]:
        if self.should_cooldown(chapter):
            return {"emotion": "空虚", "intensity": 0.4, "source": "cooldown"}
        return self.get_emotion(chapter)

    def get_intensity(self, chapter: int) -> float:
        return float(self.get_chapter_emotion(chapter)["intensity"])

    def get_modifier(self, chapter: int) -> float:
        intensity = self.get_intensity(chapter)
        pacing = self._pacing
        value = pacing.emotion_base - (intensity - 0.5) * pacing.emotion_scale
        return round(max(pacing.emotion_min, min(pacing.emotion_max, value)), 3)

    def should_cooldown(self, chapter: int) -> bool:
        history = list(self._blackboard.get("emotion_history", []) or [])
        recent = [item for item in history if int(item.get("chapter", 0) or 0) >= chapter - 3]
        if len(recent) < 3:
            return False
        return all(float(item.get("intensity", 0) or 0) > 0.7 for item in recent[-3:])

    def record(self, chapter: int, emotion: dict[str, Any]) -> None:
        history = list(self._blackboard.get("emotion_history", []) or [])
        history.append({"chapter": chapter, **emotion})
        self._blackboard.set("emotion_history", history[-20:])

    def _select_curve(self) -> EmotionCurveConfig | None:
        if not self._curves:
            return None
        arc = str(self._blackboard.get("current_arc", "") or "")
        for curve in self._curves:
            if curve.arc_id and curve.arc_id == arc:
                return curve
        return next((curve for curve in self._curves if not curve.arc_id), self._curves[0])

    @staticmethod
    def _interpolate(curve: EmotionCurveConfig, chapter: int) -> EmotionPointConfig:
        points = sorted(curve.points, key=lambda item: item.chapter)
        if not points:
            return EmotionPointConfig(chapter=chapter, emotion="", intensity=0.5)
        if chapter <= points[0].chapter:
            return points[0]
        if chapter >= points[-1].chapter:
            return points[-1]
        for left, right in itertools.pairwise(points):
            if left.chapter <= chapter <= right.chapter:
                ratio = (chapter - left.chapter) / max(1, right.chapter - left.chapter)
                emotion = left.emotion if ratio < 0.5 else right.emotion
                return EmotionPointConfig(
                    chapter=chapter,
                    emotion=emotion,
                    intensity=left.intensity + (right.intensity - left.intensity) * ratio,
                )
        return points[-1]

    def _default_intensity(self) -> float:
        phase = str(self._blackboard.get("narrative_phase", "setup") or "setup")
        arc_id = str(self._blackboard.get("current_arc", "") or "")
        arc = self._bundle.arcs.get(arc_id)
        if arc and phase in arc.phase_intensity:
            return float(arc.phase_intensity[phase])
        return 0.5

    @staticmethod
    def _emotion_label(intensity: float) -> str:
        if intensity >= 0.75:
            return "紧张"
        if intensity >= 0.5:
            return "压抑"
        return "平静"
