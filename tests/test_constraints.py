from __future__ import annotations

from pathlib import Path

from novel_engine.config.repository import ConfigRepository
from novel_engine.core.models import Scene
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.project import ProjectStore


def _engine(tmp_path: Path) -> Engine:
    engine = Engine(ConfigRepository(), ProjectStore(tmp_path / "constraints"))
    engine.start("noir", new_book=True)
    return engine


def _scene(location: str = "第三码头") -> Scene:
    return Scene(
        scene_id="scene_1_1",
        chapter=1,
        protagonist="lin_mo",
        goal="确认目标",
        obstacle="视线受阻",
        location=location,
        participants=["lin_mo"],
    )


def test_time_repair_replaces_conflict(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    text, repairs = engine._constraints.repair("午后的日光斜过屋脊。", _scene(), [])
    assert "午后" not in text
    assert any(item.startswith("time:") for item in repairs)


def test_location_repair_protects_item_names(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    text, repairs = engine._constraints.repair("林墨在醉生酒馆接过一张收据。", _scene("老周修车铺"), [])
    assert "醉生酒馆" not in text
    assert "一张收据" in text
    assert any(item.startswith("location:") for item in repairs)


def test_prop_repair_uses_current_location(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    text, repairs = engine._constraints.repair("林墨推开举升机底下的油泥。", _scene("第三码头"), [])
    assert "举升机" not in text
    assert any(item.startswith("prop:") for item in repairs)


def test_item_repair_replaces_unowned_item(tmp_path: Path) -> None:
    engine = _engine(tmp_path)
    text, repairs = engine._constraints.repair("林墨握着扳手。", _scene(), [])
    assert "扳手" not in text
    assert any(item.startswith("item:") for item in repairs)
