"""Statistical and reproducibility tests of the order-flow generator.

Tolerances are several standard errors wide at the sample sizes used, and every
test runs from fixed seeds, so none of them is flaky.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from mmsim.config import FlowConfig, SizeDistribution
from mmsim.flow import (
    background_arrival_rate,
    background_distance_pmf,
    draw_background_orders,
    draw_market_orders,
    generate_tape,
    simulate_latent_price,
    spawn_generators,
)

CFG = FlowConfig(n_steps=20_000, burn_in_steps=500)


def test_same_seed_gives_identical_tape() -> None:
    a, b = generate_tape(CFG, 7), generate_tape(CFG, 7)
    for group in ("latent", "market", "background"):
        for x, y in zip(getattr(a, group), getattr(b, group)):
            assert np.array_equal(x, y)
    c = generate_tape(CFG, 8)
    assert not np.array_equal(a.latent.price, c.latent.price)
    assert a.market.step.size != c.market.step.size or not np.array_equal(a.market.step, c.market.step)


def test_generation_ignores_global_numpy_state() -> None:
    np.random.seed(1)
    a = generate_tape(CFG, 3)
    np.random.seed(2)
    np.random.random(100)
    b = generate_tape(CFG, 3)
    assert np.array_equal(a.latent.price, b.latent.price)
    assert np.array_equal(a.market.size, b.market.size)
    assert np.array_equal(a.background.cancel_step, b.background.cancel_step)


def test_tape_does_not_depend_on_phi() -> None:
    """Common random numbers: phi only reinterprets the pre-drawn uniforms."""
    low = generate_tape(replace(CFG, phi=0.1), 11)
    high = generate_tape(replace(CFG, phi=0.7), 11)
    assert np.array_equal(low.market.step, high.market.step)
    assert np.array_equal(low.market.informed_u, high.market.informed_u)
    assert np.array_equal(low.latent.price, high.latent.price)
    # Every order informed at the lower phi is informed at the higher one.
    assert np.all((low.market.informed_u < 0.1) <= (high.market.informed_u < 0.7))


def test_components_use_independent_streams() -> None:
    """Changing one component's parameters leaves the other components' draws alone."""
    base = generate_tape(CFG, 5)
    busier = generate_tape(replace(CFG, mu=1.0, background_intensity=0.2), 5)
    assert np.array_equal(base.latent.price, busier.latent.price)
    assert base.market.step.size != busier.market.step.size


# --------------------------------------------------------------------- latent price


def test_latent_price_is_arithmetic_brownian_motion() -> None:
    gens = spawn_generators(0)
    path = simulate_latent_price(CFG, gens.diffusion, gens.jump)
    assert path.jump_step == -1 and path.jump_size == 0.0
    assert path.price.size == CFG.total_steps
    assert np.all(path.price[: CFG.burn_in_steps] == CFG.initial_price)  # flat in burn-in
    increments = np.diff(path.price[CFG.burn_in_steps - 1 :])
    assert increments.size == CFG.n_steps
    # sd of the sample sd is sigma / sqrt(2n), about 0.5% here.
    assert increments.std() == pytest.approx(CFG.sigma, rel=0.03)
    assert abs(increments.mean()) < 4 * CFG.sigma / np.sqrt(CFG.n_steps)
    # Increments are uncorrelated.
    assert abs(np.corrcoef(increments[:-1], increments[1:])[0, 1]) < 0.03


def test_latent_volatility_scales_with_sqrt_dt() -> None:
    cfg = replace(CFG, dt=0.25)
    gens = spawn_generators(1)
    path = simulate_latent_price(cfg, gens.diffusion, gens.jump)
    increments = np.diff(path.price[cfg.burn_in_steps :])
    assert increments.std() == pytest.approx(cfg.sigma * 0.5, rel=0.03)


def test_terminal_variance_across_seeds() -> None:
    cfg = replace(CFG, n_steps=2_000, burn_in_steps=0)
    terminal = []
    for seed in range(400):
        gens = spawn_generators(seed)
        terminal.append(simulate_latent_price(cfg, gens.diffusion, gens.jump).price[-1])
    expected_sd = cfg.sigma * np.sqrt(cfg.n_steps * cfg.dt)
    assert np.std(terminal) == pytest.approx(expected_sd, rel=0.12)
    assert abs(np.mean(terminal) - cfg.initial_price) < 4 * expected_sd / np.sqrt(400)


# --------------------------------------------------------------------------- jumps


def test_jump_fires_inside_window_with_minimum_size() -> None:
    cfg = replace(CFG, jump_probability=1.0)
    for seed in range(50):
        gens = spawn_generators(seed)
        path = simulate_latent_price(cfg, gens.diffusion, gens.jump)
        session_step = path.jump_step - cfg.burn_in_steps
        assert 0.2 * cfg.n_steps <= session_step < 0.8 * cfg.n_steps
        assert abs(path.jump_size) >= cfg.jump_min_size


def test_jump_is_a_step_added_to_the_same_diffusion() -> None:
    quiet_gens, jumpy_gens = spawn_generators(4), spawn_generators(4)
    quiet = simulate_latent_price(CFG, quiet_gens.diffusion, quiet_gens.jump)
    jumpy = simulate_latent_price(
        replace(CFG, jump_probability=1.0), jumpy_gens.diffusion, jumpy_gens.jump
    )
    difference = jumpy.price - quiet.price
    assert np.all(difference[: jumpy.jump_step] == 0.0)
    assert np.allclose(difference[jumpy.jump_step :], jumpy.jump_size)


def test_jump_frequency_sign_and_tail() -> None:
    cfg = replace(CFG, n_steps=200, burn_in_steps=0, jump_probability=0.3)
    sizes = []
    n = 4_000
    for seed in range(n):
        gens = spawn_generators(seed)
        path = simulate_latent_price(cfg, gens.diffusion, gens.jump)
        if path.jump_step >= 0:
            sizes.append(path.jump_size)
    jumps = np.asarray(sizes)
    assert jumps.size / n == pytest.approx(0.3, abs=0.03)
    assert (jumps > 0).mean() == pytest.approx(0.5, abs=0.06)
    # Pareto tail: P(|J| > 2 x_m) = 2 ** -alpha.
    tail = (np.abs(jumps) > 2 * cfg.jump_min_size).mean()
    assert tail == pytest.approx(2.0 ** -cfg.jump_tail_exponent, abs=0.03)


# ------------------------------------------------------------------- market orders


def test_market_order_arrivals_are_poisson() -> None:
    cfg = replace(CFG, n_steps=4_000)
    counts = [draw_market_orders(cfg, np.random.default_rng(s)).step.size for s in range(300)]
    expected = cfg.mu * cfg.horizon
    assert np.mean(counts) == pytest.approx(expected, rel=0.02)
    assert np.var(counts) == pytest.approx(expected, rel=0.25)  # Poisson: variance = mean


def test_market_order_fields() -> None:
    orders = draw_market_orders(replace(CFG, n_steps=200_000), np.random.default_rng(0))
    n = orders.step.size
    assert np.all(np.diff(orders.step) >= 0)
    assert orders.step.min() >= CFG.burn_in_steps  # nothing arrives during burn-in
    assert (orders.informed_u < CFG.phi).mean() == pytest.approx(CFG.phi, abs=0.01)
    assert (orders.side_u < 0.5).mean() == pytest.approx(0.5, abs=0.01)
    dist = CFG.market_order_sizes
    for size, prob in zip(dist.sizes, dist.probs):
        assert (orders.size == size).mean() == pytest.approx(prob, abs=4 * np.sqrt(prob / n) + 1e-3)
    assert orders.size.mean() == pytest.approx(dist.mean, rel=0.02)


def test_configurable_size_distribution() -> None:
    cfg = replace(CFG, market_order_sizes=SizeDistribution((7,), (1.0,)))
    assert np.all(draw_market_orders(cfg, np.random.default_rng(0)).size == 7)


# ------------------------------------------------------------- background liquidity


def test_background_intensity_decays_exponentially_in_distance() -> None:
    cfg = replace(CFG, n_steps=400_000)
    orders = draw_background_orders(cfg, np.random.default_rng(0))
    counts = np.bincount(orders.distance, minlength=cfg.background_max_distance + 1)[1:]
    assert orders.distance.min() >= 1 and orders.distance.max() <= cfg.background_max_distance
    distances = np.arange(1, 16)
    slope, intercept = np.polyfit(distances, np.log(counts[:15]), 1)
    assert slope == pytest.approx(-cfg.background_decay, abs=0.004)
    # Level: counts at distance d, per side per time unit, equal A * exp(-k * d).
    rate_at_1 = counts[0] / (2 * cfg.total_steps * cfg.dt)
    assert rate_at_1 == pytest.approx(
        cfg.background_intensity * np.exp(-cfg.background_decay), rel=0.03
    )


def test_background_arrival_rate_and_sides() -> None:
    cfg = replace(CFG, n_steps=100_000)
    orders = draw_background_orders(cfg, np.random.default_rng(1))
    expected = 2 * background_arrival_rate(cfg) * cfg.dt * cfg.total_steps
    assert orders.step.size == pytest.approx(expected, rel=0.02)
    assert (orders.side == 1).mean() == pytest.approx(0.5, abs=0.01)
    assert set(np.unique(orders.side)) == {-1, 1}
    assert np.all(np.diff(orders.step) >= 0)
    assert background_distance_pmf(cfg).sum() == pytest.approx(1.0)


def test_background_lifetimes_match_cancellation_hazard() -> None:
    cfg = replace(CFG, n_steps=100_000)
    orders = draw_background_orders(cfg, np.random.default_rng(2))
    lifetime = (orders.cancel_step - orders.step) * cfg.dt
    assert lifetime.min() >= cfg.dt
    # Rounding up to whole steps adds about half a step to the exponential mean.
    assert lifetime.mean() == pytest.approx(1 / cfg.background_cancel_hazard + 0.5 * cfg.dt, rel=0.02)
    # Memoryless: the survival function is exponential, P(L > t) = exp(-hazard * t).
    for t in (50, 100, 200):
        assert (lifetime > t).mean() == pytest.approx(np.exp(-cfg.background_cancel_hazard * t), abs=0.01)


# ---------------------------------------------------------------------- validation


@pytest.mark.parametrize(
    "kwargs",
    [
        {"phi": 1.2},
        {"phi": -0.1},
        {"n_steps": 0},
        {"dt": 0.0},
        {"sigma": -1.0},
        {"background_decay": 0.0},
        {"background_cancel_hazard": 0.0},
        {"jump_probability": 2.0},
        {"jump_window": (0.9, 0.1)},
        {"background_anchor_weight": 1.5},
    ],
)
def test_invalid_flow_config_is_rejected(kwargs) -> None:
    with pytest.raises(ValueError):
        FlowConfig(**kwargs)


def test_size_distribution_validation_and_power_law() -> None:
    dist = SizeDistribution.power_law((1, 2, 4), 2.0)
    assert sum(dist.probs) == pytest.approx(1.0)
    assert dist.probs[0] / dist.probs[1] == pytest.approx(4.0)
    assert dist.probs[1] / dist.probs[2] == pytest.approx(4.0)
    with pytest.raises(ValueError):
        SizeDistribution((1, 2), (0.5, 0.4))
    with pytest.raises(ValueError):
        SizeDistribution((0, 2), (0.5, 0.5))
    with pytest.raises(ValueError):
        SizeDistribution((1,), (0.5, 0.5))
