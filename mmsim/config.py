"""Frozen configuration objects.

Every tunable number in the simulator lives here; nothing downstream hard-codes a
parameter. Units throughout: prices in ticks, sizes in units, time in the same unit
as ``FlowConfig.dt`` (one step by default), so ``sigma`` is ticks per square-root
time unit and intensities are events per time unit.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Union

__all__ = [
    "AdaptiveASParams",
    "AnalysisConfig",
    "AvellanedaStoikovParams",
    "EstimatorConfig",
    "ExperimentConfig",
    "FixedSpreadParams",
    "FlowConfig",
    "InventorySkewParams",
    "MakerConfig",
    "SizeDistribution",
    "StrategyDefaults",
    "StrategyParams",
]


@dataclass(frozen=True, slots=True)
class SizeDistribution:
    """A discrete distribution over order sizes."""

    sizes: tuple[int, ...]
    probs: tuple[float, ...]

    def __post_init__(self) -> None:
        if len(self.sizes) != len(self.probs) or not self.sizes:
            raise ValueError("sizes and probs must be non-empty and the same length")
        if any(s <= 0 for s in self.sizes):
            raise ValueError("sizes must be positive integers")
        if any(p < 0 for p in self.probs) or abs(sum(self.probs) - 1.0) > 1e-9:
            raise ValueError("probs must be non-negative and sum to 1")

    @classmethod
    def power_law(cls, sizes: tuple[int, ...], exponent: float) -> SizeDistribution:
        """P(size) proportional to ``size ** -exponent`` on the given support."""
        weights = [s ** (-exponent) for s in sizes]
        total = sum(weights)
        return cls(sizes=tuple(sizes), probs=tuple(w / total for w in weights))

    @property
    def mean(self) -> float:
        return sum(s * p for s, p in zip(self.sizes, self.probs))


@dataclass(frozen=True, slots=True)
class FlowConfig:
    """The data-generating process for one session. See README for the model."""

    # --- time grid
    n_steps: int = 10_000
    """Steps in the trading session (the market maker is active on all of them)."""
    dt: float = 1.0
    """Length of one step in time units."""
    burn_in_steps: int = 500
    """Steps of background-only flow before the session, to populate the book."""

    # --- latent efficient price: arithmetic Brownian motion
    initial_price: int = 100_000
    sigma: float = 0.30
    """Volatility of the latent price, ticks per sqrt(time unit)."""

    # --- market orders
    mu: float = 0.25
    """Total market-order arrival intensity (informed + uninformed) per time unit."""
    phi: float = 0.30
    """Fraction of market orders that are informed."""
    market_order_sizes: SizeDistribution = field(
        default_factory=lambda: SizeDistribution.power_law((1, 2, 3, 5, 10, 20), 1.5)
    )
    informed_selective: bool = False
    """How an informed arrival decides whether to trade.

    False (the default, and the model as specified): it always sends a market order
    in the direction of ``S - mid``, so ``phi`` is exactly the informed share of
    market-order flow. True: it trades only when the latent price is beyond the
    opposite touch (``S > best ask`` to buy, ``S < best bid`` to sell) and otherwise
    stays out, so every informed trade is profitable for the trader and ``phi`` is
    the informed share of *arrivals*, an upper bound on its share of trades.
    """

    # --- background limit orders: lambda(delta) = A * exp(-k * delta) per side
    background_intensity: float = 0.070
    """A: arrival intensity per side at distance zero, per tick, per time unit."""
    background_decay: float = 0.10
    """k: exponential decay of arrival intensity per tick of distance."""
    background_max_distance: int = 30
    """Distances are drawn on 1..max ticks; the tail beyond is negligible."""
    background_sizes: SizeDistribution = field(
        default_factory=lambda: SizeDistribution.power_law((1, 2, 3, 5), 1.5)
    )
    background_cancel_hazard: float = 0.010
    """Per-order cancellation hazard per time unit (mean lifetime = 1 / hazard)."""
    background_anchor_weight: float = 0.15
    """w: background orders are placed around (1 - w) * mid + w * latent price.

    Zero means distance is measured purely from mid, in which case nothing but
    informed market orders ties the book to the latent price.
    """

    # --- jump regime
    jump_probability: float = 0.0
    """Probability that a session contains one jump in the latent price."""
    jump_min_size: float = 25.0
    """Scale x_m of the Pareto jump magnitude, in ticks (the smallest possible jump)."""
    jump_tail_exponent: float = 3.0
    """Pareto tail exponent alpha; P(|jump| > x) = (x_m / x) ** alpha."""
    jump_window: tuple[float, float] = (0.2, 0.8)
    """The jump time is uniform on this fraction of the session."""

    def __post_init__(self) -> None:
        if self.n_steps <= 0 or self.burn_in_steps < 0 or self.dt <= 0:
            raise ValueError("n_steps and dt must be positive, burn_in_steps non-negative")
        if not 0.0 <= self.phi <= 1.0:
            raise ValueError("phi must lie in [0, 1]")
        if not 0.0 <= self.jump_probability <= 1.0:
            raise ValueError("jump_probability must lie in [0, 1]")
        if not 0.0 <= self.background_anchor_weight <= 1.0:
            raise ValueError("background_anchor_weight must lie in [0, 1]")
        if min(self.sigma, self.mu, self.background_intensity) < 0:
            raise ValueError("sigma, mu and background_intensity must be non-negative")
        if self.background_decay <= 0 or self.background_cancel_hazard <= 0:
            raise ValueError("background_decay and background_cancel_hazard must be positive")
        if self.background_max_distance < 1:
            raise ValueError("background_max_distance must be at least 1")
        lo, hi = self.jump_window
        if not 0.0 <= lo < hi <= 1.0:
            raise ValueError("jump_window must satisfy 0 <= lo < hi <= 1")

    @property
    def horizon(self) -> float:
        """Session length T in time units."""
        return self.n_steps * self.dt

    @property
    def total_steps(self) -> int:
        return self.burn_in_steps + self.n_steps


@dataclass(frozen=True, slots=True)
class MakerConfig:
    """Settings of the market maker that do not belong to a particular strategy."""

    inventory_limit: int = 10
    """Reference limit used to report time spent at the limit for every strategy.

    Only AdaptiveAS enforces a limit; it carries its own copy in its parameters.
    """


@dataclass(frozen=True, slots=True)
class FixedSpreadParams:
    half_spread: float = 2.0
    quote_size: int = 2


@dataclass(frozen=True, slots=True)
class InventorySkewParams:
    gamma: float = 1e-3
    sigma: float = 0.30
    half_spread: float = 2.0
    quote_size: int = 2


@dataclass(frozen=True, slots=True)
class AvellanedaStoikovParams:
    gamma: float = 1e-3
    sigma: float = 0.30
    k: float = 0.65
    quote_size: int = 2


@dataclass(frozen=True, slots=True)
class EstimatorConfig:
    """Settings of the online sigma and k estimators used by AdaptiveAS."""

    sigma_sample_every: int = 25
    """Mid is sampled every this many steps, to dilute bid-ask bounce."""
    sigma_halflife: float = 3_000.0
    """Half-life of the exponentially weighted variance, in time units."""
    sigma_prior_weight: float = 1_000.0
    """The prior counts as this many time units of observation."""
    k_halflife: float = 400.0
    """Half-life of the exponentially weighted depth average, in market orders."""
    k_prior_weight: float = 50.0
    """The prior counts as this many observed market orders."""
    k_min: float = 0.02
    k_max: float = 5.0


@dataclass(frozen=True, slots=True)
class AdaptiveASParams:
    """Avellaneda-Stoikov with an inventory limit, end-of-session flattening and,
    when ``online`` is true, sigma and k estimated from observed flow.

    With ``online`` false, ``sigma`` and ``k`` are used as given (the oracle
    version). With ``online`` true they are the estimators' priors.
    """

    gamma: float = 1e-3
    sigma: float = 0.30
    k: float = 0.65
    quote_size: int = 2
    inventory_limit: int = 10
    flatten_fraction: float = 0.05
    """Positions are worked down to zero over this final fraction of the session."""
    online: bool = False
    estimator: EstimatorConfig = field(default_factory=EstimatorConfig)


StrategyParams = Union[
    FixedSpreadParams, InventorySkewParams, AvellanedaStoikovParams, AdaptiveASParams
]


@dataclass(frozen=True, slots=True)
class AnalysisConfig:
    """Settings of the metrics and statistics layer."""

    markout_horizons: tuple[int, ...] = (1, 10, 100, 1000)
    """Markout horizons in steps after each fill."""
    ci_level: float = 0.95
    power: float = 0.80
    """Target power for the seeds-needed calculation."""
    n_bootstrap: int = 2_000
    bootstrap_seed: int = 20_261_116
    """Seed of the Generator used for bootstrap resampling."""
    tail_quantile: float = 0.05


@dataclass(frozen=True, slots=True)
class StrategyDefaults:
    """The parameter values every experiment starts from.

    ``sigma`` is the true volatility of the generating process. ``k`` is the decay
    of fill intensity with distance from mid, measured by the ``calibrate``
    experiment on the default flow (it is not ``FlowConfig.background_decay``,
    which governs where background orders are placed, not how often a quote at a
    given distance is hit). ``gamma`` and ``half_spread`` were chosen for the best
    Sharpe-style ratio on tuning seeds (1,000,000 onward), which are disjoint from
    the seeds any reported result uses.
    """

    sigma: float = 0.30
    k: float = 0.65
    gamma: float = 1e-3
    half_spread: float = 2.0
    quote_size: int = 2
    inventory_limit: int = 10
    flatten_fraction: float = 0.05
    estimator: EstimatorConfig = field(default_factory=EstimatorConfig)

    def fixed_spread(self, half_spread: float | None = None) -> FixedSpreadParams:
        return FixedSpreadParams(
            half_spread=self.half_spread if half_spread is None else half_spread,
            quote_size=self.quote_size,
        )

    def inventory_skew(self, gamma: float | None = None) -> InventorySkewParams:
        return InventorySkewParams(
            gamma=self.gamma if gamma is None else gamma,
            sigma=self.sigma,
            half_spread=self.half_spread,
            quote_size=self.quote_size,
        )

    def avellaneda_stoikov(self, gamma: float | None = None) -> AvellanedaStoikovParams:
        return AvellanedaStoikovParams(
            gamma=self.gamma if gamma is None else gamma,
            sigma=self.sigma,
            k=self.k,
            quote_size=self.quote_size,
        )

    def adaptive(
        self,
        *,
        online: bool = False,
        gamma: float | None = None,
        sigma: float | None = None,
        k: float | None = None,
    ) -> AdaptiveASParams:
        return AdaptiveASParams(
            gamma=self.gamma if gamma is None else gamma,
            sigma=self.sigma if sigma is None else sigma,
            k=self.k if k is None else k,
            quote_size=self.quote_size,
            inventory_limit=self.inventory_limit,
            flatten_fraction=self.flatten_fraction,
            online=online,
            estimator=self.estimator,
        )


@dataclass(frozen=True, slots=True)
class ExperimentConfig:
    """Grids and sample sizes of the experiment suite."""

    n_seeds: int = 200
    base_seed: int = 0
    """Seeds are ``base_seed, base_seed + 1, ...``; every experiment reuses them."""
    half_spread_grid: tuple[float, ...] = (0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 14.0)
    gamma_grid: tuple[float, ...] = (0.0, 1e-5, 3e-5, 1e-4, 3e-4, 1e-3, 3e-3, 1e-2)
    frontier_half_spreads: tuple[float, ...] = (1.0, 1.5, 2.0, 3.0, 4.0, 6.0)
    """FixedSpread half-spreads drawn on the frontier for comparison."""
    phi_grid: tuple[float, ...] = (0.0, 0.15, 0.30, 0.45, 0.60, 0.75, 0.90, 1.0)
    phi_half_spread_grid: tuple[float, ...] = (0.5, 1.0, 2.0, 3.0, 4.0, 6.0)
    jump_seed_multiple: int = 2
    """The jump test uses this many times ``n_seeds``: a 5th percentile needs more."""
    jump_probability: float = 1.0
    """Jump probability per session in the stress regime."""
    prior_misspecification: float = 2.0
    """Factor by which the misspecified online variants' priors are off."""
    trace_seeds: int = 3
    """Sessions per variant whose estimator paths are drawn."""
    showcase_seed: int = 7
    showcase_window: tuple[int, int] = (4_000, 4_600)
    """Steps shown in the zoomed quote-and-fill panel."""
    calibration_sessions: int = 30
    calibration_base_seed: int = 1_000_000
    """Calibration uses the tuning seed range, not the reporting seeds."""

    def __post_init__(self) -> None:
        if self.n_seeds < 2:
            raise ValueError("n_seeds must be at least 2")

    @property
    def seeds(self) -> tuple[int, ...]:
        return tuple(range(self.base_seed, self.base_seed + self.n_seeds))