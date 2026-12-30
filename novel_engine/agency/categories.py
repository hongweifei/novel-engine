"""目标归类：显式类别优先，其次按配置里的短语权重推断。"""

from __future__ import annotations

from typing import Any


class GoalCategorizer:
    def __init__(self, bundle: Any) -> None:
        self._bundle = bundle

    def categorize(self, goal_id: str, character_id: str = "") -> str:
        goal = self._find(goal_id, character_id)
        if goal is not None and goal.category:
            return goal.category
        categories = self._bundle.world.goal_categories
        if not categories:
            return "investigate"
        text = self._text(goal_id, goal)
        scored = []
        for category in categories:
            score = sum(
                weight
                for phrase, weight in category.keywords.items()
                if phrase and phrase in text
            )
            scored.append((score, category.priority, category.id))
        score, _, category_id = max(scored)
        return category_id if score > 0 else "investigate"

    def _find(self, goal_id: str, character_id: str) -> Any | None:
        candidates = []
        if character_id and character_id in self._bundle.characters:
            candidates.append(self._bundle.character(character_id))
        candidates.extend(self._bundle.characters.values())
        for character in candidates:
            for goal in character.goals:
                if goal.id == goal_id:
                    return goal
        return None

    def _text(self, goal_id: str, goal: Any | None) -> str:
        if goal is None:
            return goal_id
        return " ".join([goal.id, goal.statement, goal.scene_goal, *goal.scene_goals])


class GoalCategoryLearner:
    """从显式类别标注中调整关键词权重。"""

    def __init__(self, bundle: Any) -> None:
        self._bundle = bundle

    def examples(self) -> list[tuple[str, str]]:
        result: list[tuple[str, str]] = []
        for character in self._bundle.characters.values():
            for goal in character.goals:
                if not goal.category:
                    continue
                text = " ".join([goal.id, goal.statement, goal.scene_goal, *goal.scene_goals])
                result.append((text, goal.category))
        return result

    def learn(self) -> dict[tuple[str, str], int]:
        examples = self.examples()
        if not examples:
            return {}
        updates: dict[tuple[str, str], int] = {}
        for category in self._bundle.world.goal_categories:
            for phrase, weight in category.keywords.items():
                if not phrase:
                    continue
                positive = sum(1 for text, label in examples if label == category.id and phrase in text)
                negative = sum(1 for text, label in examples if label != category.id and phrase in text)
                if positive == 0:
                    continue
                score = positive - 0.5 * negative
                if score <= 0:
                    continue
                updated = max(1, round(weight * 0.5 + score * 2))
                if updated != weight:
                    updates[(category.id, phrase)] = updated
        return updates

    def apply(self, updates: dict[tuple[str, str], int]) -> None:
        for category in self._bundle.world.goal_categories:
            for (category_id, phrase), weight in updates.items():
                if category_id == category.id:
                    category.keywords[phrase] = weight
