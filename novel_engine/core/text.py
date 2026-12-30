"""文本处理工具：字数统计、段落切分、句子切分与清洗。"""

from __future__ import annotations

import re

_CJK = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")
_LATIN_WORD = re.compile(r"[A-Za-z0-9]+")
_WHITESPACE = re.compile(r"[ \t\u3000]+")
_MULTI_PUNCT = re.compile(r"([。！？；，、])\1+")


def count_words(text: str) -> int:
    """中文字符按字计数，连续拉丁字母或数字按一个词计数。"""
    return len(_CJK.findall(text)) + len(_LATIN_WORD.findall(text))


def repetition_ratio(text: str, size: int = 8) -> float:
    """重复 n-gram 占全部 n-gram 的比例，用于检测套话与复读。"""
    compact = "".join(text.split())
    if len(compact) < size * 3:
        return 0.0
    shingles = [compact[index : index + size] for index in range(len(compact) - size + 1)]
    return 1.0 - len(set(shingles)) / len(shingles)


def clean_text(text: str) -> str:
    text = _WHITESPACE.sub(" ", text)
    text = _MULTI_PUNCT.sub(r"\1", text)
    text = re.sub(r"\s+([，。！？；：、])", r"\1", text)
    text = re.sub(r"([，。！？；：、])\s+", r"\1", text)
    text = dedupe_sentences(text)
    return text.strip()


def dedupe_sentences(text: str) -> str:
    """去掉同一段落内完全重复的句子，保留第一次出现。"""
    seen: set[str] = set()
    result: list[str] = []
    for sentence in split_sentences(text):
        key = sentence.strip()
        if not key:
            continue
        if key in seen:
            continue
        seen.add(key)
        result.append(sentence)
    return "".join(result)


def paragraphs(text: str) -> list[str]:
    return [item.strip() for item in re.split(r"\n\s*\n", text) if item.strip()]


def split_long_paragraph(text: str, max_length: int) -> list[str]:
    """按句子边界把超长段落拆成多个短段落，引号内的内容不拆开。"""
    if len(text) <= max_length:
        return [text]
    chunks: list[str] = []
    current = ""
    depth = 0
    for sentence in split_sentences(text):
        if depth == 0 and current and len(current) + len(sentence) > max_length:
            chunks.append(current)
            current = ""
        current += sentence
        depth += sentence.count("“") - sentence.count("”")
    if current:
        chunks.append(current)
    return chunks


def split_sentences(text: str) -> list[str]:
    parts = re.findall(r"[^。！？!?]+[。！？!?]?", text)
    return [part for part in parts if part.strip()]


def clip(text: str, length: int) -> str:
    plain = "".join(text.split())
    return plain if len(plain) <= length else plain[:length] + "…"


def format_time(day: int, phase: str) -> str:
    return f"第{day}天·{phase}"


def tone_for_intensity(intensity: int) -> str:
    if intensity < 35:
        return "平缓"
    if intensity < 55:
        return "从容"
    if intensity < 72:
        return "紧张"
    if intensity < 86:
        return "激烈"
    return "炽烈"
