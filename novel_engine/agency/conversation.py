"""非玩家角色对白渲染：把关系、语气与话题写成一段短对话。"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass
from typing import Any

from novel_engine.agency.dialogue import DialogueProfiles
from novel_engine.expression.llm_renderer import request_text, require_structured

FRIENDLY = [
    "「{topic}，你看着办。」{name}把话放下。",
    "「{topic}。」{name}说完，先一步走动。",
]
HOSTILE = [
    "「{topic}。」{name}没有看对方。",
    "「{topic}，你自己清楚。」{name}把手按在腰侧。",
]
NEUTRAL = [
    "「{topic}？」{name}问了一句。",
    "「{topic}。」{name}停了停，没有再追。",
]


@dataclass
class NpcDialogue:
    speaker: str
    listener: str
    text: str
    action_id: str
    location: str
    tick: int

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class ConversationRenderer:
    def __init__(
        self,
        bundle: Any,
        blackboard: Any,
        profiles: DialogueProfiles,
        config: Any,
        client: Any,
        budget: Any,
        enabled: bool = True,
        memory: Any = None,
    ) -> None:
        require_structured(config)
        self._bundle = bundle
        self._board = blackboard
        self._profiles = profiles
        self._config = config
        self._client = client
        self._budget = budget
        self._enabled = enabled
        self._memory = memory
        self._llm_calls = 0
        self._template_fallbacks = 0

    def render(self, speaker: str, listener: str, action_id: str, location: str) -> NpcDialogue | None:
        if speaker not in self._bundle.characters or listener not in self._bundle.characters:
            return None
        strength = self._profiles.strength(speaker, listener)
        text = self._llm_line(speaker, listener, action_id, location, strength) if self._enabled else ""
        if text:
            self._llm_calls += 1
        else:
            text = self._template_line(speaker, listener, strength)
            if text:
                self._template_fallbacks += 1
        if not text:
            return None
        dialogue = NpcDialogue(
            speaker=speaker,
            listener=listener,
            text=text,
            action_id=action_id,
            location=location,
            tick=self._board.sim_tick(),
        )
        stored = self._board.get("npc_dialogues", []) or []
        self._board.set("npc_dialogues", (stored + [dialogue.to_dict()])[-100:])
        self._remember(speaker, listener, dialogue)
        return dialogue

    def _remember(self, speaker: str, listener: str, dialogue: NpcDialogue) -> None:
        if self._memory is None:
            return
        speaker_name = self._bundle.character(speaker).name
        listener_name = self._bundle.character(listener).name
        for owner, other in ((speaker, listener_name), (listener, speaker_name)):
            self._memory.add(
                owner,
                {
                    "type": "episodic",
                    "tick": dialogue.tick,
                    "location": dialogue.location,
                    "participants": [speaker, listener],
                    "content": f"与{other}谈过：{dialogue.text}",
                    "importance": 40,
                    "trigger": {"participants": [speaker, listener]},
                    "effects": {},
                    "decay": {"enabled": True},
                },
            )

    def _llm_line(
        self,
        speaker: str,
        listener: str,
        action_id: str,
        location: str,
        strength: float,
    ) -> str:
        model = self._config.get_model(task="dialogue")
        prompt = (
            "你是小说编辑。写一段两个角色之间的短对话，一到三句，符合人物语气与关系。\n"
            f"说话人：{self._bundle.character(speaker).name}\n"
            f"听话人：{self._bundle.character(listener).name}\n"
            f"关系强度：{strength:.0f}\n"
            f"地点：{location}\n"
            f"动作：{action_id}\n"
            "只输出对话正文，不要解释、不要标题。\n"
        )
        if self._budget is not None:
            try:
                self._budget.reserve("dialogue")
            except Exception:
                return ""
        started = time.perf_counter()
        try:
            text = request_text(self._client, model, prompt).strip()
            if self._budget is not None:
                self._budget.record(
                    "dialogue",
                    model=model.model,
                    ok=bool(text),
                    latency_ms=round((time.perf_counter() - started) * 1000),
                    error="" if text else "empty",
                )
            return text
        except Exception as exc:
            if self._budget is not None:
                self._budget.record(
                    "dialogue",
                    model=model.model,
                    ok=False,
                    latency_ms=round((time.perf_counter() - started) * 1000),
                    error=str(exc),
                )
            return ""

    def stats(self) -> dict[str, int]:
        return {
            "llm_calls": self._llm_calls,
            "template_fallbacks": self._template_fallbacks,
        }

    def reset(self) -> None:
        self._llm_calls = 0
        self._template_fallbacks = 0

    def _template_line(self, speaker: str, listener: str, strength: float) -> str:
        name = self._bundle.character(speaker).name
        target = self._bundle.character(listener).name
        topic = "这事" if strength >= 0 else "旧账"
        pool = FRIENDLY if strength >= 40 else (HOSTILE if strength <= -40 else NEUTRAL)
        return pool[int(self._board.sim_tick()) % len(pool)].format(name=name, topic=topic, target=target)
