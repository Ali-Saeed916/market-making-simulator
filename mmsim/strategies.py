"""Market-making strategies behind one interface.

A strategy is asked once per step for the quotes it wants resting: given the book
as everybody else has left it, its signed inventory and the time remaining in the
session, it returns a bid and an ask (price and size each). Its parameter set is
fixed at construction.

All four strategies round outward to the tick grid (bid down, ask up) and never
post a quote that would cross the rest of the book, so quotes are always passive.
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from typing import ClassVar, NamedTuple

from mmsim.config import (
    AdaptiveASParams,
    AvellanedaStoikovParams,
    FixedSpreadParams,
    FlowConfig,
    InventorySkewParams,
    StrategyParams,
)
from mmsim.estimators import FillIntensityEstimator, VolatilityEstimator

__all__ = [
    "AdaptiveAS",
    "AvellanedaStoikov",
    "BookState",
    "FixedSpread",
    "InventorySkew",
    "Quotes",
    "Strategy",
    "as_liquidity_term",
    "build_strategy",
    "make_quotes",
    "reservation_price",
    "strategy_label",
]


class BookState(NamedTuple):
    """The book as the maker sees it: everyone's orders except its own."""

    mid: float
    """Mid of the other participants' best bid and ask. If a side is empty this is
    the last mid that was defined, so it is always a number."""
    best_bid: int | None
    best_ask: int | None
    bid_qty: int
    ask_qty: int

    @property
    def spread(self) -> int | None:
        if self.best_bid is None or self.best_ask is None:
            return None
        return self.best_ask - self.best_bid

    @property
    def microprice(self) -> float:
        """Size-weighted mid; falls back to ``mid`` when a side is empty."""
        if self.best_bid is None or self.best_ask is None:
            return self.mid
        total = self.bid_qty + self.ask_qty
        return (self.best_bid * self.ask_qty + self.best_ask * self.bid_qty) / total


class Quotes(NamedTuple):
    """What the maker wants in the market this step.

    A side with size 0 (price ``None``) is not quoted. ``market_qty`` is a signed
    quantity to trade immediately at market (positive buys); only AdaptiveAS uses
    it, to flatten at the end of the session.
    """

    bid_price: int | None
    bid_size: int
    ask_price: int | None
    ask_size: int
    market_qty: int = 0


def reservation_price(mid: float, inventory: int, gamma: float, sigma: float, tau: float) -> float:
    """``r(q, t) = s - q * gamma * sigma^2 * (T - t)``."""
    return mid - inventory * gamma * sigma * sigma * tau


_SMALL_RATIO = 1e-6


def as_liquidity_term(gamma: float, k: float) -> float:
    """``(2 / gamma) * ln(1 + gamma / k)``, well defined as ``gamma -> 0``.

    Written with ``x = gamma / k`` the term is ``(2 / k) * ln(1 + x) / x``. For tiny
    ``x`` the quotient is evaluated by its series ``1 - x/2 + x^2/3`` (error below
    ``x^3 / 4``), so the limit ``2 / k`` at ``gamma = 0`` is exact and nothing
    divides by zero.
    """
    if gamma < 0:
        raise ValueError("gamma must be non-negative")
    if k <= 0:
        raise ValueError("k must be positive")
    x = gamma / k
    if x < _SMALL_RATIO:
        return (2.0 / k) * (1.0 - x / 2.0 + x * x / 3.0)
    return (2.0 / gamma) * math.log1p(x)


def make_quotes(
    reservation: float,
    half_spread: float,
    book: BookState,
    bid_size: int,
    ask_size: int,
    market_qty: int = 0,
) -> Quotes:
    """Turn a reservation price and half-spread into passive quotes on the tick grid."""
    bid = math.floor(reservation - half_spread)
    ask = math.ceil(reservation + half_spread)
    if ask <= bid:
        ask = bid + 1
    if book.best_ask is not None and bid >= book.best_ask:
        bid = book.best_ask - 1
    if book.best_bid is not None and ask <= book.best_bid:
        ask = book.best_bid + 1
    return Quotes(
        bid if bid_size > 0 else None,
        bid_size if bid_size > 0 else 0,
        ask if ask_size > 0 else None,
        ask_size if ask_size > 0 else 0,
        market_qty,
    )


class Strategy(ABC):
    """Common interface of every market-making strategy."""

    name: ClassVar[str]
    observes_trades: ClassVar[bool] = False
    """Whether the simulator should feed public trade prints to :meth:`on_trade`."""

    @abstractmethod
    def quote(self, book: BookState, inventory: int, time_remaining: float) -> Quotes:
        """Quotes to have resting for this step."""

    def on_trade(self, depth: float) -> None:
        """A market order traded, reaching ``depth`` ticks from the pre-trade mid."""

    def diagnostics(self) -> dict[str, list[float]]:
        """Per-step internal series worth plotting (empty for most strategies)."""
        return {}


class FixedSpread(Strategy):
    """Symmetric quotes a fixed half-spread either side of mid. The baseline."""

    name = "FixedSpread"

    def __init__(self, params: FixedSpreadParams) -> None:
        if params.half_spread < 0 or params.quote_size <= 0:
            raise ValueError("half_spread must be non-negative and quote_size positive")
        self.params = params

    def quote(self, book: BookState, inventory: int, time_remaining: float) -> Quotes:
        p = self.params
        return make_quotes(book.mid, p.half_spread, book, p.quote_size, p.quote_size)


class InventorySkew(Strategy):
    """Fixed half-spread around the inventory-adjusted reservation price."""

    name = "InventorySkew"

    def __init__(self, params: InventorySkewParams) -> None:
        if params.gamma < 0 or params.sigma < 0:
            raise ValueError("gamma and sigma must be non-negative")
        if params.half_spread < 0 or params.quote_size <= 0:
            raise ValueError("half_spread must be non-negative and quote_size positive")
        self.params = params
        self._risk = params.gamma * params.sigma * params.sigma

    def quote(self, book: BookState, inventory: int, time_remaining: float) -> Quotes:
        p = self.params
        reservation = book.mid - inventory * self._risk * time_remaining
        return make_quotes(reservation, p.half_spread, book, p.quote_size, p.quote_size)


class AvellanedaStoikov(Strategy):
    """Reservation price plus the Avellaneda-Stoikov optimal spread.

    Total spread ``gamma * sigma^2 * (T - t) + (2 / gamma) * ln(1 + gamma / k)``,
    split equally around the reservation price.
    """

    name = "AvellanedaStoikov"

    def __init__(self, params: AvellanedaStoikovParams) -> None:
        if params.sigma < 0 or params.quote_size <= 0:
            raise ValueError("sigma must be non-negative and quote_size positive")
        self.params = params
        self._risk = params.gamma * params.sigma * params.sigma
        self._liquidity = as_liquidity_term(params.gamma, params.k)

    def half_spread(self, time_remaining: float) -> float:
        return 0.5 * (self._risk * time_remaining + self._liquidity)

    def quote(self, book: BookState, inventory: int, time_remaining: float) -> Quotes:
        p = self.params
        risk = self._risk * time_remaining
        reservation = book.mid - inventory * risk
        return make_quotes(
            reservation, 0.5 * (risk + self._liquidity), book, p.quote_size, p.quote_size
        )


class AdaptiveAS(Strategy):
    """Avellaneda-Stoikov as a desk would run it.

    * A hard inventory limit: quote sizes are capped so a fill can never take the
      position past the limit, which at the limit means quoting one side only.
    * Forced flattening over the final ``flatten_fraction`` of the session: only
      the reducing side is quoted, at the touch, and any position above a linear
      glide path to zero is sent to market.
    * With ``online`` set, sigma and k come from :mod:`mmsim.estimators` instead of
      the parameter set, which then only supplies their priors.
    """

    name = "AdaptiveAS"

    def __init__(self, params: AdaptiveASParams, horizon: float, dt: float) -> None:
        if params.quote_size <= 0 or params.inventory_limit <= 0:
            raise ValueError("quote_size and inventory_limit must be positive")
        if not 0.0 <= params.flatten_fraction < 1.0:
            raise ValueError("flatten_fraction must lie in [0, 1)")
        as_liquidity_term(params.gamma, params.k)  # validates gamma and k
        self.params = params
        self._dt = dt
        self._flatten_window = params.flatten_fraction * horizon
        self._flatten_from: int | None = None
        self._sigma_estimator = VolatilityEstimator(params.estimator, params.sigma, dt)
        self._k_estimator = FillIntensityEstimator(params.estimator, params.k)
        self._sigma_trace: list[float] = []
        self._k_trace: list[float] = []

    @property
    def observes_trades(self) -> bool:  # type: ignore[override]
        return self.params.online

    def on_trade(self, depth: float) -> None:
        self._k_estimator.update(depth)

    def diagnostics(self) -> dict[str, list[float]]:
        return {"sigma_hat": self._sigma_trace, "k_hat": self._k_trace}

    def current_estimates(self) -> tuple[float, float]:
        """The (sigma, k) pair the next quote will use."""
        p = self.params
        if p.online:
            return self._sigma_estimator.sigma, self._k_estimator.k
        return p.sigma, p.k

    def quote(self, book: BookState, inventory: int, time_remaining: float) -> Quotes:
        p = self.params
        if p.online:
            self._sigma_estimator.update(book.mid)
            sigma = self._sigma_estimator.sigma
            k = self._k_estimator.k
        else:
            sigma, k = p.sigma, p.k
        self._sigma_trace.append(sigma)
        self._k_trace.append(k)

        risk = p.gamma * sigma * sigma * time_remaining
        reservation = book.mid - inventory * risk
        half_spread = 0.5 * (risk + as_liquidity_term(p.gamma, k))

        if time_remaining <= self._flatten_window:
            return self._flatten(book, inventory, time_remaining, reservation, half_spread)

        limit = p.inventory_limit
        bid_size = min(p.quote_size, limit - inventory)
        ask_size = min(p.quote_size, limit + inventory)
        return make_quotes(reservation, half_spread, book, bid_size, ask_size)

    def _flatten(
        self,
        book: BookState,
        inventory: int,
        time_remaining: float,
        reservation: float,
        half_spread: float,
    ) -> Quotes:
        if inventory == 0:
            return Quotes(None, 0, None, 0, 0)
        held = abs(inventory)
        if self._flatten_from is None:
            self._flatten_from = held
        # Position allowed once this step is over: linear from the starting position
        # down to zero at the end of the session.
        after_this_step = max(time_remaining - self._dt, 0.0)
        allowed = math.floor(self._flatten_from * after_this_step / self._flatten_window)
        excess = max(held - allowed, 0)
        passive = min(self.params.quote_size, held - excess)
        if inventory > 0:
            # Long: sell only. Join the other participants' best ask when there is one.
            if passive == 0:
                return Quotes(None, 0, None, 0, -excess)
            ask = book.best_ask
            if ask is None:
                ask = math.ceil(reservation + half_spread)
            if book.best_bid is not None and ask <= book.best_bid:
                ask = book.best_bid + 1
            return Quotes(None, 0, ask, passive, -excess)
        if passive == 0:
            return Quotes(None, 0, None, 0, excess)
        bid = book.best_bid
        if bid is None:
            bid = math.floor(reservation - half_spread)
        if book.best_ask is not None and bid >= book.best_ask:
            bid = book.best_ask - 1
        return Quotes(bid, passive, None, 0, excess)


def build_strategy(params: StrategyParams, flow: FlowConfig) -> Strategy:
    """Instantiate the strategy that a parameter set belongs to."""
    if isinstance(params, FixedSpreadParams):
        return FixedSpread(params)
    if isinstance(params, InventorySkewParams):
        return InventorySkew(params)
    if isinstance(params, AvellanedaStoikovParams):
        return AvellanedaStoikov(params)
    if isinstance(params, AdaptiveASParams):
        return AdaptiveAS(params, flow.horizon, flow.dt)
    raise TypeError(f"unknown strategy parameter set: {type(params).__name__}")


def strategy_label(params: StrategyParams) -> str:
    """Display name of the strategy a parameter set belongs to."""
    if isinstance(params, FixedSpreadParams):
        return FixedSpread.name
    if isinstance(params, InventorySkewParams):
        return InventorySkew.name
    if isinstance(params, AvellanedaStoikovParams):
        return AvellanedaStoikov.name
    if isinstance(params, AdaptiveASParams):
        return "AdaptiveAS (online)" if params.online else "AdaptiveAS (oracle)"
    raise TypeError(f"unknown strategy parameter set: {type(params).__name__}")
