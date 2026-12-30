"""道具状态账本：记录每件道具的持有人、所在地与最后出现的场景。"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from novel_engine.core.blackboard import Blackboard
from novel_engine.core.models import Scene

POSSESSION_MARKERS = (
    "拿着",
    "握着",
    "掏出",
    "拔出",
    "举起",
    "放下",
    "收进",
    "收下",
    "递过",
    "交给",
    "塞进",
    "贴在",
    "压在",
    "揣在",
    "带在",
    "留在",
)


@dataclass
class PropState:
    name: str
    holder: str
    location: str
    state: str = ""
    scene_id: str = ""
    chapter: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PropState:
        return cls(
            name=str(data.get("name", "")),
            holder=str(data.get("holder", "")),
            location=str(data.get("location", "")),
            state=str(data.get("state", "")),
            scene_id=str(data.get("scene_id", "")),
            chapter=int(data.get("chapter", 0) or 0),
        )


@dataclass
class PropConflict:
    item: str
    message: str
    expected_holder: str
    expected_location: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class PropLedger:
    def __init__(
        self,
        blackboard: Blackboard,
        states: dict[str, PropState] | None = None,
        locations: set[str] | None = None,
    ) -> None:
        self._board = blackboard
        self._states: dict[str, PropState] = dict(states or {})
        self._locations = set(locations or [])

    @classmethod
    def from_characters(
        cls,
        blackboard: Blackboard,
        characters: dict[str, Any],
        locations: set[str] | None = None,
    ) -> PropLedger:
        stored = blackboard.get("props", {}) or {}
        states = {
            str(name): PropState.from_dict(data)
            for name, data in stored.items()
            if isinstance(data, dict)
        }
        ledger = cls(blackboard, states, locations)
        if not ledger._states:
            for character in characters.values():
                location = str(character.current.get("location", ""))
                for item in character.current.get("items", []) or []:
                    ledger._states[str(item)] = PropState(
                        name=str(item),
                        holder=character.id,
                        location=location,
                    )
            ledger.persist()
        return ledger

    def persist(self) -> None:
        self._board.set("props", {name: state.to_dict() for name, state in self._states.items()})

    def get(self, item: str) -> PropState | None:
        return self._states.get(item)

    def holder(self, item: str) -> str:
        state = self._states.get(item)
        return state.holder if state else ""

    def transfer(self, item: str, holder: str, location: str, scene_id: str, chapter: int) -> None:
        state = self._states.get(item)
        if state is None:
            state = PropState(name=item, holder=holder, location=location)
            self._states[item] = state
        state.holder = holder
        state.location = location
        state.scene_id = scene_id
        state.chapter = chapter
        self.persist()

    def move_with(self, holder: str, location: str, scene_id: str, chapter: int) -> None:
        for state in self._states.values():
            if state.holder == holder:
                state.location = location
                state.scene_id = scene_id
                state.chapter = chapter
        self.persist()

    def snapshot_items(self, holder: str) -> list[str]:
        return [name for name, state in self._states.items() if state.holder == holder]

    def snapshot(self) -> list[dict[str, Any]]:
        return [state.to_dict() for state in self._states.values()]

    def apply_text(self, text: str, scene: Scene, names: Any, protagonist: str) -> None:
        protagonist_name = names.name(protagonist)
        for sentence in text.replace("！", "。").replace("？", "。").split("。"):
            for item, state in list(self._states.items()):
                if item not in sentence:
                    continue
                transferred = False
                for name in names.all_names():
                    if name not in sentence or name == protagonist_name:
                        continue
                    if any(verb in sentence for verb in ("递给", "交给", "塞给", "递过", "推过", "收下")):
                        holder = names.id_of(name)
                        if holder and holder != state.holder:
                            self.transfer(item, holder, scene.location, scene.scene_id, scene.chapter)
                            transferred = True
                            break
                if transferred:
                    continue
                if (
                    protagonist_name
                    and protagonist_name in sentence
                    and any(word in sentence for word in ("收进怀里", "揣在怀里", "贴在胸口", "握在手里", "收下"))
                ):
                    self.transfer(item, protagonist, scene.location, scene.scene_id, scene.chapter)
                    continue
                if any(word in sentence for word in ("放在桌上", "留在原处", "摊在", "搁在")):
                    state.holder = ""
                    state.location = scene.location
                    state.scene_id = scene.scene_id
                    state.chapter = scene.chapter
                    self.persist()

    def prompt_lines(self) -> list[str]:
        return [
            f"{state.name}：持有人 {state.holder or '无'}，所在地 {state.location or '未知'}，状态 {state.state or '未变'}"
            for state in self._states.values()
        ]

    def check(self, text: str, scene: Scene, protagonist: str) -> list[PropConflict]:
        conflicts: list[PropConflict] = []
        masked = text
        for location in self._locations:
            if location and location in masked:
                masked = masked.replace(location, "#" * len(location))
        for state in self._states.values():
            if state.name not in masked:
                continue
            if not any(marker in masked for marker in POSSESSION_MARKERS):
                continue
            if state.holder == protagonist:
                continue
            if state.holder and state.holder in text:
                continue
            conflicts.append(
                PropConflict(
                    item=state.name,
                    message=f"{state.name}的持有人是 {state.holder or '未知'}，正文却写成了主角持有",
                    expected_holder=state.holder,
                    expected_location=state.location,
                )
            )
        return conflicts

