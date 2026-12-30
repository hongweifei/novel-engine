"""可复现的随机数入口。引擎只通过这里取随机值，便于固定种子复盘。"""

from __future__ import annotations

import random
from collections.abc import Iterable, Sequence
from typing import TypeVar

T = TypeVar("T")


class Rng:
    def __init__(self, seed: int | None = None) -> None:
        self._random = random.Random(seed)
        self.seed = seed

    def random(self) -> float:
        return self._random.random()

    def randint(self, start: int, end: int) -> int:
        return self._random.randint(start, end)

    def uniform(self, start: float, end: float) -> float:
        return self._random.uniform(start, end)

    def choice(self, values: Sequence[T]) -> T:
        if not values:
            raise ValueError("空序列不能取值")
        return self._random.choice(values)

    def sample(self, values: Sequence[T], count: int) -> list[T]:
        return self._random.sample(list(values), count)

    def shuffle(self, values: list[T]) -> None:
        self._random.shuffle(values)

    def weighted_choice(self, values: Iterable[tuple[T, float]]) -> T:
        items = [(value, max(0.0, float(weight))) for value, weight in values]
        total = sum(weight for _, weight in items)
        if total <= 0:
            raise ValueError("权重总和必须大于零")
        threshold = self._random.random() * total
        current = 0.0
        for value, weight in items:
            current += weight
            if threshold <= current:
                return value
        return items[-1][0]

    def chance(self, probability: float) -> bool:
        return self._random.random() < probability
