"""配置仓库：加载配置堆叠，建立模板与词库索引，校验引用。"""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from novel_engine.config.schemas import (
    ActionProfile,
    ActionsFile,
    ArcConfig,
    ArcsFile,
    BehaviorTreeConfig,
    BehaviorTreesFile,
    CharacterConfig,
    CharactersFile,
    ForeshadowingConfig,
    ForeshadowingFile,
    InstancesFile,
    InstanceTemplateConfig,
    LLMConfig,
    MetaConfig,
    NarrativeConfig,
    StyleProfile,
    StyleProfilesFile,
    TemplateEntry,
    VisualConfig,
    WorldConfig,
)
from novel_engine.config.stack import ConfigStackLoader, MergedConfig
from novel_engine.errors import ConfigError
from novel_engine.market.recipe import GenreRecipe
from novel_engine.tuning.schemas import TUNING_VERSION, TuningConfig


@dataclass
class ConfigBundle:
    stack_id: str
    name: str
    meta: MetaConfig
    world: WorldConfig
    characters: dict[str, CharacterConfig]
    actions: dict[str, ActionProfile]
    trees: dict[str, BehaviorTreeConfig]
    narrative: NarrativeConfig
    recipe: GenreRecipe = field(default_factory=GenreRecipe)
    llm: LLMConfig = field(default_factory=LLMConfig)
    visual: VisualConfig = field(default_factory=VisualConfig)
    tuning: TuningConfig = field(default_factory=TuningConfig)
    arcs: dict[str, ArcConfig] = field(default_factory=dict)
    foreshadowing: dict[str, ForeshadowingConfig] = field(default_factory=dict)
    instances: dict[str, InstanceTemplateConfig] = field(default_factory=dict)
    styles: dict[str, StyleProfile] = field(default_factory=dict)
    templates: dict[str, TemplateEntry] = field(default_factory=dict)
    lexicon: dict[str, Any] = field(default_factory=dict)
    raw_files: dict[str, Any] = field(default_factory=dict)
    layer_paths: list[Path] = field(default_factory=list)

    def character(self, character_id: str) -> CharacterConfig:
        if character_id not in self.characters:
            raise ConfigError(f"角色不存在：{character_id}")
        return self.characters[character_id]

    def action(self, action_id: str) -> ActionProfile:
        if action_id not in self.actions:
            raise ConfigError(f"动作不存在：{action_id}")
        return self.actions[action_id]

    def tree(self, tree_id: str) -> BehaviorTreeConfig:
        if tree_id not in self.trees:
            raise ConfigError(f"行为树不存在：{tree_id}")
        return self.trees[tree_id]

    def style(self, name: str) -> StyleProfile:
        if name not in self.styles:
            raise ConfigError(f"文风不存在：{name}")
        return self.styles[name]

    def arc(self, arc_id: str) -> ArcConfig:
        if arc_id not in self.arcs:
            raise ConfigError(f"卷不存在：{arc_id}")
        return self.arcs[arc_id]

    def template_pool(self, pool: str) -> list[TemplateEntry]:
        prefix = f"{pool}:"
        return [entry for key, entry in self.templates.items() if key.startswith(prefix)]

    def lexicon_values(self, key: str) -> Any:
        if key not in self.lexicon:
            raise ConfigError(f"词库不存在：{key}")
        return self.lexicon[key]


class ConfigRepository:
    def __init__(self, stacks_root: Path | None = None) -> None:
        if stacks_root is not None:
            self.stacks_root = Path(stacks_root)
        elif os.environ.get("NOVEL_STACKS_DIR"):
            self.stacks_root = Path(os.environ["NOVEL_STACKS_DIR"])
        else:
            self.stacks_root = Path.cwd() / "config" / "stacks"
        self.stacks_root = self.stacks_root.resolve()
        if os.environ.get("NOVEL_GLOBAL_DIR"):
            self.global_root = Path(os.environ["NOVEL_GLOBAL_DIR"]).resolve()
        else:
            self.global_root = (self.stacks_root.parent / "global").resolve()
        self._bundles: dict[str, ConfigBundle] = {}

    def list_stacks(self) -> list[dict[str, Any]]:
        if not self.stacks_root.exists():
            return []
        result: list[dict[str, Any]] = []
        for path in sorted(self.stacks_root.glob("*.json")):
            bundle = self.load_stack(path.stem)
            result.append(
                {
                    "id": bundle.stack_id,
                    "name": bundle.meta.name,
                    "tagline": bundle.meta.tagline,
                    "description": bundle.meta.description,
                    "protagonist": bundle.meta.protagonist,
                    "target_words": bundle.meta.target_words,
                    "styles": list(bundle.styles.keys()),
                    "cover_glyph": bundle.meta.cover_glyph,
                    "palette": bundle.meta.palette,
                }
            )
        return result

    def load_stack(self, stack_id: str, reload: bool = False) -> ConfigBundle:
        if not reload and stack_id in self._bundles:
            return self._bundles[stack_id]
        stack_path = (self.stacks_root / f"{stack_id}.json").resolve()
        if not stack_path.is_relative_to(self.stacks_root):
            raise ConfigError(f"配置堆叠路径越界：{stack_id}")
        merged = ConfigStackLoader(stack_path).load()
        try:
            bundle = self._build_bundle(merged)
        except ConfigError:
            raise
        except ValidationError as exc:
            raise ConfigError(f"配置校验失败：{stack_path}") from exc
        self._bundles[stack_id] = bundle
        return bundle

    def reload_stack(self, stack_id: str) -> ConfigBundle:
        return self.load_stack(stack_id, reload=True)

    def load_llm(self) -> LLMConfig:
        path = self.global_root / "llm.json"
        if not path.exists():
            return LLMConfig()
        try:
            return LLMConfig.model_validate(json.loads(path.read_text(encoding="utf-8")))
        except (ValidationError, json.JSONDecodeError) as exc:
            detail = _validation_detail(exc)
            raise ConfigError(f"大模型配置校验失败：{path}：{detail}") from exc

    def load_visual(self) -> VisualConfig:
        path = self.global_root / "visual.json"
        if not path.exists():
            return VisualConfig()
        try:
            return VisualConfig.model_validate(json.loads(path.read_text(encoding="utf-8")))
        except (ValidationError, json.JSONDecodeError) as exc:
            detail = _validation_detail(exc)
            raise ConfigError(f"配图配置校验失败：{path}：{detail}") from exc

    def write_visual(self, config: VisualConfig) -> None:
        path = self._layer_path(self.global_root, "visual.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(config.model_dump(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(path)

    def load_tuning(self) -> TuningConfig:
        path = self.global_root / "tuning.json"
        if not path.exists():
            return TuningConfig()
        try:
            tuning = TuningConfig.model_validate(json.loads(path.read_text(encoding="utf-8")))
        except (ValidationError, json.JSONDecodeError) as exc:
            detail = _validation_detail(exc)
            raise ConfigError(f"算法参数校验失败：{path}：{detail}") from exc
        if tuning.version != TUNING_VERSION:
            raise ConfigError(f"算法参数版本不受支持：{tuning.version}，当前版本为 {TUNING_VERSION}")
        return tuning

    def write_tuning(self, tuning: TuningConfig) -> None:
        path = self._layer_path(self.global_root, "tuning.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(tuning.model_dump(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(path)
        self._bundles.clear()

    def write_readers(self, profiles: list[Any]) -> None:
        path = self._layer_path(self.global_root, "readers.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps({"readers": [asdict(item) for item in profiles]}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(path)

    def write_llm(self, config: LLMConfig) -> None:
        path = self._layer_path(self.global_root, "llm.json")
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(
            json.dumps(config.model_dump(exclude_none=True), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary.replace(path)
        self._bundles.clear()

    def read_file(self, stack_id: str, relative_path: str) -> str:
        path = self._find_source(stack_id, relative_path)
        return path.read_text(encoding="utf-8")

    def files(self, stack_id: str) -> list[str]:
        merged = ConfigStackLoader(self.stacks_root / f"{stack_id}.json").load()
        return sorted(merged.files.keys())

    def write_file(self, stack_id: str, relative_path: str, content: str) -> None:
        path = self._find_source(stack_id, relative_path)
        previous = path.read_text(encoding="utf-8") if path.exists() else None
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        try:
            self.load_stack(stack_id, reload=True)
        except Exception as exc:
            if previous is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(previous, encoding="utf-8")
            self.load_stack(stack_id, reload=True)
            raise ConfigError(f"配置校验失败，已恢复原文件：{exc}") from exc
        self._bundles.clear()

    def write_stack(self, stack_id: str, name: str, files: dict[str, Any]) -> ConfigBundle:
        if not stack_id or stack_id in {".", ".."} or any(char in stack_id for char in "/\\"):
            raise ConfigError(f"配置堆叠 id 非法：{stack_id}")
        declaration_path = self.stacks_root / f"{stack_id}.json"
        if declaration_path.exists():
            raise ConfigError(f"配置堆叠已存在：{stack_id}")
        files = dict(files)
        meta = files.get("meta.json")
        if isinstance(meta, dict):
            files["meta.json"] = {**meta, "name": name}
        merged = MergedConfig(stack_id=stack_id, name=name, files=files)
        try:
            self._build_bundle(merged)
        except ConfigError:
            raise
        except ValidationError as exc:
            raise ConfigError(f"配置校验失败，未写入：{exc}") from exc
        layer_path = (self.stacks_root / ".." / "genres" / stack_id).resolve()
        written: list[Path] = []
        try:
            for relative, value in files.items():
                target = self._layer_path(layer_path, relative)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
                written.append(target)
            declaration = {
                "name": name,
                "config_stack": {
                    "layers": [{"name": "generated", "path": f"../genres/{stack_id}", "required": True}],
                    "merge_strategy": {"arrays": "append", "objects": "deep_merge", "scalars": "override"},
                },
            }
            declaration_path.parent.mkdir(parents=True, exist_ok=True)
            declaration_path.write_text(json.dumps(declaration, ensure_ascii=False, indent=2), encoding="utf-8")
            return self.load_stack(stack_id, reload=True)
        except Exception as exc:
            declaration_path.unlink(missing_ok=True)
            for target in written:
                target.unlink(missing_ok=True)
            if layer_path.exists() and not any(layer_path.iterdir()):
                layer_path.rmdir()
            raise ConfigError(f"配置堆叠写入失败，已回滚：{exc}") from exc

    @staticmethod
    def _layer_path(root: Path, relative_path: str) -> Path:
        normalized = relative_path.replace("\\", "/")
        if normalized.startswith("/") or ".." in normalized.split("/") or not normalized.endswith(".json"):
            raise ConfigError(f"配置路径非法：{relative_path}")
        target = (root / normalized).resolve()
        if not target.is_relative_to(root.resolve()):
            raise ConfigError(f"配置路径越界：{relative_path}")
        return target

    def _find_source(self, stack_id: str, relative_path: str) -> Path:
        normalized = relative_path.replace("\\", "/")
        if normalized.startswith("/") or ".." in normalized.split("/") or not normalized.endswith(".json"):
            raise ConfigError(f"配置路径非法：{relative_path}")
        merged = ConfigStackLoader(self.stacks_root / f"{stack_id}.json").load()
        for layer in reversed(merged.layer_paths):
            candidate = (layer / normalized).resolve()
            if candidate.is_relative_to(layer) and candidate.exists():
                return candidate
        if not merged.layer_paths:
            raise ConfigError(f"配置层为空：{stack_id}")
        target = (merged.layer_paths[-1] / normalized).resolve()
        if not target.is_relative_to(merged.layer_paths[-1]):
            raise ConfigError(f"配置路径越界：{relative_path}")
        return target

    def _build_bundle(self, merged: MergedConfig) -> ConfigBundle:
        files = merged.files
        meta = MetaConfig.model_validate(_required(files, "meta.json"))
        world = WorldConfig.model_validate(_required(files, "world.json"))
        world.goal_categories = _merge_goal_categories(world.goal_categories)
        characters_file = CharactersFile.model_validate(_required(files, "characters.json"))
        actions_file = ActionsFile.model_validate(_required(files, "actions.json"))
        trees_file = BehaviorTreesFile.model_validate(_required(files, "behavior_trees.json"))
        narrative_raw = files.get("narrative.json", {})
        narrative = NarrativeConfig.model_validate(narrative_raw)
        recipe_raw = files.get("recipe.json", {})
        if not isinstance(recipe_raw, dict):
            raise ConfigError("recipe.json 必须是对象")
        recipe = GenreRecipe.model_validate(
            {
                **recipe_raw,
                "id": str(recipe_raw.get("id") or merged.stack_id),
                "name": str(recipe_raw.get("name") or merged.name),
            }
        )
        arcs_raw = files.get("arcs.json", {"arcs": []})
        arcs_file = ArcsFile.model_validate(arcs_raw) if arcs_raw.get("arcs") else ArcsFile(arcs=[])
        foreshadowing_raw = files.get("foreshadowing.json", {"foreshadowing": []})
        foreshadowing_file = (
            ForeshadowingFile.model_validate(foreshadowing_raw)
            if foreshadowing_raw.get("foreshadowing")
            else ForeshadowingFile(foreshadowing=[])
        )
        instances_raw = files.get("instances.json", {"instances": []})
        instances_file = (
            InstancesFile.model_validate(instances_raw)
            if instances_raw.get("instances")
            else InstancesFile(instances=[])
        )
        styles_file = StyleProfilesFile.model_validate(_required(files, "style_profiles.json"))
        llm = self.load_llm()
        visual = self.load_visual()
        tuning = self.load_tuning()

        characters: dict[str, CharacterConfig] = {}
        for character in characters_file.characters:
            if character.id in characters:
                raise ConfigError(f"角色 id 重复：{character.id}")
            characters[character.id] = character
        actions: dict[str, ActionProfile] = {}
        for action_id, profile in actions_file.action_profiles.items():
            actions[action_id] = profile
        trees: dict[str, BehaviorTreeConfig] = {}
        for tree in trees_file.trees:
            if tree.id in trees:
                raise ConfigError(f"行为树 id 重复：{tree.id}")
            trees[tree.id] = tree
        arcs = {arc.id: arc for arc in arcs_file.arcs}
        foreshadowing = {item.id: item for item in foreshadowing_file.foreshadowing}
        instances = {item.instance_id: item for item in instances_file.instances}

        templates: dict[str, TemplateEntry] = {}
        lexicon: dict[str, Any] = {}
        for relative, value in files.items():
            if relative.startswith("templates/") and relative.endswith(".json"):
                filename = Path(relative).stem
                if not isinstance(value, dict):
                    raise ConfigError(f"模板文件必须是对象：{relative}")
                for template_id, entry in value.items():
                    if not isinstance(entry, dict):
                        raise ConfigError(f"模板条目必须是对象：{relative}:{template_id}")
                    template = TemplateEntry.model_validate({**entry, "template_id": template_id})
                    templates[f"{filename}:{template_id}"] = template
            elif relative.startswith("lexicon/") and relative.endswith(".json"):
                filename = Path(relative).stem
                if not isinstance(value, dict):
                    raise ConfigError(f"词库文件必须是对象：{relative}")
                for category, words in value.items():
                    lexicon[f"{filename}:{category}"] = words

        bundle = ConfigBundle(
            stack_id=merged.stack_id,
            name=merged.name,
            meta=meta,
            world=world,
            characters=characters,
            actions=actions,
            trees=trees,
            narrative=narrative,
            recipe=recipe,
            llm=llm,
            visual=visual,
            tuning=tuning,
            arcs=arcs,
            foreshadowing=foreshadowing,
            instances=instances,
            styles=styles_file.styles,
            templates=templates,
            lexicon=lexicon,
            raw_files=files,
            layer_paths=merged.layer_paths,
        )
        self._validate(bundle)
        return bundle

    def _validate(self, bundle: ConfigBundle) -> None:
        meta = bundle.meta
        if meta.protagonist not in bundle.characters:
            raise ConfigError(f"主角不存在：{meta.protagonist}")
        if not bundle.styles:
            raise ConfigError("至少需要一个文风配置")
        for character in bundle.characters.values():
            if character.behavior_tree_id and character.behavior_tree_id not in bundle.trees:
                raise ConfigError(f"角色 {character.id} 的行为树不存在：{character.behavior_tree_id}")
            for goal in character.goals:
                if not goal.activation:
                    raise ConfigError(f"目标 {goal.id} 缺少 activation")
            for need in character.needs:
                if not 0 <= need.value <= 100:
                    raise ConfigError(f"需求 {need.id} 的值必须在 0 到 100 之间")
        for action_id, action in bundle.actions.items():
            if action.default_template_pool and not bundle.template_pool(action.default_template_pool):
                raise ConfigError(f"动作 {action_id} 的模板池不存在：{action.default_template_pool}")
        for tree in bundle.trees.values():
            if tree.default_root not in tree.roots:
                raise ConfigError(f"行为树 {tree.id} 的 default_root 不存在：{tree.default_root}")
            for goal_id, root in tree.goal_bindings.items():
                if root not in tree.roots:
                    raise ConfigError(f"行为树 {tree.id} 的目标绑定根不存在：{goal_id} -> {root}")
            for root in tree.roots.values():
                self._validate_node(bundle, tree.id, root)
        for arc in bundle.arcs.values():
            for character_id in arc.required_characters:
                if character_id not in bundle.characters:
                    raise ConfigError(f"卷 {arc.id} 的角色不存在：{character_id}")
        for item in bundle.foreshadowing.values():
            if item.reap_in_arc and item.reap_in_arc not in bundle.arcs:
                raise ConfigError(f"伏笔 {item.id} 的回收卷不存在：{item.reap_in_arc}")
        for item in bundle.instances.values():
            if item.world_rules.map and not item.world_rules.map.get("locations"):
                raise ConfigError(f"实例 {item.instance_id} 的地图缺少 locations")
        for event in bundle.narrative.twist_events:
            if not event.effect.type:
                raise ConfigError(f"反转事件 {event.id} 缺少 effect.type")
        for rule in bundle.narrative.hidden_rules:
            if not rule.actual_rule:
                raise ConfigError(f"隐藏规则 {rule.id} 缺少 actual_rule")
        for betrayal in bundle.narrative.betrayal_events:
            if betrayal.character not in bundle.characters:
                raise ConfigError(f"背叛事件 {betrayal.id} 的角色不存在：{betrayal.character}")
        for curve in bundle.narrative.emotion_curves:
            if not curve.points:
                raise ConfigError(f"情绪曲线 {curve.id} 缺少 points")
        for skip in bundle.narrative.time_skips:
            if skip.to_chapter <= skip.from_chapter:
                raise ConfigError(f"时间跳跃 {skip.from_chapter}->{skip.to_chapter} 的目标章节必须更大")
        if bundle.narrative.authorial_intent:
            for motif in bundle.narrative.authorial_intent.motifs:
                for action_id in motif.action_ids:
                    if action_id not in bundle.actions:
                        raise ConfigError(f"母题 {motif.id} 引用了不存在的动作：{action_id}")

    def _validate_node(self, bundle: ConfigBundle, tree_id: str, node: Any) -> None:
        node_type = node.type
        if node_type not in {"GoalSelector", "Selector", "Sequence", "Condition", "Action", "WeightedRandom", "Loop"}:
            raise ConfigError(f"行为树 {tree_id} 含未知节点：{node_type}")
        if node_type == "Action" and node.action_id not in bundle.actions:
            raise ConfigError(f"行为树 {tree_id} 引用了不存在的动作：{node.action_id}")
        if node_type in {"Selector", "Sequence", "GoalSelector"} and not node.children:
            raise ConfigError(f"行为树 {tree_id} 的 {node_type} 缺少 children")
        if node_type == "WeightedRandom" and not node.children:
            raise ConfigError(f"行为树 {tree_id} 的 WeightedRandom 缺少 children")
        for child in node.children:
            self._validate_node(bundle, tree_id, child)


def _merge_goal_categories(categories: list[Any]) -> list[Any]:
    merged: dict[str, Any] = {}
    for category in categories:
        existing = merged.get(category.id)
        if existing is None:
            merged[category.id] = category
            continue
        existing.keywords.update(category.keywords)
        existing.label = category.label or existing.label
        existing.priority = category.priority or existing.priority
    return list(merged.values())


def _required(files: dict[str, Any], name: str) -> Any:
    if name not in files:
        raise ConfigError(f"配置文件缺失：{name}")
    return files[name]


def _validation_detail(exc: ValidationError | json.JSONDecodeError) -> str:
    if not isinstance(exc, ValidationError) or not exc.errors():
        return str(exc)
    error = exc.errors()[0]
    return str(error.get("ctx", {}).get("error") or error["msg"])
