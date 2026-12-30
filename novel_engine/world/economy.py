"""经济系统：通用资源价格、买卖、库存与供需压力。类型包决定货币与商品。"""

from __future__ import annotations

from typing import Any

from novel_engine.core.rng import Rng

PRICE_PATH = "economy.prices"
HISTORY_PATH = "economy.history"
PRESSURE_PATH = "economy.pressure"
STOCK_PATH = "economy.stock.{location}.{resource}"
PRODUCTION_PATH = "economy.production.{recipe}"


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

    def price(self, resource_id: str, location: str = "") -> float:
        stored = self._board.get(f"{PRICE_PATH}.{resource_id}", None)
        base = float(stored) if stored is not None else float((self._config.prices or {}).get(resource_id, 1.0))
        elasticity = float(self._config.stock_elasticity or 0.0)
        if location and elasticity > 0:
            base = base / (1.0 + elasticity * self.stock(location, resource_id))
        return base

    def pressure(self, resource_id: str) -> float:
        return float(self._board.get(f"{PRESSURE_PATH}.{resource_id}", 0.0) or 0.0)

    def quote(self, resource_id: str, quantity: float, side: str = "buy", location: str = "") -> float:
        unit = self.price(resource_id, location)
        spread = float(self._config.spread or 0.0)
        unit = unit * (1 + spread) if side == "buy" else unit * (1 - spread)
        return max(0.0, unit * max(0.0, quantity))

    def stock(self, location: str, resource_id: str) -> float:
        return float(self._board.get(STOCK_PATH.format(location=location, resource=resource_id), 0.0) or 0.0)

    def set_stock(self, location: str, resource_id: str, value: float) -> float:
        value = max(0.0, float(value))
        self._board.set(STOCK_PATH.format(location=location, resource=resource_id), value)
        return value

    def supports_stock(self, location: str) -> bool:
        return location in (self._config.stock_locations or [])

    def buy(self, character_id: str, resource_id: str, quantity: float, location: str = "") -> float:
        if not self.enabled or quantity <= 0:
            return 0.0
        quantity = self._available(resource_id, quantity, location)
        if quantity <= 0:
            return 0.0
        quantity = self._affordable(character_id, resource_id, quantity, location)
        if quantity <= 0:
            return 0.0
        cost = self.quote(resource_id, quantity, "buy", location)
        self._move(character_id, self.currency(), -cost)
        self._move(character_id, resource_id, quantity)
        if location and self.supports_stock(location):
            self.set_stock(location, resource_id, self.stock(location, resource_id) - quantity)
        self._pressure(resource_id, quantity)
        return cost

    def sell(self, character_id: str, resource_id: str, quantity: float, location: str = "") -> float:
        if not self.enabled or quantity <= 0:
            return 0.0
        held = float(self._board.get(f"characters.{character_id}.persistent.resources.{resource_id}", 0.0) or 0.0)
        quantity = min(quantity, held)
        if quantity <= 0:
            return 0.0
        revenue = self.quote(resource_id, quantity, "sell", location)
        self._move(character_id, resource_id, -quantity)
        self._move(character_id, self.currency(), revenue)
        if location and self.supports_stock(location):
            self.set_stock(location, resource_id, self.stock(location, resource_id) + quantity)
        self._pressure(resource_id, -quantity)
        return revenue

    def produce_tick(self, ticks: int) -> list[dict[str, Any]]:
        if not self.enabled:
            return []
        results: list[dict[str, Any]] = []
        for recipe in self._config.production or []:
            if not recipe.location:
                continue
            key = PRODUCTION_PATH.format(recipe=recipe.id)
            progress = float(self._board.get(key, 0.0) or 0.0) + max(1, ticks)
            if progress < recipe.ticks:
                self._board.set(key, progress)
                continue
            cycles = int(progress // recipe.ticks)
            possible = cycles
            for resource, amount in recipe.inputs.items():
                if amount <= 0:
                    continue
                possible = min(possible, int(self.stock(recipe.location, resource) // amount))
            if possible <= 0:
                self._board.set(key, progress % recipe.ticks)
                continue
            for resource, amount in recipe.inputs.items():
                self.set_stock(recipe.location, resource, self.stock(recipe.location, resource) - amount * possible)
            for resource, amount in recipe.outputs.items():
                self.set_stock(recipe.location, resource, self.stock(recipe.location, resource) + amount * possible)
            self._board.set(key, progress - possible * recipe.ticks)
            results.append({"recipe": recipe.id, "location": recipe.location, "cycles": possible})
        return results

    def restock_merchants(self, ticks: int) -> None:
        if not self.enabled:
            return
        for merchant in self._config.merchants:
            location = str(self._board.get(f"characters.{merchant.character}.current.location", "") or "")
            if not location:
                continue
            for resource_id, rate in merchant.resources.items():
                current = self.stock(location, resource_id)
                self.set_stock(location, resource_id, min(merchant.capacity, current + rate * max(1, ticks)))

    def tick(self, ticks: int) -> None:
        if not self.enabled:
            return
        self.produce_tick(ticks)
        self.restock_merchants(ticks)
        resources = list(self._config.prices or {})
        if not resources:
            return
        tick = self._board.sim_tick()
        rng = Rng(self._seed ^ (tick * 2246822519))
        elasticity = float(self._config.elasticity or 0.0)
        drift = float(self._config.drift or 0.0)
        for resource_id in resources:
            price = self.price(resource_id)
            price *= 1 + self.pressure(resource_id) * elasticity
            target = float((self._config.equilibrium or {}).get(resource_id, 0.0) or 0.0)
            if target > 0:
                price += (target - price) * 0.05
            if drift > 0:
                direction = 1.0 if rng.chance(0.5) else -1.0
                price *= 1 + direction * drift
            price = max(float(self._config.min_price), min(float(self._config.max_price), price))
            self._board.set(f"{PRICE_PATH}.{resource_id}", price)
            self._board.set(f"{PRESSURE_PATH}.{resource_id}", self.pressure(resource_id) * 0.8)
            history = list(self._board.get(f"{HISTORY_PATH}.{resource_id}", []) or [])
            history.append({"tick": tick, "price": price})
            self._board.set(f"{HISTORY_PATH}.{resource_id}", history[-40:])

    def _available(self, resource_id: str, quantity: float, location: str) -> float:
        if location and self.supports_stock(location):
            return min(quantity, self.stock(location, resource_id))
        return quantity

    def _affordable(self, character_id: str, resource_id: str, quantity: float, location: str = "") -> float:
        unit = self.price(resource_id, location) * (1 + float(self._config.spread or 0.0))
        if unit <= 0:
            return quantity
        balance = float(
            self._board.get(f"characters.{character_id}.persistent.resources.{self.currency()}", 0.0) or 0.0
        )
        return min(quantity, balance / unit)

    def _pressure(self, resource_id: str, quantity: float) -> None:
        self._board.set(f"{PRESSURE_PATH}.{resource_id}", self.pressure(resource_id) + quantity)

    def _move(self, character_id: str, resource_id: str, delta: float) -> None:
        resources = dict(self._board.get(f"characters.{character_id}.persistent.resources", {}) or {})
        resources[resource_id] = max(0.0, float(resources.get(resource_id, 0.0) or 0.0) + delta)
        self._board.set(f"characters.{character_id}.persistent.resources", resources)
