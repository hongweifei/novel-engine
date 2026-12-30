"""经济系统：通用资源价格、买卖与确定性价格漂移。类型包决定货币与商品。"""

from __future__ import annotations

from typing import Any

from novel_engine.core.rng import Rng

PRICE_PATH = "economy.prices"
HISTORY_PATH = "economy.history"


class EconomySystem:
    def __init__(self, bundle: Any, blackboard: Any, seed: int | None = None) -> None:
        self._bundle = bundle
        self._board = blackboard
        self._config = bundle.world.economy
        self._seed = int(seed or 0)

    @property
    def enabled(self) -> bool:
        return bool(self._config.enabled and self._config.currency)

    def currency(self) -> str:
        return str(self._config.currency)

    def price(self, resource_id: str) -> float:
        stored = self._board.get(f"{PRICE_PATH}.{resource_id}", None)
        if stored is not None:
            return float(stored)
        return float((self._config.prices or {}).get(resource_id, 1.0))

    def quote(self, resource_id: str, quantity: float, side: str = "buy") -> float:
        unit = self.price(resource_id)
        spread = float(self._config.spread or 0.0)
        unit = unit * (1 + spread) if side == "buy" else unit * (1 - spread)
        return max(0.0, unit * max(0.0, quantity))

    def buy(self, character_id: str, resource_id: str, quantity: float) -> float:
        if not self.enabled or quantity <= 0:
            return 0.0
        cost = self.quote(resource_id, quantity, "buy")
        currency = self.currency()
        balance = self._board.get(f"characters.{character_id}.persistent.resources.{currency}", 0.0) or 0.0
        affordable = min(quantity, quantity * (float(balance) / cost)) if cost > 0 else quantity
        if affordable <= 0:
            return 0.0
        cost = self.quote(resource_id, affordable, "buy")
        self._move(character_id, currency, -cost)
        self._move(character_id, resource_id, affordable)
        return cost

    def sell(self, character_id: str, resource_id: str, quantity: float) -> float:
        if not self.enabled or quantity <= 0:
            return 0.0
        held = float(self._board.get(f"characters.{character_id}.persistent.resources.{resource_id}", 0.0) or 0.0)
        quantity = min(quantity, held)
        if quantity <= 0:
            return 0.0
        revenue = self.quote(resource_id, quantity, "sell")
        self._move(character_id, resource_id, -quantity)
        self._move(character_id, self.currency(), revenue)
        return revenue

    def tick(self, ticks: int) -> None:
        if not self.enabled:
            return
        resources = list(self._config.prices or {})
        if not resources:
            return
        drift = float(self._config.drift or 0.0)
        if drift <= 0:
            return
        tick = self._board.sim_tick()
        rng = Rng(self._seed ^ (tick * 2246822519))
        for resource_id in resources:
            current = self.price(resource_id)
            direction = 1.0 if rng.chance(0.5) else -1.0
            updated = current * (1 + direction * drift)
            updated = max(float(self._config.min_price), min(float(self._config.max_price), updated))
            self._board.set(f"{PRICE_PATH}.{resource_id}", updated)
            history = list(self._board.get(f"{HISTORY_PATH}.{resource_id}", []) or [])
            history.append({"tick": tick, "price": updated})
            self._board.set(f"{HISTORY_PATH}.{resource_id}", history[-40:])

    def _move(self, character_id: str, resource_id: str, delta: float) -> None:
        resources = dict(self._board.get(f"characters.{character_id}.persistent.resources", {}) or {})
        resources[resource_id] = max(0.0, float(resources.get(resource_id, 0.0) or 0.0) + delta)
        self._board.set(f"characters.{character_id}.persistent.resources", resources)
