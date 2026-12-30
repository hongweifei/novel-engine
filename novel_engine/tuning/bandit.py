"""线性上下文赌博机。每个动作维护一个岭回归后验，用 Thompson 采样决定权重倍率。"""

from __future__ import annotations

import math
from typing import Any

from novel_engine.core.rng import Rng
from novel_engine.tuning.schemas import BanditTuning

FEATURE_COUNT = 7
PRIOR_MEAN = 0.5


class LinearContextualBandit:
    def __init__(self, tuning: BanditTuning, rng: Rng, state: dict[str, Any] | None = None) -> None:
        self._tuning = tuning
        self._rng = rng
        self._state: dict[str, dict[str, list[list[float]] | list[float]]] = state or {}
        self._stats: dict[str, tuple[list[float], list[float]]] = {}

    def factor(self, action_id: str, features: list[float]) -> float:
        if not self._tuning.enabled:
            return 1.0
        mean, variance = self._stats_for(action_id)
        theta = [
            mean[index] + self._tuning.temperature * math.sqrt(max(0.0, variance[index])) * _normal(self._rng)
            for index in range(FEATURE_COUNT)
        ]
        prediction = sum(weight * value for weight, value in zip(theta, features, strict=False))
        factor = 1.0 + (prediction - PRIOR_MEAN) * 2.0
        return max(self._tuning.min_factor, min(self._tuning.max_factor, factor))

    def update(self, action_id: str, features: list[float], reward: float) -> None:
        if not self._tuning.enabled or not features:
            return
        matrix, vector = self._posterior(action_id)
        matrix = [list(row) for row in matrix]
        vector = list(vector)
        for row in range(FEATURE_COUNT):
            vector[row] += reward * features[row]
            for column in range(FEATURE_COUNT):
                matrix[row][column] += features[row] * features[column]
        self._state[action_id] = {"A": matrix, "b": vector}
        self._stats.pop(action_id, None)

    def snapshot(self) -> dict[str, Any]:
        return self._state

    def _stats_for(self, action_id: str) -> tuple[list[float], list[float]]:
        cached = self._stats.get(action_id)
        if cached is not None:
            return cached
        matrix, vector = self._posterior(action_id)
        stats = (_solve(matrix, vector), _inverse_diagonal(matrix))
        self._stats[action_id] = stats
        return stats

    def _posterior(self, action_id: str) -> tuple[list[list[float]], list[float]]:
        state = self._state.get(action_id)
        if state:
            return state["A"], state["b"]
        matrix = [
            [self._tuning.prior if row == column else 0.0 for column in range(FEATURE_COUNT)]
            for row in range(FEATURE_COUNT)
        ]
        vector = [0.0] * FEATURE_COUNT
        vector[0] = PRIOR_MEAN * self._tuning.prior
        return matrix, vector


def _normal(rng: Rng) -> float:
    first = max(1e-9, rng.uniform(0.0, 1.0))
    second = rng.uniform(0.0, 1.0)
    return math.sqrt(-2.0 * math.log(first)) * math.cos(2.0 * math.pi * second)


def _solve(matrix: list[list[float]], vector: list[float]) -> list[float]:
    size = len(vector)
    augmented = [list(matrix[row]) + [vector[row]] for row in range(size)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) < 1e-12:
            return [0.0] * size
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        divisor = augmented[column][column]
        augmented[column] = [value / divisor for value in augmented[column]]
        for row in range(size):
            if row == column:
                continue
            factor = augmented[row][column]
            if factor:
                augmented[row] = [
                    left - factor * right for left, right in zip(augmented[row], augmented[column], strict=False)
                ]
    return [augmented[row][-1] for row in range(size)]


def _inverse_diagonal(matrix: list[list[float]]) -> list[float]:
    size = len(matrix)
    result: list[float] = []
    for index in range(size):
        unit = [0.0] * size
        unit[index] = 1.0
        result.append(_solve(matrix, unit)[index])
    return result
