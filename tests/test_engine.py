from __future__ import annotations

from pathlib import Path

from novel_engine.config.repository import ConfigRepository
from novel_engine.orchestration.engine import Engine
from novel_engine.orchestration.project import ProjectStore


def test_engine_generates_and_persists(tmp_path: Path) -> None:
    repository = ConfigRepository()
    store = ProjectStore(tmp_path / "projects")
    engine = Engine(repository, store)
    engine.start("noir", new_book=True)
    chapters = engine.generate_batch(2)
    assert len(chapters) == 2
    assert all(chapter.word_count > 500 for chapter in chapters)
    assert all(chapter.scenes for chapter in chapters)
    assert engine.status()["chapter"]["current"] == 2
    assert engine.status()["goals"]
    assert engine.status()["needs"]
    assert engine.status()["memories"]

    restored = Engine(repository, store)
    restored.restore()
    assert restored.status()["chapter"]["current"] == 2
    assert len(restored.chapters) == 2


def test_infinite_instances(tmp_path: Path) -> None:
    repository = ConfigRepository()
    store = ProjectStore(tmp_path / "projects")
    engine = Engine(repository, store)
    engine.start("infinite", new_book=True)
    chapters = engine.generate_batch(3)
    assert len(chapters) == 3
    status = engine.status()
    assert status["instances_completed"] >= 1
    assert status["points"] > 0
    assert status["instance_history"]


def test_intervention(engine: Engine) -> None:
    result = engine.intervene("下一段用信息对峙")
    assert result["action_id"] == "confront_with_information"
    chapter = engine.generate_chapter()
    assert chapter is not None
    assert chapter.actions[0]["action_id"] == "confront_with_information"


def test_goal_and_memory_editing(engine: Engine) -> None:
    engine.set_goal_urgency("goal_find_truth", 95)
    assert engine.status()["goals"][1]["urgency"] == 95
    memory_id = engine.add_memory(
        "lin_mo",
        {
            "type": "episodic",
            "tick": 0,
            "location": "老周修车铺",
            "participants": ["老周"],
            "content": "老周手里有一把扳手",
            "importance": 70,
            "trigger": {"keywords": ["扳手"]},
            "effects": {"on_trigger": []},
            "decay": {"enabled": True},
        },
    )
    assert memory_id
    assert any(item["memory_id"] == memory_id for item in engine.status()["memories"])


def test_export(engine: Engine) -> None:
    engine.generate_chapter()
    content, filename = engine.export_content("md")
    assert "第1章" in content
    assert filename.endswith(".md")


def test_interactive_choice(engine: Engine) -> None:
    engine.set_interactive(True)
    chapter = engine.generate_chapter()
    assert chapter is None
    choices = engine.status()["pending_choices"]
    assert choices
    completed = engine.resolve_choice(choices[0]["action_id"])
    assert completed is not None
    assert completed.number == 1
    assert engine.status()["pending_choices"] == []


def test_interactive_mode_persists_after_choice(engine: Engine) -> None:
    engine.set_interactive(True)
    assert engine.generate_chapter() is None
    choices = engine.status()["pending_choices"]
    engine.resolve_choice(choices[0]["action_id"])
    assert engine.generate_chapter() is None
    assert engine.status()["pending_choices"]


def test_state_transition_keep(engine: Engine) -> None:
    board = engine.blackboard
    board.set("characters.lin_mo.current.hp", 50)
    board.set("characters.lin_mo.current.weapon", "刀")
    board.apply_state_transition(
        "lin_mo",
        clear=["current.hp", "current.weapon"],
        keep=["current.hp"],
    )
    assert board.get("characters.lin_mo.current.hp") == 50
    assert board.get("characters.lin_mo.current.weapon") is None


def test_dead_protagonist_ends_chapter(engine: Engine) -> None:
    engine.blackboard.set("characters.lin_mo.current.dead", True)
    chapter = engine.generate_chapter()
    assert chapter is not None
    assert len(chapter.actions) == 1


def test_engine_status_exposes_review(engine: Engine) -> None:
    chapter = engine.generate_chapter()
    assert chapter is not None
    status = engine.status()
    assert status["review"]["trend"]
    assert status["review"]["latest"]["perspectives"]["market"]["score"] >= 0
    assert engine._store.run_log_path.exists()


def test_opening_hook_rendered_inside_first_scene(engine: Engine) -> None:
    chapter = engine.generate_chapter()
    assert chapter is not None
    hooks = engine.bundle.narrative.scene_text.opening_hooks
    assert any(hook in chapter.scenes[0]["text"] for hook in hooks)
    assert chapter.market["opening_hook"] is True


def test_wuxia_stack_generates(tmp_path: Path) -> None:
    engine = Engine(ConfigRepository(), ProjectStore(tmp_path / "wuxia"))
    engine.start("wuxia", new_book=True)
    engine.bundle.llm.renderer = "template"
    engine.bundle.tuning.editorial.enabled = False
    engine.bundle.tuning.readers.enabled = False
    engine._build_systems()
    chapter = engine.generate_chapter()
    assert chapter is not None
    assert chapter.word_count > 300
    assert chapter.scenes
    assert any(scene["location"] for scene in chapter.scenes)
