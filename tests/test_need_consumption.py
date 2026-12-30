from __future__ import annotations

from novel_engine.config.schemas import NeedConfig
from novel_engine.orchestration.engine import Engine


def _configure(engine: Engine) -> None:
    engine.bundle.characters["lin_mo"].needs = [
        NeedConfig(id="need_food", value=50, consumes={"food": 1}, decay={"per_tick": 1})
    ]


def test_need_consumes_resource(engine: Engine) -> None:
    _configure(engine)
    engine.blackboard.set("characters.lin_mo.persistent.resources", {"food": 5})
    engine._needs.tick("lin_mo", 2)
    assert engine.blackboard.get("characters.lin_mo.persistent.resources")["food"] == 3


def test_resource_shortage_accelerates_need(engine: Engine) -> None:
    _configure(engine)
    engine.blackboard.set("characters.lin_mo.persistent.resources", {"food": 0})
    engine._needs.tick("lin_mo", 2)
    assert engine.blackboard.get("characters.lin_mo.needs.need_food.value") == 28
