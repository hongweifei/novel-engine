"""章节装配：块序列合并为段落，编织、定稿与导出。"""

from __future__ import annotations

from novel_engine.config.repository import ConfigBundle
from novel_engine.core.models import Chapter
from novel_engine.core.text import clean_text, count_words, split_long_paragraph
from novel_engine.orchestration.context import EngineContext
from novel_engine.orchestration.draft import ChapterDraft, group_blocks
from novel_engine.orchestration.locate import locate_scenes


class ChapterAssembler:
    def __init__(self, context: EngineContext) -> None:
        self._context = context
        self._bundle = context.bundle
        self._board = context.blackboard
        self._narrative = context.narrative
        self._expression = context.expression

    def assemble(self, chapter_no: int, draft: ChapterDraft) -> Chapter:
        paragraphs = group_blocks(draft.blocks, self._context.tuning.assembly.max_group)
        if not paragraphs:
            location = next(iter(self._bundle.world.world_map.locations), "")
            paragraphs = [self._expression.render_fallback(location)]
        paragraphs = [clean_text(item) for item in paragraphs]
        paragraphs = [
            chunk
            for item in paragraphs
            for chunk in split_long_paragraph(item, self._context.tuning.assembly.max_paragraph)
        ]
        paragraphs = [item for item in paragraphs if item]
        paragraphs = self._expression.weave(paragraphs, draft.actions)
        text = "\n\n".join(paragraphs)
        arc = self._narrative.get_current_arc()
        return Chapter(
            number=chapter_no,
            title=f"{arc.name if arc else self._bundle.meta.name} · 第{chapter_no}章",
            text=text,
            word_count=count_words(text),
            phase=str(self._board.get("narrative_phase", "")),
            arc=arc.id if arc else "",
            intensity=self._narrative.get_chapter_intensity(),
            actions=[action.to_dict() for action in draft.actions],
            memories=list(draft.memories),
            events=list(draft.events),
            scenes=locate_scenes(text, draft.scenes),
        )

    @staticmethod
    def export(
        chapters: list[Chapter],
        meta: dict,
        bundle: ConfigBundle,
        style: str,
        format: str,
    ) -> tuple[str, str]:
        safe_title = "".join(char for char in meta["title"] if char not in '\\/:*?"<>|')
        if format == "txt":
            lines = [meta["title"], bundle.meta.name, ""]
            for chapter in chapters:
                lines.append(f"第{chapter.number}章 {chapter.title}")
                lines.append("")
                lines.append(chapter.text)
                lines.append("")
            return "\n".join(lines), f"{safe_title}.txt"
        lines = [f"# {meta['title']}", "", f"> {bundle.meta.name} · {style}", ""]
        for chapter in chapters:
            lines.append(f"## 第{chapter.number}章 {chapter.title}")
            lines.append("")
            lines.append(chapter.text)
            lines.append("")
        return "\n".join(lines), f"{safe_title}.md"
