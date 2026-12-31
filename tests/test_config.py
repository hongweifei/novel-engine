from __future__ import annotations

import re

from novel_engine.config.repository import ConfigRepository
from novel_engine.config.schemas import MergeStrategy
from novel_engine.config.stack import ConfigStackLoader, merge_value


def test_stack_merge_strategy() -> None:
    strategy = MergeStrategy(arrays="append", objects="deep_merge", scalars="override")
    base = {"a": [1], "b": {"x": 1, "y": 2}, "c": 1}
    override = {"a": [2], "b": {"y": 3}, "c": 2}
    merged = merge_value(base, override, strategy)
    assert merged == {"a": [1, 2], "b": {"x": 1, "y": 3}, "c": 2}


def test_noir_stack_loads() -> None:
    repository = ConfigRepository()
    stacks = repository.list_stacks()
    assert any(item["id"] == "noir" for item in stacks)
    assert any(item["id"] == "urban" for item in stacks)
    assert any(item["id"] == "wuxia" for item in stacks)
    bundle = repository.load_stack("noir")
    assert bundle.meta.protagonist == "lin_mo"
    assert "lin_mo" in bundle.characters
    assert "confront:confront_information_01" in bundle.templates
    assert "confront_speech:calm" in bundle.lexicon
    assert bundle.template_pool("confront")
    assert bundle.arc("arc_daughter")
    assert bundle.foreshadowing["fs_daughter_location"]


def test_stack_loader_reads_layers() -> None:
    repository = ConfigRepository()
    merged = ConfigStackLoader(repository.stacks_root / "noir.json").load()
    assert "meta.json" in merged.files
    assert "templates/confront.json" in merged.files
    assert "lexicon/confront_speech.json" in merged.files


def test_templates_declare_every_placeholder() -> None:
    pattern = re.compile(r"\{([^{}]+)\}")
    repository = ConfigRepository()
    for stack_id in ("noir", "infinite", "urban", "wuxia"):
        bundle = repository.load_stack(stack_id)
        for entry in bundle.templates.values():
            for text in (entry.template, *entry.variants):
                for name in pattern.findall(text):
                    assert name in entry.variables, f"{entry.template_id} 缺少变量 {name}"


def test_unknown_scent_rejected() -> None:
    from novel_engine.config.validate import validate_bundle

    bundle = ConfigRepository().load_stack("wuxia")
    bundle.characters["su_wan"].perception = {"scent_types": ["dragon"]}
    report = validate_bundle(bundle)
    assert any(item.code == "unknown_scent" for item in report.issues)


def test_unknown_goal_category_rejected() -> None:
    from novel_engine.config.validate import validate_bundle

    bundle = ConfigRepository().load_stack("wuxia")
    bundle.characters["su_wan"].goals[0].category = "dragon"
    report = validate_bundle(bundle)
    assert any(item.code == "unknown_goal_category" for item in report.issues)


def test_custom_scent_accepted() -> None:
    from novel_engine.config.validate import validate_bundle

    bundle = ConfigRepository().load_stack("wuxia")
    bundle.world.perception["custom_scent_types"] = ["dragon"]
    bundle.characters["su_wan"].perception = {"scent_types": ["dragon"]}
    report = validate_bundle(bundle)
    assert report.ok


def test_custom_goal_category_accepted() -> None:
    from novel_engine.config.schemas import GoalCategoryConfig
    from novel_engine.config.validate import validate_bundle

    bundle = ConfigRepository().load_stack("wuxia")
    bundle.world.goal_categories.append(GoalCategoryConfig(id="dragon", keywords={"龙": 3}, priority=99))
    bundle.characters["su_wan"].goals[0].category = "dragon"
    report = validate_bundle(bundle)
    assert report.ok


def test_unknown_plan_action_rejected() -> None:
    from novel_engine.config.schemas import GoalPlanStepConfig
    from novel_engine.config.validate import validate_bundle

    bundle = ConfigRepository().load_stack("wuxia")
    bundle.characters["su_wan"].goals[0].plan_steps = [GoalPlanStepConfig(goal="寻找线索", action="dragon_action")]
    report = validate_bundle(bundle)
    assert any(item.code == "unknown_plan_action" for item in report.issues)


def test_duplicate_occluder_rejected() -> None:
    from novel_engine.config.schemas import OccluderConfig
    from novel_engine.config.validate import validate_bundle

    bundle = ConfigRepository().load_stack("wuxia")
    bundle.world.occluders = [
        OccluderConfig(occluder_id="gate"),
        OccluderConfig(occluder_id="gate"),
    ]
    report = validate_bundle(bundle)
    assert any(item.code == "duplicate_occluder" for item in report.issues)


def test_unknown_occluder_medium_rejected() -> None:
    from novel_engine.config.schemas import OccluderConfig
    from novel_engine.config.validate import validate_bundle

    bundle = ConfigRepository().load_stack("wuxia")
    bundle.world.occluders = [OccluderConfig(occluder_id="gate", opacity={"heat": 1.0})]
    report = validate_bundle(bundle)
    assert any(item.code == "unknown_medium" for item in report.issues)


def test_occluder_opacity_range_rejected() -> None:
    from novel_engine.config.schemas import OccluderConfig
    from novel_engine.config.validate import validate_bundle

    bundle = ConfigRepository().load_stack("wuxia")
    bundle.world.occluders = [OccluderConfig(occluder_id="gate", opacity={"sight": 2.0})]
    report = validate_bundle(bundle)
    assert any(item.code == "opacity_out_of_range" for item in report.issues)


def test_unknown_occluder_location_rejected() -> None:
    from novel_engine.config.schemas import OccluderConfig
    from novel_engine.config.validate import validate_bundle

    bundle = ConfigRepository().load_stack("wuxia")
    bundle.world.occluders = [OccluderConfig(occluder_id="gate", location="龙宫")]
    report = validate_bundle(bundle)
    assert any(item.code == "unknown_occluder_location" for item in report.issues)


def test_empty_drift_path_rejected() -> None:
    from novel_engine.config.schemas import DriftConfig, OccluderConfig
    from novel_engine.config.validate import validate_bundle

    bundle = ConfigRepository().load_stack("wuxia")
    bundle.world.occluders = [OccluderConfig(occluder_id="gate", drift=DriftConfig(path=[]))]
    report = validate_bundle(bundle)
    assert any(item.code == "empty_drift_path" for item in report.issues)
