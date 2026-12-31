"""章节循环：准备叙事上下文，执行场景，收束并装配章节。"""

from __future__ import annotations

from typing import Any

from novel_engine.ai.diagnostician import SceneDiagnosis
from novel_engine.core.action_categories import is_movement
from novel_engine.core.models import ActionResult, ArbitrationResult, Chapter, Goal, Scene
from novel_engine.narrative.outline import ChapterOutline, OutlinePlanner
from novel_engine.orchestration.assembler import ChapterAssembler
from novel_engine.orchestration.briefing import BriefingBuilder
from novel_engine.orchestration.commitments import register as register_commitment
from novel_engine.orchestration.commitments import resolve as resolve_commitment
from novel_engine.orchestration.context import EngineContext
from novel_engine.orchestration.draft import ChapterDraft, DraftBlock
from novel_engine.orchestration.executor import ActionExecutor
from novel_engine.orchestration.scene_state import build_condition_context
from novel_engine.orchestration.situation import KIND_CALM, KIND_COST, Situation, build_situation
from novel_engine.reporting import build_chapter_report
from novel_engine.world.scene_state import build_scene_state


class ChapterRunner:
    def __init__(
        self,
        context: EngineContext,
        assembler: ChapterAssembler,
        executor: ActionExecutor,
    ) -> None:
        self._context = context
        self._bundle = context.bundle
        self._board = context.blackboard
        self._goals = context.goals
        self._needs = context.needs
        self._memory = context.memory
        self._narrative = context.narrative
        self._world = context.world
        self._behavior = context.behavior
        self._expression = context.expression
        self._pov = context.pov
        self._beats = context.beats
        self._growth = context.growth
        self._diagnosis = context.diagnosis
        self._assembler = assembler
        self._executor = executor
        self._ab_mode = False
        self._release_due = False
        self._release_planned = False
        self._released = False
        self._opening_hook = ""
        self._closing_hook = ""
        self._repair_budget = 0
        self._scene_diagnoses: list[dict] = []
        self._outline: ChapterOutline | None = None
        self._active_outline: ChapterOutline | None = None
        self._planner: OutlinePlanner | None = None
        self._dominant: Goal | None = None
        self._scene_props: list[dict[str, Any]] = []
        self._scene_reports: list[dict[str, Any]] = []
        self._briefing = BriefingBuilder(context, context.world)
        self._situation: Situation | None = None

    @property
    def source(self) -> str:
        return self._bundle.narrative.chapter_source

    @property
    def ab_mode(self) -> bool:
        return self._ab_mode

    @ab_mode.setter
    def ab_mode(self, enabled: bool) -> None:
        self._ab_mode = bool(enabled)

    def run(self, chapter_no: int, forced_action_id: str | None = None) -> Chapter | None:
        protagonist = self._bundle.meta.protagonist
        draft, arbitration = self._prepare(chapter_no, protagonist)
        draft = self._run_body(chapter_no, protagonist, arbitration, draft, forced_action_id)
        if self._context.stop.is_set() and not draft.blocks:
            return None
        return self._finish(chapter_no, draft)

    def continue_pending(self, pending: dict[str, Any], forced_action_id: str) -> Chapter:
        chapter_no = int(pending.get("chapter_no", 0) or 0)
        protagonist = str(pending.get("protagonist") or self._bundle.meta.protagonist)
        self._behavior.interactive_mode = False
        self._release_due = False
        self._release_planned = False
        self._released = False
        self._goals.activate(protagonist, self._board.scene())
        arbitration = self._goals.arbitrate(protagonist)
        self._board.set("arbitration", arbitration.to_dict())
        draft = ChapterDraft.from_dict(pending.get("draft", {}))
        draft = self._run_single(chapter_no, protagonist, arbitration, draft, pending, forced_action_id)
        return self._finish(chapter_no, draft)

    def _prepare(self, chapter_no: int, protagonist: str) -> tuple[ChapterDraft, ArbitrationResult]:
        draft = ChapterDraft()
        self._opening_hook = ""
        self._closing_hook = ""
        self._repair_budget = self._context.tuning.diagnosis.repair_budget
        self._scene_diagnoses = []
        self._scene_reports = []
        self._board.set("current_chapter", chapter_no)
        self._expression.set_guidance(self._board.get("narrative_guidance", []) or [])

        skip = self._narrative.plan_time_skip(chapter_no - 1, chapter_no)
        if skip:
            self._narrative.sync_after_skip(skip.get("span", {}))
            skip_text = self._narrative.render_time_skip(skip)
            if skip_text:
                draft.add_scene(skip_text)

        condition_context = build_condition_context(self._context, protagonist)
        changed_phase = self._narrative.check_phase_transition(condition_context)
        if changed_phase:
            self._context.emit(
                "phase.changed",
                {
                    "phase": changed_phase,
                    "name": self._narrative.phases.get_phase_name(changed_phase),
                },
            )

        emotion = self._narrative.get_emotion(chapter_no)
        self._narrative.record_emotion(chapter_no, emotion)
        self._expression.set_emotion(self._narrative.get_emotion_modifier(chapter_no))
        self._board.set("emotion", emotion)

        instance_text = self._handle_instance_cycle(chapter_no)
        if instance_text:
            draft.add_scene(instance_text)

        self._apply_hidden_rule_consequences(chapter_no, draft)

        opening = self._expression.scene_opening(self._board.location(protagonist))
        if opening:
            draft.add_scene(opening)
        self._release_due = self._beats.should_force_release(chapter_no) if self.source != "simulated" else False
        self._release_planned = False
        self._released = False
        self._growth.begin(chapter_no, protagonist)

        for character_id in self._pov.protagonists():
            self._needs.tick(character_id, 1)

        scene_state = build_scene_state(self._bundle, self._board, self._world, protagonist)
        self._board.set("scene", scene_state)
        self._recall_memories(protagonist, scene_state, draft)

        self._goals.activate(protagonist, scene_state)
        arbitration = self._goals.arbitrate(protagonist)
        self._board.set("arbitration", arbitration.to_dict())
        self._refresh_situation(protagonist, probe=True)
        self._dominant = arbitration.dominant
        if self.source == "simulated":
            self._planner = None
            self._outline = None
            self._active_outline = None
            self._board.delete("current_outline")
        else:
            self._planner = OutlinePlanner(self._bundle, self._board)
            self._outline = self._planner.plan(
                chapter_no,
                protagonist,
                arbitration.dominant,
                self._release_due,
            )
            self._active_outline = self._outline
            self._board.set("current_outline", self._outline.to_dict())
            self._board.set(f"outlines.{chapter_no}", self._outline.to_dict())
        self._scene_props = self._context.props.snapshot()
        self._briefing.world_start_tick = self._board.sim_tick()
        self._context.emit(
            "goals.arbitrated",
            {
                "dominant": arbitration.dominant.id if arbitration.dominant else None,
                "constraints": [goal.id for goal in arbitration.constraints],
                "forbidden": sorted(arbitration.forbidden_actions),
            },
        )
        return draft, arbitration

    def _run_body(
        self,
        chapter_no: int,
        protagonist: str,
        arbitration: ArbitrationResult,
        draft: ChapterDraft,
        forced_action_id: str | None,
    ) -> ChapterDraft:
        if self._pov.is_multi():
            return self._run_multi_pov(chapter_no, draft, forced_action_id)
        return self._run_single(chapter_no, protagonist, arbitration, draft, None, forced_action_id)

    def _run_single(
        self,
        chapter_no: int,
        protagonist: str,
        arbitration: ArbitrationResult,
        draft: ChapterDraft,
        resume: dict[str, Any] | None,
        forced_action_id: str | None,
    ) -> ChapterDraft:
        settings = self._bundle.narrative.scene_settings
        max_actions = settings.max_chapter_actions
        max_scenes = settings.max_scenes
        if resume:
            scene = (
                Scene.from_dict(resume["scene"])
                if isinstance(resume.get("scene"), dict)
                else self._narrative.scenes.plan_scene(chapter_no, protagonist, arbitration.dominant)
            )
            scene_actions = [ActionResult.from_dict(item) for item in resume.get("scene_actions", [])]
            scene_count = int(resume.get("scene_count", 1) or 1)
            scene_framed = bool(scene_actions)
            scene_start = int(resume.get("scene_start", 0) or 0)
        else:
            self._refresh_situation(protagonist)
            scene = self._narrative.scenes.plan_scene(
                chapter_no,
                protagonist,
                arbitration.dominant,
                self._release_due and not self._release_planned and max_scenes <= 1,
                beat=self._current_beat(protagonist),
                situation=self._situation,
            )
            if self.source == "outline":
                self._board.set("current_beat_action", scene.primary_action)
            self._register_commitment(scene)
            self._scene_props = self._context.props.snapshot()
            if scene.release:
                self._release_planned = True
            scene_actions = []
            scene_count = 1
            scene_framed = False
            scene_start = len(draft.blocks)

        frame_prefix = ""
        frame_revisit: bool | None = None
        frame_bare = False
        transition_index: int | None = None
        if not resume and not self._opening_hook:
            hook = self._expression.opening_hook(chapter_no, scene.goal, scene.obstacle)
            if hook:
                self._opening_hook = hook
                frame_prefix = f"{hook}\n\n"

        last_category = draft.actions[-1].category if draft.actions else ""
        remaining = max(0, max_actions - len(draft.actions))
        for _ in range(remaining):
            if self._context.stop.is_set():
                break
            if self._behavior.interactive_mode:
                self._save_pending(chapter_no, protagonist, draft, scene, scene_actions, scene_count, scene_start)
            if not scene_framed:
                current_location = self._board.location(protagonist)
                if current_location:
                    scene.location = current_location
                draft.add_scene(self._framed_scene(scene, frame_prefix, frame_revisit, frame_bare))
                frame_revisit = None
                frame_bare = False
                scene_framed = True
            prefer = self._situation.category if self._situation is not None and not scene_actions else ""
            step = self._executor.execute(
                chapter_no,
                protagonist,
                arbitration,
                forced_action_id,
                prefer_category=prefer,
            )
            forced_action_id = None
            draft.add_action(step.action, step.paragraph)
            for note in step.notes:
                draft.add_note(note)
            draft.events.extend(step.events)
            draft.duration += step.ticks
            scene_actions.append(step.action)
            if len(scene_actions) == 1:
                new_location = self._board.location(protagonist)
                if new_location and new_location != scene.location:
                    scene.location = new_location
                    if transition_index is not None and transition_index < scene_start:
                        del draft.blocks[transition_index]
                        scene_start -= 1
                    draft.blocks[scene_start] = DraftBlock(
                        "scene",
                        self._framed_scene(scene, frame_prefix),
                    )
                transition_index = None
                frame_prefix = ""
            scene.tension_curve.append(round(float(self._board.get("scene.tension", 0.5) or 0.5), 3))
            scene.tick_end = self._board.sim_tick()
            arbitration = self._goals.arbitrate(protagonist)
            self._board.set("arbitration", arbitration.to_dict())

            location = self._board.location(protagonist)
            if len(scene_actions) > 1 and location and location != scene.location:
                self._close_scene(draft, scene, scene_actions, scene_start, arbitration.constraints)
                scene_actions = []
                if scene_count >= max_scenes and draft.word_count() >= self._minimum_words():
                    break
                draft.add_scene(
                    self._expression.scene_transition(location, self._world.time.time_period(), scene.location)
                )
                transition_index = len(draft.blocks) - 1
                frame_revisit = False
                frame_bare = True
                self._refresh_situation(protagonist)
                if self._settled(draft) or self._simulated_ready(draft, protagonist, arbitration.dominant):
                    break
                scene = self._narrative.scenes.plan_scene(
                    chapter_no,
                    protagonist,
                    arbitration.dominant,
                    self._release_due and not self._release_planned and scene_count + 1 >= 2,
                    beat=self._current_beat(protagonist),
                    situation=self._situation,
                )
                if self.source == "outline":
                    self._board.set("current_beat_action", scene.primary_action)
                self._register_commitment(scene)
                self._scene_props = self._context.props.snapshot()
                if scene.release:
                    self._release_planned = True
                scene_framed = False
                scene_count += 1
                scene_start = len(draft.blocks)
                continue

            if self._board.is_dead(protagonist) or int(self._board.current(protagonist).get("hp", 100) or 0) <= 0:
                self._close_scene(draft, scene, scene_actions, scene_start, arbitration.constraints)
                scene_actions = []
                break

            if self._calm_exhausted(draft, scene_actions):
                self._close_scene(draft, scene, scene_actions, scene_start, arbitration.constraints)
                scene_actions = []
                break
            word_count = draft.word_count()
            natural_break = step.action.category != last_category or is_movement(step.action.category)
            last_category = step.action.category
            if word_count >= self._bundle.meta.max_words:
                self._close_scene(draft, scene, scene_actions, scene_start, arbitration.constraints)
                scene_actions = []
                break
            if word_count >= self._bundle.meta.target_words and natural_break:
                self._close_scene(draft, scene, scene_actions, scene_start, arbitration.constraints)
                scene_actions = []
                break
            if self._scene_limit_reached(scene_actions) or self._narrative.scenes.check_completion(
                scene, scene_actions, self._board
            ):
                old_location = scene.location
                self._close_scene(draft, scene, scene_actions, scene_start, arbitration.constraints)
                scene_actions = []
                if scene_count >= max_scenes and draft.word_count() >= self._minimum_words():
                    break
                new_location = self._board.location(protagonist)
                if new_location and new_location != old_location:
                    draft.add_scene(
                        self._expression.scene_transition(new_location, self._world.time.time_period(), old_location)
                    )
                    transition_index = len(draft.blocks) - 1
                    frame_revisit = False
                    frame_bare = True
                self._refresh_situation(protagonist)
                if self._settled(draft) or self._simulated_ready(draft, protagonist, arbitration.dominant):
                    break
                scene = self._narrative.scenes.plan_scene(
                    chapter_no,
                    protagonist,
                    arbitration.dominant,
                    self._release_due and not self._release_planned and scene_count + 1 >= 2,
                    beat=self._current_beat(protagonist),
                    situation=self._situation,
                )
                if self.source == "outline":
                    self._board.set("current_beat_action", scene.primary_action)
                self._register_commitment(scene)
                self._scene_props = self._context.props.snapshot()
                if scene.release:
                    self._release_planned = True
                scene_framed = False
                scene_count += 1
                scene_start = len(draft.blocks)
                continue
        if scene_actions:
            self._close_scene(draft, scene, scene_actions, scene_start, arbitration.constraints)
        return draft

    def _run_multi_pov(
        self,
        chapter_no: int,
        draft: ChapterDraft,
        forced_action_id: str | None,
    ) -> ChapterDraft:
        for _ in range(self._context.tuning.scene.max_pov_blocks):
            if self._context.stop.is_set():
                break
            protagonist = self._pov.select(chapter_no)
            block = self._run_pov_block(chapter_no, protagonist, forced_action_id)
            forced_action_id = None
            if not block.blocks:
                break
            if draft.blocks:
                draft.add_pov(self._pov.marker)
            draft.blocks.extend(block.blocks)
            draft.actions.extend(block.actions)
            draft.events.extend(block.events)
            draft.scenes.extend(block.scenes)
            draft.duration += block.duration
            self._pov.record(protagonist, chapter_no)
            if draft.word_count() >= self._bundle.meta.target_words:
                break
        return draft

    def _run_pov_block(self, chapter_no: int, protagonist: str, forced_action_id: str | None) -> ChapterDraft:
        self._context.simulation.set_active_character(protagonist)
        draft = ChapterDraft()
        self._goals.activate(protagonist, self._board.scene())
        arbitration = self._goals.arbitrate(protagonist)
        self._board.set("arbitration", arbitration.to_dict())
        self._refresh_situation(protagonist)
        if self.source == "simulated":
            self._active_outline = None
        else:
            self._active_outline = OutlinePlanner(self._bundle, self._board).plan(
                chapter_no,
                protagonist,
                arbitration.dominant,
                self._release_due and not self._release_planned,
            )
        scene = self._narrative.scenes.plan_scene(
            chapter_no,
            protagonist,
            arbitration.dominant,
            self._release_due and not self._release_planned,
            beat=self._current_beat(protagonist),
            situation=self._situation,
        )
        if self.source == "outline":
            self._board.set("current_beat_action", scene.primary_action)
        self._register_commitment(scene)
        self._scene_props = self._context.props.snapshot()
        if scene.release:
            self._release_planned = True
        frame_prefix = ""
        frame_revisit: bool | None = None
        frame_bare = False
        if not self._opening_hook:
            hook = self._expression.opening_hook(chapter_no, scene.goal, scene.obstacle)
            if hook:
                self._opening_hook = hook
                frame_prefix = f"{hook}\n\n"
        scene_actions: list[ActionResult] = []
        scene_framed = False
        for _ in range(self._context.tuning.scene.max_pov_actions):
            if self._context.stop.is_set():
                break
            if not scene_framed:
                current_location = self._board.location(protagonist)
                if current_location:
                    scene.location = current_location
                draft.add_scene(self._framed_scene(scene, frame_prefix, frame_revisit, frame_bare))
                frame_revisit = None
                frame_bare = False
                scene_framed = True
            prefer = self._situation.category if self._situation is not None and not scene_actions else ""
            step = self._executor.execute(
                chapter_no,
                protagonist,
                arbitration,
                forced_action_id,
                prefer_category=prefer,
            )
            forced_action_id = None
            draft.add_action(step.action, step.paragraph)
            for note in step.notes:
                draft.add_note(note)
            draft.events.extend(step.events)
            draft.duration += step.ticks
            scene_actions.append(step.action)
            if len(scene_actions) == 1:
                new_location = self._board.location(protagonist)
                if new_location and new_location != scene.location:
                    scene.location = new_location
                    draft.blocks[0] = DraftBlock(
                        "scene",
                        self._expression.scene_frame(scene, self._world.time.time_period()),
                    )
            scene.tension_curve.append(round(float(self._board.get("scene.tension", 0.5) or 0.5), 3))
            scene.tick_end = self._board.sim_tick()
            arbitration = self._goals.arbitrate(protagonist)
            location = self._board.location(protagonist)
            if len(scene_actions) > 1 and location and location != scene.location:
                break
            if self._board.is_dead(protagonist) or int(self._board.current(protagonist).get("hp", 100) or 0) <= 0:
                break
            if self._scene_limit_reached(scene_actions) or self._narrative.scenes.check_completion(
                scene, scene_actions, self._board
            ):
                break
            if len(draft.blocks) >= self._pov.min_paragraphs:
                break
        if scene_actions:
            self._close_scene(draft, scene, scene_actions, 0, arbitration.constraints)
        self._context.simulation.set_active_character("")
        self._active_outline = self._outline
        return draft

    def _calm_exhausted(self, draft: ChapterDraft, actions: list[ActionResult]) -> bool:
        """平静局势下缩短单场长度，避免无事的拖沓。"""
        if self.source not in {"situation", "simulated"} or self._situation is None:
            return False
        if self._situation.kind != KIND_CALM or len(actions) < 6:
            return False
        return draft.word_count() >= int(self._minimum_words() * 0.75)

    def _register_commitment(self, scene: Scene) -> None:
        if self.source == "simulated":
            register_commitment(self._board, scene)

    def _scene_limit_reached(self, actions: list[ActionResult]) -> bool:
        """纯模拟下单场动作达到上限时切场。"""
        if self.source != "simulated":
            return False
        return len(actions) >= self._bundle.narrative.scene_settings.simulated_scene_actions

    def _simulated_ready(self, draft: ChapterDraft, protagonist: str, dominant: Goal | None) -> bool:
        """主导目标到达里程碑且篇幅足够，或主角无法继续时结束本章。"""
        if self.source != "simulated":
            return False
        if int(self._board.current(protagonist).get("hp", 100) or 0) <= 20:
            return True
        if dominant is None or not self._goals.milestone(protagonist, dominant.id):
            return False
        ratio = self._bundle.narrative.scene_settings.simulated_min_ratio
        if draft.word_count() < int(self._minimum_words() * ratio):
            return False
        self._board.set_flag("goal_milestone", True)
        return True

    def _settled(self, draft: ChapterDraft) -> bool:
        """局势回到平静且字数足够时收束本章。"""
        return (
            self.source in {"situation", "simulated"}
            and self._situation is not None
            and self._situation.kind == KIND_CALM
            and draft.word_count() >= self._minimum_words()
        )

    def _minimum_words(self) -> int:
        recipe = self._bundle.recipe
        return max(
            int(self._bundle.meta.min_words),
            int(recipe.pace.words * recipe.pace.min_words_ratio),
        )

    def _framed_scene(
        self,
        scene: Scene,
        prefix: str,
        revisit: bool | None = None,
        bare: bool = False,
    ) -> str:
        frame = self._expression.scene_frame(scene, self._world.time.time_period(), revisit, bare)
        return f"{prefix}{frame}" if prefix else frame

    def _close_scene(
        self,
        draft: ChapterDraft,
        scene: Scene,
        actions: list[ActionResult],
        start: int,
        constraints: list[Goal],
    ) -> None:
        for action in actions:
            action.scene["scene_id"] = scene.scene_id
            action.metadata["release"] = scene.release
        if scene.release:
            self._released = True
        scene.turn = self._narrative.scenes.pick_turn(scene, actions, self._board)
        self._narrative.scenes.write_exit(scene, actions, self._board)
        if self.source == "simulated":
            resolve_commitment(self._board, scene, self._narrative.scenes.outcome(scene, actions))
        close_blocks = [DraftBlock("scene", text) for text in self._expression.scene_close(scene)]
        first_action = len(draft.actions) - len(actions)
        texts = {block.action_index: block.text for block in draft.action_blocks(start)}
        action_paragraphs = [texts.get(first_action + index, "") for index in range(len(actions))]
        frame = draft.blocks[start].text if start < len(draft.blocks) and draft.blocks[start].kind == "scene" else ""
        notes = [block.text for block in draft.blocks[start:] if block.kind == "note"]
        close_texts = [block.text for block in close_blocks]
        recent_phrases = [
            block.text[-120:]
            for block in draft.blocks[max(0, start - 6) : start]
            if block.kind in {"action", "rendered"} and block.text
        ]

        template_text = "\n\n".join(item for item in [frame, *action_paragraphs, *close_texts] if item)
        outline = self._active_outline
        beat = (
            next(
                (item for item in outline.beats if item.index == scene.beat_index),
                None,
            )
            if outline
            else None
        )
        brief = self._briefing.build(scene, beat, outline, recent_phrases)
        scene_warnings: list[str] = []
        scene_repairs: list[str] = []
        if self._ab_mode:
            variants = self._expression.compare_scene(
                scene,
                actions,
                action_paragraphs,
                constraints,
                recent_phrases=recent_phrases,
                frame=frame,
                close=close_texts,
                brief=brief,
            )
            self._record_variants(scene, actions, variants)
            llm_text = variants.get("llm")
            error = variants.get("llm_error")
        else:
            result = self._expression.render_scene(
                scene,
                actions,
                action_paragraphs,
                constraints,
                recent_phrases=recent_phrases,
                frame=frame,
                close=close_texts,
                brief=brief,
            )
            llm_text = result.text if result.source == "llm" else None
            error = result.error
            scene_warnings = list(result.warnings)
            scene_repairs = list(result.repairs)

        if llm_text:
            diagnosis = self._diagnose(scene, actions, llm_text, close_texts)
            if diagnosis is not None and self._expression.can_rewrite:
                llm_text, diagnosis = self._repair_scene(
                    scene,
                    actions,
                    action_paragraphs,
                    constraints,
                    recent_phrases,
                    frame,
                    close_texts,
                    diagnosis,
                    llm_text,
                    brief,
                )
            self._record_diagnosis(diagnosis)
            draft.replace_scene(start, llm_text, notes)
            self._context.render_stats.record("llm")
        else:
            template_text = "\n\n".join(item for item in [frame, *action_paragraphs, *close_texts] if item)
            self._record_diagnosis(self._diagnose(scene, actions, template_text, close_texts))
            self._context.render_stats.record("template", error)
            if error:
                self._context.emit(
                    "render.fallback",
                    {
                        "chapter": scene.chapter,
                        "scene_id": scene.scene_id,
                        "error": error,
                        "stats": self._context.render_stats.to_dict(),
                    },
                )
            draft.blocks.extend(close_blocks)
        final_text = llm_text if llm_text else template_text
        self._context.props.move_with(scene.protagonist, scene.location, scene.scene_id, scene.chapter)
        self._context.props.apply_text(final_text, scene, self._context.names, scene.protagonist)
        self._advance_beat(scene, actions)
        props_after = self._context.props.snapshot()
        self._scene_reports.append(
            {
                "scene_id": scene.scene_id,
                "location": scene.location,
                "beat_index": scene.beat_index,
                "beat_goal": beat.goal if beat else scene.goal,
                "time": self._context.clock.marker(self._context.clock.now(), scene.location),
                "source": "llm" if llm_text else "template",
                "error": error,
                "actions": [action.action_id for action in actions],
                "props_before": self._scene_props,
                "props_after": props_after,
                "world_events": brief.world_events,
                "npc_voices": brief.npc_voices,
                "overheard": brief.overheard,
                "warnings": scene_warnings,
                "constraint_repairs": scene_repairs,
            }
        )
        draft.scenes.append(
            {
                "scene_id": scene.scene_id,
                "location": scene.location,
                "goal": scene.goal,
                "obstacle": scene.obstacle,
                "turn": scene.turn,
                "exit": scene.exit,
                "situation": scene.situation,
                "text": final_text,
                "action_ids": [action.action_id for action in actions],
                "release": scene.release,
                "beat_index": scene.beat_index,
                "beat_goal": beat.goal if beat else scene.goal,
                "time": self._context.clock.marker(self._context.clock.now(), scene.location),
                "props": self._context.props.prompt_lines(),
                "warnings": scene_warnings,
                "constraint_repairs": scene_repairs,
            }
        )

    def _current_beat(self, protagonist: str) -> Any:
        outline = self._active_outline
        if outline is None or self._planner is None:
            return None
        beat = outline.current()
        if beat is None:
            beat = self._planner.extend(outline, protagonist, self._dominant)
            self._board.set("current_outline", outline.to_dict())
        return beat

    def _refresh_situation(self, protagonist: str, probe: bool = False) -> None:
        if self.source == "outline":
            self._situation = None
            return
        floor = int(
            self._board.get(
                "chapter_end_tick",
                self._board.sim_tick() - self._bundle.narrative.scene_settings.situation_probe_ticks * 2,
            )
            or 0
        )
        situation = build_situation(self._context, protagonist, floor)
        if probe and situation.kind in {KIND_CALM, KIND_COST}:
            situation = self._probe_situation(protagonist, floor)
        self._situation = situation
        self._board.set("situation.kind", situation.kind)
        self._board.set("situation.category", situation.category)
        self._board.set("situation.actor", situation.actor)
        self._board.set("situation.data", situation.to_dict())
        scene_state = dict(self._board.scene())
        scene_state["situation_kind"] = situation.kind
        scene_state["situation_category"] = situation.category
        scene_state["situation_actor"] = situation.actor
        scene_state["target"] = situation.actor
        self._board.set("scene", scene_state)

    def _probe_situation(self, protagonist: str, floor: int) -> Situation:
        settings = self._bundle.narrative.scene_settings
        if self.source == "simulated":
            situation = build_situation(self._context, protagonist, floor)
            for _ in range(settings.situation_scan_ticks):
                self._advance_world(1)
                situation = build_situation(self._context, protagonist, floor)
                if situation.kind not in {KIND_CALM, KIND_COST}:
                    return situation
            return situation
        self._advance_world(settings.situation_probe_ticks)
        return build_situation(self._context, protagonist, floor)

    def _advance_world(self, ticks: int) -> None:
        if self._context.simulation is not None:
            self._context.simulation.tick(ticks)
        else:
            self._world.tick(ticks)

    def _advance_beat(self, scene: Scene, actions: list[ActionResult]) -> None:
        outline = self._active_outline
        if outline is None:
            return
        beat = next((item for item in outline.beats if item.index == scene.beat_index), None)
        if beat is None:
            return
        primary_used = any(action.action_id == beat.primary_action for action in actions)
        moved = any(is_movement(action.category) for action in actions)
        changed = self._scene_props != self._context.props.snapshot()
        beat.completed = True
        beat.stalled = not (primary_used or moved or changed or len(actions) >= 5)
        self._board.set("current_outline", outline.to_dict())
        self._scene_props = self._context.props.snapshot()

    def _diagnose(
        self,
        scene: Scene,
        actions: list[ActionResult],
        text: str,
        close: list[str],
    ) -> SceneDiagnosis | None:
        if not self._context.tuning.diagnosis.enabled:
            return None
        return self._diagnosis.diagnose(scene, actions, text, close)

    def _repair_scene(
        self,
        scene: Scene,
        actions: list[ActionResult],
        paragraphs: list[str],
        constraints: list[Goal],
        recent_phrases: list[str],
        frame: str,
        close: list[str],
        diagnosis: SceneDiagnosis,
        text: str,
        brief: Any = None,
    ) -> tuple[str, SceneDiagnosis]:
        tuning = self._context.tuning.diagnosis
        if self._repair_budget <= 0 or not diagnosis.should_repair(tuning.min_severity, self._repair_budget):
            return text, diagnosis
        result = self._expression.render_scene(
            scene,
            actions,
            paragraphs,
            constraints,
            recent_phrases=recent_phrases,
            frame=frame,
            close=close,
            diagnosis=[problem.to_dict() for problem in diagnosis.problems],
            brief=brief,
        )
        if result.source != "llm" or not result.text:
            return text, diagnosis
        after = self._diagnose(scene, actions, result.text, close)
        if after is None or after.total_severity >= diagnosis.total_severity:
            return text, diagnosis
        diagnosis.repaired = True
        diagnosis.after = after.total_severity
        diagnosis.applied = "rewrite_scene"
        self._repair_budget -= 1
        return result.text, diagnosis

    def _record_diagnosis(self, diagnosis: SceneDiagnosis | None) -> None:
        if diagnosis is not None:
            self._scene_diagnoses.append(diagnosis.to_dict())

    def _record_variants(self, scene: Scene, actions: list[ActionResult], variants: dict[str, str]) -> None:
        history = list(self._board.get("render_variants", []) or [])
        history.append(
            {
                "scene_id": scene.scene_id,
                "chapter": scene.chapter,
                "variants": variants,
                "actions": [action.to_dict() for action in actions],
                "facts": {
                    "location": scene.location,
                    "participants": list(scene.participants),
                },
                "intensity": round(float(self._board.get("scene.tension", 0.5) or 0.5) * 100),
            }
        )
        self._board.set("render_variants", history[-50:])

    def _save_pending(
        self,
        chapter_no: int,
        protagonist: str,
        draft: ChapterDraft,
        scene: Scene,
        scene_actions: list[ActionResult],
        scene_count: int,
        scene_start: int,
    ) -> None:
        self._board.set(
            "pending_chapter",
            {
                "chapter_no": chapter_no,
                "protagonist": protagonist,
                "draft": draft.to_dict(),
                "scene": scene.to_dict(),
                "scene_actions": [action.to_dict() for action in scene_actions],
                "scene_count": scene_count,
                "scene_start": scene_start,
            },
        )
        self._context.persist()

    def _finish(self, chapter_no: int, draft: ChapterDraft) -> Chapter:
        hook = self._expression.chapter_hook(chapter_no)
        if hook:
            draft.add_scene(hook)
            self._closing_hook = hook
        chapter = self._assembler.assemble(chapter_no, draft)
        chapter.outline = self._outline.to_dict() if self._outline else None
        chapter.report = build_chapter_report(
            chapter,
            self._scene_reports,
            chapter.actions,
            self._context.props.snapshot(),
            chapter.outline,
        )
        chapter.market = {
            "opening_hook": bool(self._opening_hook),
            "closing_hook": bool(self._closing_hook),
            "release": self._released,
        }
        self._context.chapters.append(chapter)
        self._board.set("total_words", int(self._board.get("total_words", 0) or 0) + chapter.word_count)
        self._board.set("chapter_duration", draft.duration)
        self._board.set("chapter_end_tick", int(self._board.sim_tick()))
        self._board.set(f"diagnoses.{chapter_no}", self._scene_diagnoses)
        if self.source != "simulated":
            self._beats.record(chapter_no, self._released)
        self._context.persist()
        self._context.evaluate(chapter)
        self._context.emit("render.summary", self._context.render_stats.to_dict())
        return chapter

    def _recall_memories(self, protagonist: str, scene_state: dict[str, Any], draft: ChapterDraft) -> None:
        hits = self._memory.match(protagonist, scene_state)
        flashbacks: list[str] = []
        for hit in hits:
            self._memory.recall(protagonist, hit.entry.memory_id)
            effects = hit.entry.effects or {}
            if "raise_goal_urgency" in effects.get("on_trigger", []):
                self._goals.adjust_urgency(
                    str(effects.get("goal_id", "")),
                    float(effects.get("urgency_delta", 0) or 0),
                    protagonist,
                )
            if "insert_flashback" in effects.get("on_trigger", []):
                flashbacks.append(hit.entry.content)
            self._context.emit(
                "memory.triggered",
                {"memory_id": hit.entry.memory_id, "score": hit.score, "reasons": hit.reasons},
            )
        if flashbacks:
            draft.add_scene("他想起：" + "；".join(item.rstrip("。") for item in flashbacks) + "。")

    def _apply_hidden_rule_consequences(self, chapter_no: int, draft: ChapterDraft) -> None:
        for rule in self._bundle.narrative.hidden_rules:
            consequence = rule.consequence_if_not_discovered or {}
            at_chapter = int(consequence.get("at_chapter", 0) or 0)
            if not at_chapter or chapter_no < at_chapter:
                continue
            if self._board.flag(f"{rule.id}_discovered") or self._board.flag(f"{rule.id}_consequence_applied"):
                continue
            self._board.set_flag(f"{rule.id}_consequence_applied", True)
            self._board.set_flag(f"{rule.id}_consequence", True)
            event = str(consequence.get("event", "") or "")
            if event:
                draft.add_scene(f"……{event}。")

    def _handle_instance_cycle(self, chapter_no: int) -> str:
        if not self._bundle.meta.instance_mode or not self._bundle.instances:
            return ""
        protagonist = self._bundle.meta.protagonist
        current = self._narrative.current_instance()
        if current and self._narrative.is_instance_complete():
            result = "failed" if self._board.flag("instance_failed") else "success"
            reward = self._narrative.settle_instance(current, result)
            self._board.set(f"characters.{protagonist}.current.location", self._bundle.meta.hub_location)
            self._board.delete("instance")
            self._board.delete("instance.locations")
            return f"结算完成，获得 {reward.get('points', 0)} 分。"
        if current is None:
            difficulty = self._narrative.next_instance_difficulty()
            history = [str(item.get("instance_id", "")) for item in self._board.get("instance_history", []) or []]
            instance = self._narrative.generate_instance(difficulty, history)
            if instance:
                self._narrative.enter_instance(instance)
                return f"进入实例 · {instance.get('instance_name', '')}"
        return ""
