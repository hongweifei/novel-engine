"""三视角评审管线：市场、编辑、读者，统一问题、预算与报告。"""

from __future__ import annotations

import time

from novel_engine.ai.readers import ReaderPanel
from novel_engine.core.models import Chapter
from novel_engine.market.evaluator import MarketEvaluator
from novel_engine.review.budget import BudgetExceeded, BudgetTracker
from novel_engine.review.models import PerspectiveReview, ReviewIssue, ReviewReport, ReviewStats
from novel_engine.tuning.editorial import EditorialReviewer
from novel_engine.tuning.schemas import TuningConfig

FLOOR_FIELDS = {
    "market": "retention_floor",
    "editorial": "editorial_floor",
    "readers": "readers_floor",
}


class ReviewPipeline:
    def __init__(
        self,
        market: MarketEvaluator,
        tuning: TuningConfig,
        editorial: EditorialReviewer | None = None,
        readers: ReaderPanel | None = None,
        budget: BudgetTracker | None = None,
    ) -> None:
        self._market = market
        self._tuning = tuning
        self._editorial = editorial
        self._readers = readers
        self._budget = budget or BudgetTracker()
        self._stats = ReviewStats()

    @property
    def budget(self) -> BudgetTracker:
        return self._budget

    def stats(self) -> dict[str, int]:
        return self._stats.to_dict()

    def run(self, chapter: Chapter, protagonist: str, genre: str) -> ReviewReport:
        perspectives: dict[str, PerspectiveReview] = {"market": self._market_review(chapter, protagonist)}
        editorial = self._editorial_review(chapter)
        if editorial is not None:
            perspectives["editorial"] = editorial
        readers = self._reader_review(chapter, genre)
        if readers is not None:
            perspectives["readers"] = readers
        issues = [issue for review in perspectives.values() for issue in review.issues]
        issues.sort(key=lambda item: item.severity, reverse=True)
        summary = "；".join(
            f"{review.perspective} {review.score:.0f}：{review.comment}"
            for review in perspectives.values()
            if review.comment
        )
        meets_floor = {name: review.score >= self._floor(name) for name, review in perspectives.items()}
        ship_ready = all(meets_floor.values()) and not any(issue.severity >= 80 for issue in issues)
        return ReviewReport(
            chapter=chapter.number,
            perspectives=perspectives,
            issues=issues,
            summary=summary[:400],
            meets_floor=meets_floor,
            ship_ready=ship_ready,
        )

    def _floor(self, perspective: str) -> float:
        """按视角取分数线，未声明的视角按视角名加后缀查找。"""
        field = FLOOR_FIELDS.get(perspective, f"{perspective}_floor")
        return float(getattr(self._tuning.market, field, 0) or 0)

    def _market_review(self, chapter: Chapter, protagonist: str) -> PerspectiveReview:
        result = self._market.evaluate(chapter, protagonist)
        scores = result.scores
        retention = float(scores.get("retention", {}).get("value", 0) or 0)
        market_fit = float(scores.get("market_fit", {}).get("value", 0) or 0)
        issues = [
            ReviewIssue(
                perspective="market",
                type=violation,
                evidence="",
                severity=60,
                suggestion="adjust_guidance",
            )
            for violation in result.violations
        ]
        return PerspectiveReview(
            perspective="market",
            score=retention,
            metrics={
                "retention": retention,
                "market_fit": market_fit,
                **result.metrics,
            },
            issues=issues,
            comment=f"追读 {retention:.0f}，类型符合 {market_fit:.0f}",
            raw=result,
        )

    def _editorial_review(self, chapter: Chapter) -> PerspectiveReview | None:
        if self._editorial is None or not self._tuning.editorial.enabled:
            return None
        try:
            self._budget.reserve("editorial")
        except BudgetExceeded:
            self._stats.editorial_skipped += 1
            return None
        started = time.perf_counter()
        result = self._editorial.review(chapter)
        latency = round((time.perf_counter() - started) * 1000)
        ok = bool(result.get("ok"))
        self._budget.record(
            "editorial",
            model=self._editorial.model_name,
            ok=ok,
            latency_ms=latency,
            error=str(result.get("error", "")),
        )
        if not ok:
            self._stats.editorial_failures += 1
            return None
        self._stats.editorial_calls += 1
        verdict = str(result.get("verdict", "revise"))
        severity = 80 if verdict == "drop" else 55
        issues = []
        for item in result.get("issues", []):
            if isinstance(item, dict):
                text = str(item.get("text", ""))
                scene_id = str(item.get("scene_id", ""))
                quote = str(item.get("quote", ""))
                issue_type = str(item.get("issue_type", ""))
                repair_action = str(item.get("repair_action", ""))
                try:
                    confidence = float(item.get("confidence", 0) or 0)
                except (TypeError, ValueError):
                    confidence = 0.0
            else:
                text = str(item)
                scene_id = ""
                quote = ""
                issue_type = ""
                repair_action = ""
                confidence = 0.0
            if text:
                issues.append(
                    ReviewIssue(
                        perspective="editorial",
                        type="editorial",
                        evidence=text,
                        severity=severity,
                        suggestion="rewrite_chapter" if verdict == "drop" else "adjust_guidance",
                        scene_id=scene_id,
                        source="editorial",
                        quote=quote,
                        issue_type=issue_type,
                        repair_action=repair_action,
                        confidence=confidence,
                    )
                )
        self._attach_scene_ids(chapter, issues)
        return PerspectiveReview(
            perspective="editorial",
            score=float(result.get("score", 0) or 0),
            verdict=verdict,
            issues=issues,
            suggestions=list(result.get("suggestions", [])),
            comment=str(result.get("comment", "")),
            raw=result,
        )

    @staticmethod
    def _attach_scene_ids(chapter: Chapter, issues: list[ReviewIssue]) -> None:
        if not chapter.scenes:
            return
        for issue in issues:
            if issue.scene_id:
                continue
            anchor = issue.quote if len(issue.quote) >= 4 else issue.evidence
            best_id = ""
            best_score = 0
            for scene in chapter.scenes:
                score = _overlap(anchor, str(scene.get("text", "")))
                if score > best_score:
                    best_score = score
                    best_id = str(scene.get("scene_id", ""))
            if best_score >= 2 and best_id:
                issue.scene_id = best_id
                if issue.severity >= 60:
                    issue.suggestion = "rewrite_scene"

    def _reader_review(self, chapter: Chapter, genre: str) -> PerspectiveReview | None:
        if self._readers is None or not self._tuning.readers.enabled:
            return None
        if chapter.number % self._tuning.readers.interval != 0:
            return None
        try:
            self._budget.reserve("readers")
        except BudgetExceeded:
            self._stats.reader_skipped += 1
            return None
        started = time.perf_counter()
        report = self._readers.run(chapter, genre)
        self._stats.reader_calls += 1
        latency = round((time.perf_counter() - started) * 1000)
        self._budget.record(
            "readers",
            model=self._readers.model_name,
            ok=True,
            latency_ms=latency,
        )
        issues = [
            ReviewIssue(
                perspective="readers",
                type="reader_drop",
                evidence=review.drop_point or review.comment,
                severity=max(0, min(100, int(80 - review.score))),
                suggestion="adjust_guidance",
                scene_id=review.scene_id,
                source=review.reader_id,
            )
            for review in report.valid
            if not review.would_read_next or review.score < 50
        ]
        return PerspectiveReview(
            perspective="readers",
            score=report.average_score,
            metrics={
                "retention_rate": report.retention_rate,
                "reviews": float(len(report.reviews)),
            },
            issues=issues,
            comment=report.summary,
            raw=report,
        )


def _overlap(left: str, right: str) -> int:
    if not left or not right:
        return 0
    left_grams = {left[index : index + 2] for index in range(max(0, len(left) - 1))}
    right_grams = {right[index : index + 2] for index in range(max(0, len(right) - 1))}
    return len(left_grams & right_grams)
