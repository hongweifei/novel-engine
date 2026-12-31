"""感知系统：按视觉、听觉、嗅觉范围过滤世界事件。"""

from __future__ import annotations

from typing import Any

from novel_engine.core.listeners import ListenerScope
from novel_engine.world.occlusion import CoverProfile

BASE_SCENT_TYPES = (
    "blood",
    "medicine",
    "horse",
    "smoke",
    "incense",
    "rot",
    "rain",
    "fire",
)

AWARENESS = "world.awareness"
SHARING = "world.sharing"


def _key(observer: str, target: str) -> str:
    return f"{observer}>{target}"


DEFAULTS = {
    "sight_range": 1,
    "hearing_range": 2,
    "scent_range": 0,
    "night_penalty": 1,
    "cover_hide_above": 0.8,
    "search_ticks": 3,
    "share_ticks": 2,
    "body_height": 1.8,
    "body_width": 0.6,
    "medium_thresholds": {"sight": 0.2, "sound": 0.05, "scent": 0.01},
}


class PerceptionSystem:
    def __init__(self, bundle: Any, blackboard: Any, world_map: Any) -> None:
        self._bundle = bundle
        self._board = blackboard
        self._map = world_map
        self._config = dict(bundle.world.perception or {})
        self._listeners = ListenerScope()
        self._listeners.watch(blackboard, "config.revision", lambda _: self.reload())

    def close(self) -> None:
        self._listeners.close()

    def reload(self) -> None:
        """按当前配置重建感知参数。"""
        self._config = dict(self._bundle.world.perception or {})

    def ranges(self, character_id: str) -> dict[str, int]:
        phase = str(self._board.get("in_game_time.phase", "夜") or "夜")
        penalty = int(self._config.get("night_penalty", DEFAULTS["night_penalty"])) if phase == "夜" else 0
        character = self._bundle.character(character_id)
        trait = character.perception or {}
        sight = int(trait.get("sight_range", self._config.get("sight_range", DEFAULTS["sight_range"])))
        hearing = int(trait.get("hearing_range", self._config.get("hearing_range", DEFAULTS["hearing_range"])))
        scent = int(trait.get("scent_range", self._config.get("scent_range", DEFAULTS["scent_range"])))
        sight = max(0, sight - penalty)
        hearing = max(0, hearing - penalty)
        scent = max(0, scent)
        statuses = self._board.get(f"characters.{character_id}.current.status_effects", []) or []
        penalties = self._config.get("status_penalties", {})
        for status, penalty in penalties.items():
            if status in statuses:
                sight = max(0, sight - int(penalty))
                hearing = max(0, hearing - int(penalty))
        alertness = float(
            self._board.get(f"characters.{character_id}.current.alertness", self._bundle.world.alertness) or 0.0
        )
        weather = self._weather_media()
        sight = int(sight * alertness * weather["sight"])
        hearing = int(hearing * alertness * weather["sound"])
        scent = int(scent * alertness * weather["scent"])
        return {"sight": sight, "hearing": hearing, "scent": scent}

    def _weather_media(self) -> dict[str, float]:
        config = self._bundle.world.weather
        if not config.enabled:
            return {"sight": 1.0, "sound": 1.0, "scent": 1.0}
        state_id = str(self._board.get("weather.state", config.start) or config.start)
        for state in config.states:
            if state.id == state_id:
                return {"sight": state.sight, "sound": state.sound, "scent": state.scent}
        return {"sight": 1.0, "sound": 1.0, "scent": 1.0}

    def observe(self, character_id: str) -> list[dict[str, Any]]:
        events = self._board.get(f"characters.{character_id}.known.events", []) or []
        cursor = float(self._board.get(f"perception_cursor.{character_id}", 0.0) or 0.0)
        visible = [
            event
            for event in events
            if float(event.get("tick", 0) or 0) >= cursor and self._visible(character_id, event)
        ]
        self._board.set(f"perception_cursor.{character_id}", self._board.sim_tick())
        return visible

    def _visible(self, character_id: str, event: dict[str, Any]) -> bool:
        if event.get("visibility") == "private" and event.get("source") != character_id:
            return False
        event_location = str(event.get("location", ""))
        observer_location = self._board.location(character_id)
        distance = self._map.distance(event_location, observer_location)
        ranges = self.ranges(character_id)
        thresholds = self._thresholds()
        coverage = self.cover(character_id, str(event.get("source", "")))
        facing = str(self._board.get(f"characters.{character_id}.current.facing", "") or "")
        facing_enabled = bool(getattr(self._bundle.world, "facing_enabled", False))
        eye_height, target_eye_height, fov = self._sight_params(character_id)
        path = self._map.sight_signal(
            observer_location,
            event_location,
            self._sight_hops(),
            facing=facing,
            facing_enabled=facing_enabled,
            eye_height=eye_height,
            target_eye_height=target_eye_height,
            fov=fov,
        )
        if distance <= ranges["sight"] and path * (1.0 - coverage) >= thresholds["sight"]:
            return True
        loudness = float(event.get("loudness", 1.0) or 1.0)
        if (
            distance <= ranges["hearing"] * loudness
            and self._map.signal(event_location, observer_location, "sound") >= thresholds["sound"]
        ):
            return True
        if event.get("type") == "npc_dialogue":
            return False
        scent = str(event.get("scent", ""))
        if not scent or distance > ranges["scent"]:
            return False
        if self._map.signal(event_location, observer_location, "scent") < thresholds["scent"]:
            return False
        allowed = self.scent_types(character_id)
        return not allowed or scent in allowed

    def _thresholds(self) -> dict[str, float]:
        configured = dict(self._config.get("medium_thresholds", {}) or {})
        return {**DEFAULTS["medium_thresholds"], **configured}

    def cover_profile(self) -> CoverProfile:
        return self._map.cover_profile()

    def cover(self, observer: str, target: str) -> float:
        """观察者看到目标时，目标轮廓被遮蔽的比例。"""
        if not observer or not target or observer == target:
            return 0.0
        eye_height, target_eye_height, _ = self._sight_params(observer)
        return self._map.cover(observer, target, self.cover_profile(), eye_height, target_eye_height)

    def hide_above(self) -> float:
        """覆盖率超过该值时，敌对行动按不可见处理。"""
        return float(self._config.get("cover_hide_above", DEFAULTS["cover_hide_above"]))

    def search_ticks(self) -> float:
        """亲眼搜索得到的知悉能维持多少刻。"""
        return float(self._config.get("search_ticks", DEFAULTS["search_ticks"]))

    def share_ticks(self) -> float:
        """他人告知的知悉能维持多少刻，比亲眼搜索短。"""
        return float(self._config.get("share_ticks", DEFAULTS["share_ticks"]))

    def remember(self, observer: str, target: str, tick: float) -> None:
        """搜索到掩体后的目标，记下方位与时刻。"""
        if not observer or not target or observer == target:
            return
        awareness = dict(self._board.get(AWARENESS, {}) or {})
        awareness[_key(observer, target)] = float(tick)
        self._board.set(AWARENESS, awareness)

    def share(self, speaker: str, listener: str, tick: float) -> list[str]:
        """把说得出方位的目标告诉听者，返回共享成功的目标编号。"""
        if not speaker or not listener or speaker == listener:
            return []
        awareness = self._board.get(AWARENESS, {}) or {}
        sharing = dict(self._board.get(SHARING, {}) or {})
        told: list[str] = []
        for key, moment in awareness.items():
            owner, separator, target = key.partition(">")
            if not separator or owner != speaker or target == listener:
                continue
            if not self.aware(speaker, target):
                continue
            sharing[_key(listener, target)] = {"source": speaker, "tick": float(tick)}
            told.append(target)
        if told:
            self._board.set(SHARING, sharing)
        return sorted(told)

    def aware(self, observer: str, target: str) -> bool:
        """亲眼搜索或他人告知的知悉仍在有效期内时，即使看不见也能锁定。"""
        moment = self._tick(AWARENESS, observer, target)
        if moment is not None:
            return self._within(moment, self.search_ticks())
        entry = (self._board.get(SHARING, {}) or {}).get(_key(observer, target))
        if entry is None:
            return False
        return self._within(float(entry["tick"]), self.share_ticks())

    def forget(self, observer: str, target: str) -> None:
        for path in (AWARENESS, SHARING):
            items = dict(self._board.get(path, {}) or {})
            if items.pop(_key(observer, target), None) is not None:
                self._board.set(path, items)

    def _tick(self, path: str, observer: str, target: str) -> float | None:
        value = (self._board.get(path, {}) or {}).get(_key(observer, target))
        return None if value is None else float(value)

    def _within(self, moment: float, span: float) -> bool:
        return float(self._board.sim_tick()) - moment <= span

    def _sight_hops(self) -> int:
        return int(getattr(self._bundle.world, "sight_hops", 1) or 1)

    def _sight_params(self, character_id: str) -> tuple[float, float, float]:
        config = self._config
        world_eye = float(config.get("eye_height", 1.6) or 1.6)
        trait = self._bundle.character(character_id).perception or {}
        eye_height = float(trait.get("eye_height", world_eye) or world_eye)
        fov = float(config.get("fov", 360.0) or 360.0)
        return eye_height, world_eye, fov

    def scent_types(self, character_id: str) -> set[str]:
        trait = self._bundle.character(character_id).perception or {}
        return {str(item) for item in trait.get("scent_types", []) if item}

    def occlusion(self, character_id: str, target: str) -> dict[str, Any]:
        """目标方向上的遮挡报告。超出感知范围时不提供任何数值。"""
        observer = self._board.location(character_id)
        distance = self._map.distance(observer, target)
        ranges = self.ranges(character_id)
        report: dict[str, Any] = {
            "within": False,
            "distance": distance,
            "sight": 0.0,
            "sound": 0.0,
            "scent": 0.0,
            "coverage": 0.0,
            "blockers": [],
        }
        if distance <= 0 or distance > max(ranges["sight"], ranges["hearing"], ranges["scent"]):
            return report
        eye_height, target_eye_height, _ = self._sight_params(character_id)
        report["within"] = True
        report["sight"] = self._map.attenuation(observer, target, "sight", eye_height, target_eye_height)
        report["sound"] = self._map.attenuation(observer, target, "sound")
        report["scent"] = self._map.attenuation(observer, target, "scent")
        report["coverage"] = self.cover(character_id, target)
        report["blockers"] = list(self._map.blockers(observer, target, "sight", eye_height, target_eye_height))
        return report
