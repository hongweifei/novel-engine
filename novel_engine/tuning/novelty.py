"""模板与词库的新颖度打分。用近期文本的 n-gram 重叠衡量重复，替代硬窗口。"""

from __future__ import annotations

from novel_engine.tuning.schemas import NoveltyTuning


class NoveltyScorer:
    def __init__(self, tuning: NoveltyTuning) -> None:
        self._tuning = tuning
        self._window = tuning.window
        self._recent: list[str] = []
        self._recent_ids: list[str] = []
        self._recent_grams: list[set[str]] = []

    def set_window(self, window: int) -> None:
        self._window = max(1, int(window))
        self._trim()

    @property
    def window(self) -> int:
        return self._window

    def score(self, text: str) -> float:
        if not self._recent_grams or not text:
            return 1.0
        current = _ngrams(text, self._tuning.ngram_size)
        if not current:
            return 1.0
        overlap = 0.0
        for other in self._recent_grams:
            if not other:
                continue
            overlap = max(overlap, len(current & other) / len(current))
        return max(0.0, 1.0 - overlap)

    def is_recent(self, template_id: str) -> bool:
        return template_id in self._recent_ids

    def observe(self, text: str, template_id: str | None = None) -> None:
        if text:
            self._recent.append(text)
            self._recent_grams.append(_ngrams(text, self._tuning.ngram_size))
        if template_id:
            self._recent_ids.append(template_id)
        self._trim()

    def _trim(self) -> None:
        if len(self._recent) > self._window:
            self._recent = self._recent[-self._window :]
            self._recent_grams = self._recent_grams[-self._window :]
        if len(self._recent_ids) > self._window:
            self._recent_ids = self._recent_ids[-self._window :]


def _ngrams(text: str, size: int) -> set[str]:
    compact = "".join(text.split())
    if len(compact) < size:
        return {compact} if compact else set()
    return {compact[index : index + size] for index in range(len(compact) - size + 1)}
