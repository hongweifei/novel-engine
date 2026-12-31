"""虚拟读者：按读者画像评论章节，输出追读意愿、弃书点与评论。"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from novel_engine.config.schemas import LLMConfig
from novel_engine.core.models import Chapter
from novel_engine.expression.llm_renderer import request_text, require_structured
from novel_engine.tuning.schemas import ReaderTuning


@dataclass
class ReaderProfile:
    id: str
    name: str
    preferences: list[str] = field(default_factory=list)
    tolerance: dict[str, float] = field(default_factory=dict)
    voice: str = ""


@dataclass
class ReaderReview:
    reader_id: str
    reader_name: str
    score: float = 0.0
    would_read_next: bool = False
    drop_point: str = ""
    expectation: str = ""
    comment: str = ""
    evidence: str = ""
    scene_id: str = ""
    error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "reader_id": self.reader_id,
            "reader_name": self.reader_name,
            "score": round(self.score, 2),
            "would_read_next": self.would_read_next,
            "drop_point": self.drop_point,
            "expectation": self.expectation,
            "comment": self.comment,
            "evidence": self.evidence,
            "scene_id": self.scene_id,
            "error": self.error,
        }


@dataclass
class ReaderReport:
    chapter: int
    reviews: list[ReaderReview] = field(default_factory=list)

    @property
    def valid(self) -> list[ReaderReview]:
        return [review for review in self.reviews if not review.error]

    @property
    def average_score(self) -> float:
        values = [review.score for review in self.valid]
        return round(sum(values) / len(values), 2) if values else 0.0

    @property
    def retention_rate(self) -> float:
        values = [review.would_read_next for review in self.valid]
        return round(sum(1 for value in values if value) / len(values), 3) if values else 0.0

    @property
    def drop_points(self) -> dict[str, int]:
        counter = Counter(review.drop_point[:40] for review in self.valid if review.drop_point)
        return dict(counter.most_common(5))

    @property
    def summary(self) -> str:
        comments = [review.comment for review in self.valid if review.comment]
        return " / ".join(comments[:3])

    def guidance(self) -> list[dict[str, Any]]:
        if not self.valid:
            return []
        parts = [f"读者平均分 {self.average_score}，追读率 {self.retention_rate}"]
        if self.drop_points:
            parts.append(
                "主要弃书点：" + "；".join(f"{point}（{count}人）" for point, count in self.drop_points.items())
            )
        if self.summary:
            parts.append("评论：" + self.summary[:160])
        return [{"type": "reader_note", "text": "。".join(parts)[:260]}]

    def to_dict(self) -> dict[str, Any]:
        return {
            "chapter": self.chapter,
            "average_score": self.average_score,
            "retention_rate": self.retention_rate,
            "drop_points": self.drop_points,
            "summary": self.summary,
            "reviews": [review.to_dict() for review in self.reviews],
        }


def default_profiles() -> list[ReaderProfile]:
    return [
        ReaderProfile(
            id="binge",
            name="追更党",
            preferences=["快节奏", "强钩子", "少注水"],
            tolerance={"repetition": 0.1, "pacing": 0.15, "logic": 0.4},
            voice="说话短，先问下一章什么时候更。",
        ),
        ReaderProfile(
            id="commuter",
            name="通勤读者",
            preferences=["轻松", "信息密度适中", "不费脑"],
            tolerance={"repetition": 0.2, "pacing": 0.3, "logic": 0.25},
            voice="手机上看，讨厌长段环境描写。",
        ),
        ReaderProfile(
            id="detail",
            name="细节党",
            preferences=["逻辑自洽", "伏笔回收", "人物动机"],
            tolerance={"repetition": 0.15, "pacing": 0.4, "logic": 0.1},
            voice="会回翻，抓到矛盾就弃。",
        ),
    ]


def apply_reader_tolerance(profiles: list[ReaderProfile], factor: float) -> list[ReaderProfile]:
    factor = max(0.5, min(2.0, factor))
    for profile in profiles:
        profile.tolerance = {
            key: round(max(0.0, min(1.0, value * factor)), 3) for key, value in profile.tolerance.items()
        }
    return profiles


def load_profiles(path: Path) -> list[ReaderProfile]:
    path = Path(path)
    if not path.exists():
        return default_profiles()
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default_profiles()
    rows = payload.get("readers") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        return default_profiles()
    profiles: list[ReaderProfile] = []
    for row in rows:
        if not isinstance(row, dict) or not row.get("id") or not row.get("name"):
            continue
        profiles.append(
            ReaderProfile(
                id=str(row["id"]),
                name=str(row["name"]),
                preferences=[str(item) for item in row.get("preferences", []) or []],
                tolerance={str(key): float(value) for key, value in (row.get("tolerance") or {}).items()},
                voice=str(row.get("voice", "")),
            )
        )
    return profiles or default_profiles()


class VirtualReader:
    def __init__(
        self,
        config: LLMConfig,
        tuning: ReaderTuning,
        profile: ReaderProfile,
        client: httpx.Client | None = None,
    ) -> None:
        require_structured(config)
        self._model = config.get_model(tuning.model or None)
        self._tuning = tuning
        self._profile = profile
        self._client = client or httpx.Client(timeout=tuning.timeout)

    def review(self, chapter: Chapter, genre: str) -> ReaderReview:
        review = ReaderReview(reader_id=self._profile.id, reader_name=self._profile.name)
        prompt = self._prompt(chapter, genre)
        try:
            content = request_text(
                self._client,
                self._model,
                prompt,
                temperature=self._tuning.temperature,
                thinking=self._tuning.thinking,
            )
        except Exception as exc:
            review.error = str(exc)
            return review
        payload = _parse_json(content)
        if payload is None:
            review.error = "读者响应不是合法 JSON"
            return review
        review.score = max(0.0, min(100.0, float(payload.get("score", 0) or 0)))
        review.would_read_next = bool(payload.get("would_read_next", False))
        review.drop_point = str(payload.get("drop_point", ""))[:120]
        review.expectation = str(payload.get("expectation", ""))[:120]
        review.comment = str(payload.get("comment", ""))[:200]
        review.evidence = str(payload.get("evidence", ""))[:120]
        review.scene_id = str(payload.get("scene_id", ""))[:64]
        return review

    def _prompt(self, chapter: Chapter, genre: str) -> str:
        preferences = "、".join(self._profile.preferences) or "没有特别偏好"
        tolerance = "、".join(f"{key}={value}" for key, value in self._profile.tolerance.items()) or "没有特别容忍项"
        return (
            f"你是网络小说读者「{self._profile.name}」。\n"
            f"你的偏好：{preferences}。\n"
            f"你的容忍度：{tolerance}。\n"
            f"你的说话方式：{self._profile.voice or '按正常读者口吻'}。\n\n"
            f"你正在追更《{genre}》第 {chapter.number} 章，标题是「{chapter.title}」。\n"
            f"正文：\n{chapter.text}\n\n"
            "读完以后：\n"
            "1. 给出 0 到 100 的阅读评分。\n"
            "2. 判断你会不会点下一章。\n"
            "3. 指出最想弃书的位置，引用原文或段落。\n"
            "4. 指出你最期待下一章发生什么。\n"
            "5. 用第一人称写一条 80 字以内的评论，必须引用一处原文证据。\n"
            "只输出 JSON："
            '{"score":0,"would_read_next":false,"drop_point":"","expectation":"","comment":"","evidence":""}\n'
        )


class ReaderPanel:
    def __init__(
        self,
        config: LLMConfig,
        tuning: ReaderTuning,
        profiles: list[ReaderProfile] | None = None,
        client: httpx.Client | None = None,
    ) -> None:
        self._tuning = tuning
        self._model_name = config.get_model(tuning.model or None).model
        self._profiles = (profiles or default_profiles())[: tuning.budget]
        self._readers = [VirtualReader(config, tuning, profile, client=client) for profile in self._profiles]

    @property
    def model_name(self) -> str:
        return self._model_name

    def run(self, chapter: Chapter, genre: str) -> ReaderReport:
        report = ReaderReport(chapter=chapter.number)
        for reader in self._readers:
            report.reviews.append(reader.review(chapter, genre))
        self._apply_calibration(report)
        return report

    def _apply_calibration(self, report: ReaderReport) -> None:
        offset = self._tuning.calibration
        if offset == 0:
            return
        for review in report.reviews:
            if review.error:
                continue
            review.score = max(0.0, min(100.0, review.score + offset))
            if offset > 0 and review.score >= 50:
                review.would_read_next = True


def _parse_json(text: str) -> dict[str, Any] | None:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.strip("`")
        if stripped.startswith("json"):
            stripped = stripped[4:]
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        value = json.loads(stripped[start : end + 1])
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def _scene_sections(chapter: Chapter) -> str:
    if not chapter.scenes:
        return chapter.text
    return "\n\n".join(f"[{item.get('scene_id', '')}] {item.get('text', '')}" for item in chapter.scenes)
