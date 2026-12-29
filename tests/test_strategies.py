"""Tests of the quoting strategies and the online estimators."""

from __future__ import annotations

import math

import numpy as np
import pytest

from mmsim.config import (
    AdaptiveASParams,
    AvellanedaStoikovParams,
    EstimatorConfig,
    FixedSpreadParams,
    FlowConfig,
    InventorySkewParams,
)
from mmsim.estimators import (
    FillIntensityEstimator,
    VolatilityEstimator,
    k_from_mean_excess,
    mean_excess_from_k,
)
from mmsim.strategies import (
    AdaptiveAS,
    AvellanedaStoikov,
    BookState,
    FixedSpread,
    InventorySkew,
    Quotes,
    as_liquidity_term,
    build_strategy,
    make_quotes,
    reservation_price,
    strategy_label,
)

WIDE = BookState(mid=1000.0, best_bid=980, best_ask=1020, bid_qty=5, ask_qty=5)
"""A book whose touch is far away, so passive clipping never interferes."""
TIGHT = BookState(mid=1000.5, best_bid=1000, best_ask=1001, bid_qty=5, ask_qty=5)


# ------------------------------------------------------------------------- formulas


def test_reservation_price_formula() -> None:
    assert reservation_price(100.0, 0, 0.1, 2.0, 50.0) == 100.0
    assert reservation_price(100.0, 3, 0.1, 2.0, 50.0) == pytest.approx(100.0 - 3 * 0.1 * 4.0 * 50.0)
    assert reservation_price(100.0, -3, 0.1, 2.0, 50.0) == pytest.approx(100.0 + 60.0)
    assert reservation_price(100.0, 5, 0.1, 2.0, 0.0) == 100.0  # no time left, no skew


@pytest.mark.parametrize("k", [0.05, 0.5, 3.0])
def test_liquidity_term_gamma_to_zero_limit(k: float) -> None:
    limit = 2.0 / k
    assert as_liquidity_term(0.0, k) == limit
    for gamma in (1e-300, 1e-30, 1e-12, 1e-9):
        value = as_liquidity_term(gamma, k)
        assert math.isfinite(value)
        assert value == pytest.approx(limit, rel=1e-7)


@pytest.mark.parametrize("k", [0.05, 0.5, 3.0])
def test_liquidity_term_matches_closed_form_and_is_continuous(k: float) -> None:
    for gamma in (1e-3, 0.1, 1.0, 25.0):
        assert as_liquidity_term(gamma, k) == pytest.approx((2 / gamma) * math.log(1 + gamma / k))
    # No kink where the implementation switches from the series to log1p.
    switch = 1e-6 * k
    below, above = as_liquidity_term(switch * (1 - 1e-9), k), as_liquidity_term(switch * (1 + 1e-9), k)
    assert below == pytest.approx(above, rel=1e-12)
    # Decreasing in gamma: a more risk-averse maker has a smaller liquidity term.
    grid = np.logspace(-12, 2, 200)
    values = np.array([as_liquidity_term(g, k) for g in grid])
    assert np.all(np.diff(values) <= 1e-12)


def test_liquidity_term_rejects_bad_inputs() -> None:
    with pytest.raises(ValueError):
        as_liquidity_term(-0.1, 1.0)
    with pytest.raises(ValueError):
        as_liquidity_term(0.1, 0.0)


# ------------------------------------------------------------------------ rounding


def test_make_quotes_rounds_outward() -> None:
    quotes = make_quotes(1000.3, 1.5, WIDE, 2, 3)
    assert quotes == Quotes(998, 2, 1002, 3, 0)  # floor(998.8), ceil(1001.8)
    assert make_quotes(1000.0, 2.0, WIDE, 1, 1) == Quotes(998, 1, 1002, 1, 0)


def test_make_quotes_never_crosses_the_rest_of_the_book() -> None:
    # Reservation far above the book: the bid is pulled back below the best ask.
    high = make_quotes(1010.0, 1.0, TIGHT, 1, 1)
    assert high.bid_price == TIGHT.best_ask - 1
    assert high.ask_price > high.bid_price
    # Reservation far below the book: the ask is pushed up above the best bid.
    low = make_quotes(990.0, 1.0, TIGHT, 1, 1)
    assert low.ask_price == TIGHT.best_bid + 1
    assert low.bid_price < low.ask_price


def test_make_quotes_keeps_bid_below_ask_and_drops_empty_sides() -> None:
    zero = make_quotes(1000.0, 0.0, WIDE, 1, 1)
    assert zero.ask_price == zero.bid_price + 1
    one_sided = make_quotes(1000.0, 1.0, WIDE, 0, 2)
    assert one_sided.bid_price is None and one_sided.bid_size == 0
    assert one_sided.ask_price == 1001 and one_sided.ask_size == 2
    negative = make_quotes(1000.0, 1.0, WIDE, -3, 2)
    assert negative.bid_price is None and negative.bid_size == 0


def test_book_state_derived_quantities() -> None:
    state = BookState(mid=101.0, best_bid=100, best_ask=102, bid_qty=30, ask_qty=10)
    assert state.spread == 2
    assert state.microprice == pytest.approx((100 * 10 + 102 * 30) / 40)
    empty = BookState(mid=101.0, best_bid=None, best_ask=102, bid_qty=0, ask_qty=10)
    assert empty.spread is None and empty.microprice == 101.0


# ---------------------------------------------------------------------- strategies


def test_fixed_spread_is_symmetric_and_ignores_inventory() -> None:
    strategy = FixedSpread(FixedSpreadParams(half_spread=3.0, quote_size=4))
    flat = strategy.quote(WIDE, 0, 100.0)
    assert flat == Quotes(997, 4, 1003, 4, 0)
    assert strategy.quote(WIDE, 50, 1.0) == flat
    assert strategy.quote(WIDE, -50, 9999.0) == flat
    assert WIDE.mid - flat.bid_price == flat.ask_price - WIDE.mid


def test_inventory_skew_shifts_quotes_against_inventory() -> None:
    params = InventorySkewParams(gamma=0.01, sigma=0.5, half_spread=2.0, quote_size=1)
    strategy = InventorySkew(params)
    tau = 400.0
    shift = 0.01 * 0.25 * tau  # one tick per unit of inventory
    flat = strategy.quote(WIDE, 0, tau)
    long = strategy.quote(WIDE, 3, tau)
    short = strategy.quote(WIDE, -3, tau)
    assert flat == FixedSpread(FixedSpreadParams(2.0, 1)).quote(WIDE, 0, tau)
    assert long.bid_price == flat.bid_price - 3 * shift
    assert long.ask_price == flat.ask_price - 3 * shift
    assert short.bid_price == flat.bid_price + 3 * shift
    assert short.ask_price == flat.ask_price + 3 * shift
    # The skew fades as the session runs out.
    assert strategy.quote(WIDE, 3, 0.0) == flat


def test_avellaneda_stoikov_spread_formula() -> None:
    params = AvellanedaStoikovParams(gamma=0.02, sigma=0.4, k=0.5, quote_size=1)
    strategy = AvellanedaStoikov(params)
    for tau in (0.0, 50.0, 800.0):
        total = 0.02 * 0.16 * tau + (2 / 0.02) * math.log(1 + 0.02 / 0.5)
        assert 2 * strategy.half_spread(tau) == pytest.approx(total)
        quotes = strategy.quote(WIDE, 0, tau)
        assert quotes.bid_price == math.floor(1000.0 - total / 2)
        assert quotes.ask_price == math.ceil(1000.0 + total / 2)
    # Quotes are centred on the reservation price, not on mid.
    tau, q = 500.0, 4
    reservation = reservation_price(1000.0, q, 0.02, 0.4, tau)
    half = strategy.half_spread(tau)
    quotes = strategy.quote(WIDE, q, tau)
    assert quotes.bid_price == math.floor(reservation - half)
    assert quotes.ask_price == math.ceil(reservation + half)


def test_avellaneda_stoikov_at_zero_gamma_is_a_fixed_spread_of_two_over_k() -> None:
    strategy = AvellanedaStoikov(AvellanedaStoikovParams(gamma=0.0, sigma=0.4, k=0.5))
    assert strategy.half_spread(1e6) == pytest.approx(2.0)  # (2 / k) / 2
    assert strategy.quote(WIDE, 25, 1e6) == strategy.quote(WIDE, 0, 1.0)


def _adaptive(**overrides) -> AdaptiveAS:
    defaults = dict(
        gamma=1e-3, sigma=0.3, k=0.5, quote_size=2, inventory_limit=10, flatten_fraction=0.1
    )
    defaults.update(overrides)
    return AdaptiveAS(AdaptiveASParams(**defaults), horizon=1000.0, dt=1.0)


def test_adaptive_matches_avellaneda_stoikov_away_from_its_limits() -> None:
    adaptive = _adaptive()
    plain = AvellanedaStoikov(AvellanedaStoikovParams(gamma=1e-3, sigma=0.3, k=0.5, quote_size=2))
    for inventory in (-5, 0, 5):
        assert adaptive.quote(WIDE, inventory, 600.0) == plain.quote(WIDE, inventory, 600.0)


def test_adaptive_quotes_one_sided_at_the_inventory_limit() -> None:
    adaptive = _adaptive()
    at_long_limit = adaptive.quote(WIDE, 10, 600.0)
    assert at_long_limit.bid_price is None and at_long_limit.bid_size == 0
    assert at_long_limit.ask_size == 2
    at_short_limit = adaptive.quote(WIDE, -10, 600.0)
    assert at_short_limit.ask_price is None and at_short_limit.ask_size == 0
    assert at_short_limit.bid_size == 2
    # One unit below the limit the bid is cut so a fill cannot breach it.
    near = adaptive.quote(WIDE, 9, 600.0)
    assert near.bid_size == 1 and near.ask_size == 2
    # Beyond the limit (which only a parameter change could cause) it still only reduces.
    beyond = adaptive.quote(WIDE, 13, 600.0)
    assert beyond.bid_price is None and beyond.ask_size == 2


def test_adaptive_flattens_along_a_glide_path() -> None:
    adaptive = _adaptive()  # flatten window: last 100 time units
    # Enter the window long 8 with 100 left: allowed after this step is floor(8 * 99/100) = 7.
    first = adaptive.quote(TIGHT, 8, 100.0)
    assert first.bid_price is None  # never adds to the position
    assert first.market_qty == -1
    assert first.ask_price == TIGHT.best_ask and first.ask_size == 2
    # Half way through, holding 5: allowed floor(8 * 49/100) = 3, so sell 2 at market.
    middle = adaptive.quote(TIGHT, 5, 50.0)
    assert middle.market_qty == -2 and middle.ask_size == 2 and middle.bid_price is None
    # Already ahead of the path: no market order, just the passive reducing quote.
    ahead = adaptive.quote(TIGHT, 1, 50.0)
    assert ahead.market_qty == 0 and ahead.ask_size == 1
    # Final step: everything left goes to market and nothing rests.
    last = adaptive.quote(TIGHT, 3, 1.0)
    assert last == Quotes(None, 0, None, 0, -3)


def test_adaptive_flattens_a_short_position_by_buying() -> None:
    adaptive = _adaptive()
    quotes = adaptive.quote(TIGHT, -6, 100.0)
    assert quotes.ask_price is None
    assert quotes.bid_price == TIGHT.best_bid
    assert quotes.market_qty == 1  # floor(6 * 99/100) = 5 allowed
    assert adaptive.quote(TIGHT, -2, 1.0) == Quotes(None, 0, None, 0, 2)


def test_adaptive_quotes_nothing_once_flat_in_the_window() -> None:
    assert _adaptive().quote(TIGHT, 0, 40.0) == Quotes(None, 0, None, 0, 0)


def test_adaptive_oracle_ignores_observations_and_online_uses_them() -> None:
    oracle = _adaptive(online=False)
    assert oracle.observes_trades is False
    oracle.on_trade(25.0)
    oracle.quote(WIDE, 0, 900.0)
    assert oracle.current_estimates() == (0.3, 0.5)

    online = _adaptive(online=True, estimator=EstimatorConfig(k_prior_weight=1.0, k_halflife=5.0))
    assert online.observes_trades is True
    assert online.current_estimates() == pytest.approx((0.3, 0.5))  # the priors
    for _ in range(200):
        online.on_trade(6.5)  # market orders reaching far from mid: a small k
    sigma_hat, k_hat = online.current_estimates()
    assert k_hat == pytest.approx(math.log(1 + 1 / 6.0), rel=1e-3)
    online.quote(WIDE, 0, 900.0)
    assert online.diagnostics()["k_hat"][-1] == pytest.approx(k_hat)


def test_build_strategy_dispatch_and_labels() -> None:
    flow = FlowConfig()
    cases = [
        (FixedSpreadParams(), FixedSpread, "FixedSpread"),
        (InventorySkewParams(), InventorySkew, "InventorySkew"),
        (AvellanedaStoikovParams(), AvellanedaStoikov, "AvellanedaStoikov"),
        (AdaptiveASParams(online=False), AdaptiveAS, "AdaptiveAS (oracle)"),
        (AdaptiveASParams(online=True), AdaptiveAS, "AdaptiveAS (online)"),
    ]
    for params, cls, label in cases:
        assert isinstance(build_strategy(params, flow), cls)
        assert strategy_label(params) == label
    with pytest.raises(TypeError):
        build_strategy(object(), flow)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "factory",
    [
        lambda: FixedSpread(FixedSpreadParams(half_spread=-1.0)),
        lambda: FixedSpread(FixedSpreadParams(quote_size=0)),
        lambda: InventorySkew(InventorySkewParams(gamma=-1.0)),
        lambda: AvellanedaStoikov(AvellanedaStoikovParams(gamma=-1.0)),
        lambda: AvellanedaStoikov(AvellanedaStoikovParams(k=0.0)),
        lambda: AdaptiveAS(AdaptiveASParams(inventory_limit=0), 100.0, 1.0),
        lambda: AdaptiveAS(AdaptiveASParams(flatten_fraction=1.0), 100.0, 1.0),
    ],
)
def test_invalid_strategy_parameters_are_rejected(factory) -> None:
    with pytest.raises(ValueError):
        factory()


# ---------------------------------------------------------------------- estimators


def test_volatility_estimator_recovers_sigma_of_a_random_walk() -> None:
    rng = np.random.default_rng(0)
    true_sigma = 0.4
    cfg = EstimatorConfig(sigma_sample_every=10, sigma_halflife=50_000.0, sigma_prior_weight=100.0)
    estimator = VolatilityEstimator(cfg, prior_sigma=2.0, dt=1.0)
    assert estimator.sigma == pytest.approx(2.0)  # the prior, before any data
    path = 1000.0 + np.cumsum(rng.standard_normal(60_000) * true_sigma)
    for mid in path:
        estimator.update(float(mid))
    assert estimator.sigma == pytest.approx(true_sigma, rel=0.05)


def test_volatility_estimator_respects_dt_and_forgets() -> None:
    rng = np.random.default_rng(1)
    cfg = EstimatorConfig(sigma_sample_every=4, sigma_halflife=500.0, sigma_prior_weight=10.0)
    estimator = VolatilityEstimator(cfg, prior_sigma=0.1, dt=0.25)
    # Per-step sd 0.5 with dt = 0.25 is sigma = 1.0 per sqrt(time unit).
    for mid in np.cumsum(rng.standard_normal(40_000) * 0.5):
        estimator.update(float(mid))
    assert estimator.sigma == pytest.approx(1.0, rel=0.12)
    # A regime change is picked up within a few half-lives.
    last = 0.0
    for change in rng.standard_normal(40_000) * 0.1:
        last += float(change)
        estimator.update(last)
    assert estimator.sigma == pytest.approx(0.2, rel=0.15)


def test_fill_intensity_estimator_recovers_k() -> None:
    rng = np.random.default_rng(2)
    true_k = 0.35
    cfg = EstimatorConfig(k_halflife=1e9, k_prior_weight=10.0)
    estimator = FillIntensityEstimator(cfg, prior_k=2.0)
    assert estimator.k == pytest.approx(2.0)  # the prior
    # Depth excess geometric on {0, 1, ...} with P(X >= n) = exp(-k n).
    excess = rng.geometric(1 - math.exp(-true_k), size=40_000) - 1
    for x in excess:
        estimator.update(0.5 + float(x))
    assert estimator.k == pytest.approx(true_k, rel=0.03)


def test_k_helpers_and_clipping() -> None:
    for k in (0.1, 0.7, 2.0):
        assert k_from_mean_excess(mean_excess_from_k(k), 0.01, 10.0) == pytest.approx(k)
    assert k_from_mean_excess(0.0, 0.02, 5.0) == 5.0  # every order stops at the touch
    assert k_from_mean_excess(1e9, 0.02, 5.0) == 0.02
    cfg = EstimatorConfig(k_prior_weight=0.0, k_halflife=10.0)
    estimator = FillIntensityEstimator(cfg, prior_k=0.5)
    assert estimator.k == cfg.k_max  # no prior weight and no data
    estimator.update(0.2)  # depths inside the touch count as zero excess
    assert estimator.k == cfg.k_max
    with pytest.raises(ValueError):
        FillIntensityEstimator(cfg, prior_k=0.0)
    with pytest.raises(ValueError):
        VolatilityEstimator(cfg, prior_sigma=-1.0, dt=1.0)
