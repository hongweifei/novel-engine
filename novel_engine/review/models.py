"""统一评审模型：三个视角、问题、报告。"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

PERSPECTIVES = ("market", "editorial", "readers")
SUGGESTIONS = {"rewrite_scene", "rewrite_chapter", "adjust_guidance", "none"}


@dataclass
class ReviewIssue:
    perspective: str
    type: str
    evidence: str
    severity: int
    suggestion: str
    scene_id: str = ""
    source: str = ""
    quote: str = ""
    issue_type: str = ""
    repair_action: str = ""
    confidence: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "perspective": self.perspective,
            "type": self.type,
            "evidence": self.evidence,
            "severity": self.severity,
            "suggestion": self.suggestion,
            "scene_id": self.scene_id,
            "source": self.source,
            "quote": self.quote,
            "issue_type": self.issue_type,
            "repair_action": self.repair_action,
            "confidence": self.confidence,
        }


@dataclass
class PerspectiveReview:
    perspective: str
    score: float = 0.0
    verdict: str = ""
    issues: list[ReviewIssue] = field(default_factory=list)
    suggestions: list[str] = field(default_factory=list)
    comment: str = ""
    metrics: dict[str, float] = field(default_factory=dict)
    raw: Any = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "perspective": self.perspective,
            "score": round(self.score, 2),
            "verdict": self.verdict,
            "issues": [issue.to_dict() for issue in self.issues],
            "suggestions": self.suggestions,
            "comment": self.comment,
            "metrics": self.metrics,
        }


@dataclass
class ReviewStats:
    editorial_calls: int = 0
    editorial_failures: int = 0
    editorial_skipped: int = 0
    reader_calls: int = 0
    reader_failures: int = 0
    reader_skipped: int = 0

    def to_dict(self) -> dict[str, int]:
        return asdict(self)


@dataclass
class ReviewReport:
    chapter: int
    perspectives: dict[str, PerspectiveReview] = field(default_factory=dict)
    issues: list[ReviewIssue] = field(default_factory=list)
    repairs: list[dict[str, Any]] = field(default_factory=list)
    summary: str = ""
    gates: dict[str, bool] = field(default_factory=dict)
    ship_ready: bool = False

    @property
    def score(self) -> float:
        values = [review.score for review in self.perspectives.values()]
        return round(sum(values) / len(values), 2) if values else 0.0

    def issues_for(self, perspective: str) -> list[ReviewIssue]:
        return [issue for issue in self.issues if issue.perspective == perspective]

    def to_dict(self) -> dict[str, Any]:
        return {
            "chapter": self.chapter,
            "score": self.score,
            "perspectives": {
                key: value.to_dict() for key, value in self.perspectives.items()
            },
            "issues": [issue.to_dict() for issue in self.issues],
            "repairs": self.repairs,
            "summary": self.summary,
            "gates": self.gates,
            "ship_ready": self.ship_ready,
        }
