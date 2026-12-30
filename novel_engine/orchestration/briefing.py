"""场景简报装配：把时钟、道具、关系、认知与旁听汇总成交给渲染器的提示。"""

from __future__ import annotations

from novel_engine.core.blackboard import Blackboard
from novel_engine.core.models import Scene
from novel_engine.expression.brief import SceneBrief, build_brief
from novel_engine.narrative.outline import Beat, ChapterOutline
from novel_engine.orchestration.context import EngineContext
from novel_engine.world.layer import WorldLayer


class BriefingBuilder:
    def __init__(
        self,
        context: EngineContext,
        world: WorldLayer,
        world_start_tick: int = 0,
    ) -> None:
        self._context = context
        self._bundle = context.bundle
        self._board: Blackboard = context.blackboard
        self._world = world
        self.world_start_tick = world_start_tick

    def build(
        self,
        scene: Scene,
        beat: Beat | None,
        outline: ChapterOutline | None,
        recent_phrases: list[str],
    ) -> SceneBrief:
        return build_brief(
            scene,
            beat,
            self._context.props.prompt_lines(),
            self._context.names.all_names(),
            recent_phrases[-1] if recent_phrases else "",
            [item.goal for item in outline.beats if not item.completed] if outline else [],
            self._world_events(scene.protagonist),
            [
                voice.prompt_line()
                for voice in self._context.relations_voice.profiles(scene.protagonist, scene.participants)
            ],
            self.cognition_lines(scene.protagonist),
            self._overheard(scene),
            str(self._board.get("emotion", "") or ""),
            self._time_marker(scene),
        )

    def _overheard(self, scene: Scene) -> list[str]:
        dialogues = self._board.get("npc_dialogues", []) or []
        return [
            str(item.get("text", ""))
            for item in dialogues
            if item.get("location") == scene.location
            and int(item.get("tick", 0) or 0) >= self.world_start_tick
            and item.get("text")
        ][-2:]

    def _time_marker(self, scene: Scene) -> str:
        marker = self._context.clock.marker(self._context.clock.now(), scene.location)
        weather = self._world.weather
        if not weather.enabled():
            return marker
        return f"{marker}，{weather.label()}"

    def cognition_lines(self, protagonist: str) -> list[str]:
        config = self._bundle.world.brief
        if not config.enabled:
            return []
        if self._context.simulation is not None:
            self._context.simulation.absorb_rumors(protagonist)
        lines: list[str] = []
        if config.include_factions:
            lines.extend(self._world.factions.prompt_lines(protagonist))
            controller = self._world.factions.controller(self._board.location(protagonist))
            if controller:
                lines.append(f"此地控制：{self._world.factions.name(controller)}")
        if config.include_resources:
            for resource_id, value in sorted(self._world.resources.stored(protagonist).items()):
                resource = self._world.resources.config(resource_id)
                if resource is not None:
                    lines.append(f"资源 {resource.label or resource_id}：{value:.0f}")
        beliefs = self._context.beliefs
        if config.include_beliefs and beliefs is not None:
            for belief in beliefs.all(protagonist)[: config.max_items]:
                if belief.subject.startswith("rumor:"):
                    lines.append(f"传闻：{belief.value}（可信 {belief.confidence:.2f}）")
                else:
                    lines.append(f"{belief.subject} = {belief.value}（置信 {belief.confidence:.2f}）")
        intents = self._context.intents
        if config.include_intents and intents is not None:
            for intent in intents.snapshot(protagonist)[: config.max_items]:
                lines.append(f"怀疑 {self._board.name(intent.actor)}：{intent.label}（{intent.confidence:.2f}）")
            for line in self._intent_suspicions(protagonist, config.max_items):
                lines.append(line)
        return lines[: config.max_items * 4]

    def _intent_suspicions(self, protagonist: str, limit: int) -> list[str]:
        intents = self._context.intents
        if intents is None:
            return []
        threshold = float(self._bundle.world.deception.threshold)
        result: list[str] = []
        for actor in self._bundle.characters:
            value = intents.suspicion(protagonist, actor)
            if value >= threshold:
                result.append(f"怀疑 {self._board.name(actor)} 在伪装（{value:.2f}）")
        return result[:limit]

    def _world_events(self, protagonist: str) -> list[str]:
        events = self._context.perception.observe(protagonist)
        return [
            str(item.get("content", ""))
            for item in events
            if int(item.get("tick", 0) or 0) >= self.world_start_tick
            and item.get("content")
            and item.get("source") != protagonist
        ][-3:]
