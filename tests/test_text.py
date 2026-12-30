from __future__ import annotations

from novel_engine.core.text import clean_text, split_long_paragraph


def test_split_long_paragraph_keeps_sentences() -> None:
    text = "第一句。" * 100
    chunks = split_long_paragraph(text, 50)
    assert len(chunks) > 1
    assert all(len(chunk) <= 50 for chunk in chunks)
    assert "".join(chunks) == text


def test_clean_text_dedupes_sentences() -> None:
    assert clean_text("他推开门。他推开门。雨很大。") == "他推开门。雨很大。"


def test_split_long_paragraph_keeps_quotes() -> None:
    text = "他说：“" + "这是一段很长的话。" * 10 + "”然后离开。"
    chunks = split_long_paragraph(text, 40)
    assert chunks
    assert all(chunk.count("“") == chunk.count("”") for chunk in chunks)
