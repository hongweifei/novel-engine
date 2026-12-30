"""时间跳跃：章节之间的省略、概述与蒙太奇。"""

from __future__ import annotations

from typing import Any

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.blackboard import Blackboard


class TimeSkipSystem:
    def __init__(
        self,
        bundle: ConfigBundle,
        blackboard: Blackboard,
        needs: Any = None,
        world: Any = None,
    ) -> None:
        self._bundle = bundle
        self._blackboard = blackboard
        self._needs = needs
        self._world = world
        self._simulation = None

    def set_simulation(self, simulation: Any) -> None:
        self._simulation = simulation

    def plan(self, from_chapter: int, to_chapter: int) -> dict[str, Any] | None:
        for skip in self._bundle.narrative.time_skips:
            if skip.from_chapter == from_chapter and skip.to_chapter == to_chapter:
                return skip.model_dump()
        return None

    @staticmethod
    def span_ticks(span: dict[str, Any]) -> int:
        return (
            int(span.get("ticks", 0) or 0)
            + int(span.get("days", 0) or 0) * 24
            + int(span.get("months", 0) or 0) * 30 * 24
            + int(span.get("years", 0) or 0) * 365 * 24
        )

    def sync_after_skip(self, span: dict[str, Any], blackboard: Blackboard) -> None:
        ticks = self.span_ticks(span)
        if ticks <= 0:
            return
        if self._simulation is not None:
            remaining = ticks
            chunk = int(getattr(self._bundle.world, "max_skip_ticks", 240) or 240)
            while remaining > 0:
                step = min(remaining, chunk)
                self._simulation.tick(step)
                remaining -= step
        else:
            self._world.tick(ticks)
        if self._needs is not None:
            for character_id in blackboard.character_ids():
                if character_id not in self._bundle.characters:
                    continue
                self._needs.tick(character_id, ticks)
        blackboard.set("time_skip", {"ticks": ticks, **span})

    def render(self, skip: dict[str, Any], blackboard: Blackboard) -> str:
        mode = str(skip.get("render", "summary"))
        if mode == "omit":
            return ""
        span_text = self._span_text(skip.get("span", {}))
        if mode == "montage":
            return f"……{span_text}。几段记忆先后亮起，又先后暗下去。"
        return f"……{span_text}之后。"

    @staticmethod
    def _span_text(span: dict[str, Any]) -> str:
        parts: list[str] = []
        for key, unit in (("years", "年"), ("months", "个月"), ("days", "天"), ("ticks", "刻")):
            value = int(span.get(key, 0) or 0)
            if value > 0:
                parts.append(f"{value} {unit}".replace(" ", ""))
        return "又".join(parts) if parts else "一段时间"
