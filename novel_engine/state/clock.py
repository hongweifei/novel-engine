"""场景时钟：把世界时间映射为场景时段，并校验正文里的时间词。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from novel_engine.world.time import WorldTime

TIME_WORDS: dict[str, tuple[str, ...]] = {
    "早": ("清晨", "早晨", "早上", "晨光", "天亮", "黎明", "拂晓", "日出", "破晓"),
    "昼": ("上午", "中午", "正午", "午后", "下午", "日光", "日头", "日影", "日暮"),
    "晚": ("黄昏", "傍晚", "夕阳", "落日", "暮色", "入夜", "掌灯"),
    "夜": ("夜里", "夜晚", "深夜", "凌晨", "半夜", "月色", "月光", "更鼓", "更声", "灯火", "夜半", "夜"),
}


@dataclass
class SceneTime:
    day: int
    phase: str
    period: str
    hour: int
    tick: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TimeConflict:
    token: str
    expected: str
    found: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class SceneClock:
    def __init__(self, world_time: WorldTime) -> None:
        self._world_time = world_time

    def now(self) -> SceneTime:
        return self.at(self._world_time.tick)

    def at(self, tick: int) -> SceneTime:
        value = self._world_time.to_game_time_at(tick)
        return SceneTime(
            day=int(value["day"]),
            phase=str(value["phase"]),
            period=str(value["period"]),
            hour=int(value["hour"]),
            tick=int(value["tick"]),
        )

    def marker(self, scene_time: SceneTime, location: str) -> str:
        return f"{scene_time.phase}，{location}。"

    def validate(self, text: str, scene_time: SceneTime) -> list[TimeConflict]:
        counts: dict[str, int] = {}
        tokens: dict[str, str] = {}
        for phase, words in TIME_WORDS.items():
            for word in words:
                count = text.count(word)
                if count:
                    counts[phase] = counts.get(phase, 0) + count
                    tokens[word] = phase
        if not counts:
            return []
        dominant = max(counts, key=counts.get)
        if dominant == scene_time.phase:
            return []
        conflicts: list[TimeConflict] = []
        for word, phase in tokens.items():
            if phase == scene_time.phase:
                continue
            position = text.find(word)
            if position != -1:
                conflicts.append(TimeConflict(word, scene_time.phase, phase))
        return conflicts[:4]
