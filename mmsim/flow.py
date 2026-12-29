"""Order-flow generation.

Everything random about a session is drawn here, up front, into a :class:`FlowTape`
of plain arrays. The simulator then resolves the tape against the live book: a
background limit order is stored as "side, distance, size, lifetime" and only
becomes a price when it arrives; an informed market order is stored as an arrival
time and a size and only picks its direction when it sees the book.

Drawing first and resolving later has two consequences that the experiments rely
on. Sessions are exactly reproducible from a seed, and two runs with the same seed
share the same latent price path, the same arrival times and the same sizes
whatever the strategy or the informed fraction (a market order is informed when its
pre-drawn uniform is below ``phi``, so raising ``phi`` only ever converts
uninformed orders to informed ones).

Each stochastic component has its own Generator, spawned from one SeedSequence, so
changing how many variates one component consumes never shifts another's stream.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import NamedTuple

import numpy as np
from numpy.typing import NDArray

from mmsim.config import FlowConfig, SizeDistribution

__all__ = [
    "BackgroundOrders",
    "FlowGenerators",
    "FlowTape",
    "LatentPath",
    "MarketOrders",
    "background_arrival_rate",
    "background_distance_pmf",
    "draw_background_orders",
    "draw_market_orders",
    "generate_tape",
    "simulate_latent_price",
    "spawn_generators",
]

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]


class FlowGenerators(NamedTuple):
    """One independent Generator per stochastic component."""

    diffusion: np.random.Generator
    jump: np.random.Generator
    market: np.random.Generator
    background: np.random.Generator


def spawn_generators(seed: int) -> FlowGenerators:
    children = np.random.SeedSequence(seed).spawn(len(FlowGenerators._fields))
    return FlowGenerators(*(np.random.default_rng(child) for child in children))


class LatentPath(NamedTuple):
    price: FloatArray
    """Latent price at every step, burn-in included (flat during burn-in)."""
    jump_step: int
    """Index into ``price`` of the first step after the jump, or -1 if no jump."""
    jump_size: float


class MarketOrders(NamedTuple):
    step: IntArray
    """Arrival step of each market order, sorted ascending."""
    informed_u: FloatArray
    """Uniform(0, 1); the order is informed when this is below ``phi``."""
    side_u: FloatArray
    """Uniform(0, 1); an uninformed order buys when this is below one half."""
    size: IntArray


class BackgroundOrders(NamedTuple):
    step: IntArray
    """Arrival step of each background limit order, sorted ascending."""
    side: IntArray
    """+1 for a bid, -1 for an ask."""
    distance: IntArray
    """Distance from the reference price in ticks, at least 1."""
    size: IntArray
    cancel_step: IntArray
    """Step at which the order is cancelled if it has not been filled."""


@dataclass(frozen=True, slots=True, eq=False)
class FlowTape:
    """All pre-drawn randomness for one session."""

    config: FlowConfig
    seed: int
    latent: LatentPath
    market: MarketOrders
    background: BackgroundOrders


def _draw_sizes(dist: SizeDistribution, n: int, rng: np.random.Generator) -> IntArray:
    return rng.choice(np.asarray(dist.sizes, dtype=np.int64), size=n, p=np.asarray(dist.probs))


def simulate_latent_price(
    cfg: FlowConfig, rng: np.random.Generator, jump_rng: np.random.Generator
) -> LatentPath:
    """Arithmetic Brownian motion on the step grid, plus at most one jump.

    ``S_{t+1} = S_t + sigma * sqrt(dt) * Z_t`` during the session; the price is held
    at its initial value through burn-in. The jump variates are always drawn, in a
    fixed order, so a session with and without the jump enabled shares the same
    diffusion and (when it fires) the same jump.
    """
    n, burn = cfg.n_steps, cfg.burn_in_steps
    increments = rng.standard_normal(n) * (cfg.sigma * math.sqrt(cfg.dt))
    price = np.empty(burn + n, dtype=np.float64)
    price[:burn] = cfg.initial_price
    price[burn:] = cfg.initial_price + np.cumsum(increments)

    fires = jump_rng.random() < cfg.jump_probability
    lo, hi = cfg.jump_window
    first = burn + int(lo * n)
    last = max(first + 1, burn + int(hi * n))
    step = int(jump_rng.integers(first, last))
    sign = 1.0 if jump_rng.random() < 0.5 else -1.0
    # Classical Pareto: magnitude >= jump_min_size with tail exponent alpha.
    magnitude = cfg.jump_min_size * (1.0 + float(jump_rng.pareto(cfg.jump_tail_exponent)))
    if not fires:
        return LatentPath(price, -1, 0.0)
    size = sign * magnitude
    price[step:] += size
    return LatentPath(price, step, size)


def draw_market_orders(cfg: FlowConfig, rng: np.random.Generator) -> MarketOrders:
    """Poisson arrivals at intensity ``mu`` over the session (none during burn-in)."""
    n = int(rng.poisson(cfg.mu * cfg.horizon))
    # Conditional on the count, Poisson arrival times are i.i.d. uniform.
    step = np.sort(rng.integers(cfg.burn_in_steps, cfg.total_steps, size=n))
    informed_u = rng.random(n)
    side_u = rng.random(n)
    size = _draw_sizes(cfg.market_order_sizes, n, rng)
    return MarketOrders(step, informed_u, side_u, size)


def background_distance_pmf(cfg: FlowConfig) -> FloatArray:
    """P(distance = d) for d = 1..max, proportional to ``exp(-k * d)``."""
    distances = np.arange(1, cfg.background_max_distance + 1, dtype=np.float64)
    weights = np.exp(-cfg.background_decay * distances)
    return weights / weights.sum()


def background_arrival_rate(cfg: FlowConfig) -> float:
    """Total limit-order arrival intensity per side: ``sum_d A * exp(-k * d)``."""
    distances = np.arange(1, cfg.background_max_distance + 1, dtype=np.float64)
    return float(cfg.background_intensity * np.exp(-cfg.background_decay * distances).sum())


def draw_background_orders(cfg: FlowConfig, rng: np.random.Generator) -> BackgroundOrders:
    """Background limit orders over burn-in and session.

    Arrivals at distance ``d`` on each side form a Poisson process of intensity
    ``A * exp(-k * d)``. Each order draws an exponential lifetime with rate equal
    to the cancellation hazard, which is the same thing as cancelling every resting
    order independently at that hazard rate.
    """
    total = cfg.total_steps
    rate_both_sides = 2.0 * background_arrival_rate(cfg)
    n = int(rng.poisson(rate_both_sides * cfg.dt * total))
    step = np.sort(rng.integers(0, total, size=n))
    side = np.where(rng.random(n) < 0.5, 1, -1).astype(np.int64)
    distance = rng.choice(
        np.arange(1, cfg.background_max_distance + 1, dtype=np.int64),
        size=n,
        p=background_distance_pmf(cfg),
    )
    size = _draw_sizes(cfg.background_sizes, n, rng)
    lifetime = rng.exponential(1.0 / cfg.background_cancel_hazard, size=n)
    lifetime_steps = np.maximum(1, np.ceil(lifetime / cfg.dt)).astype(np.int64)
    return BackgroundOrders(step, side, distance, size, step + lifetime_steps)


def generate_tape(cfg: FlowConfig, seed: int) -> FlowTape:
    """Draw every random quantity of one session from ``seed``."""
    gens = spawn_generators(seed)
    return FlowTape(
        config=cfg,
        seed=seed,
        latent=simulate_latent_price(cfg, gens.diffusion, gens.jump),
        market=draw_market_orders(cfg, gens.market),
        background=draw_background_orders(cfg, gens.background),
    )
