"""End-to-end tests of a simulated session: accounting, determinism, model behaviour."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from mmsim.book import Fill, replay
from mmsim.config import (
    AdaptiveASParams,
    AvellanedaStoikovParams,
    FixedSpreadParams,
    FlowConfig,
    InventorySkewParams,
)
from mmsim.simulator import OWNER_INFORMED, OWNER_MAKER, SessionResult, run_session
from mmsim.strategies import BookState, Quotes, Strategy, build_strategy

CFG = FlowConfig(n_steps=2_500, burn_in_steps=300)

ALL_PARAMS = [
    FixedSpreadParams(half_spread=1.0),
    InventorySkewParams(gamma=2e-3, half_spread=1.0),
    AvellanedaStoikovParams(gamma=2e-3, k=0.6),
    AdaptiveASParams(gamma=2e-3, k=0.6, inventory_limit=12, flatten_fraction=0.1),
    AdaptiveASParams(gamma=2e-3, k=0.6, inventory_limit=12, flatten_fraction=0.1, online=True),
]


def run(params, seed: int = 0, cfg: FlowConfig = CFG, **kwargs) -> SessionResult:
    return run_session(cfg, build_strategy(params, cfg), seed, **kwargs)


def assert_results_equal(a: SessionResult, b: SessionResult) -> None:
    for name in SessionResult.__slots__:
        x, y = getattr(a, name), getattr(b, name)
        if isinstance(x, np.ndarray):
            assert np.array_equal(x, y, equal_nan=x.dtype.kind == "f"), name
        elif isinstance(x, dict):
            assert x.keys() == y.keys()
            for key in x:
                assert np.array_equal(x[key], y[key]), key
        else:
            assert x == y, name


@pytest.mark.parametrize("params", ALL_PARAMS, ids=lambda p: type(p).__name__)
def test_same_seed_is_bit_for_bit_reproducible(params) -> None:
    np.random.seed(123)
    first = run(params, seed=5)
    np.random.seed(456)  # global numpy state must be irrelevant
    np.random.random(10)
    second = run(params, seed=5)
    assert_results_equal(first, second)
    assert not np.array_equal(first.latent, run(params, seed=6).latent)


@pytest.mark.parametrize("params", ALL_PARAMS, ids=lambda p: type(p).__name__)
def test_cash_and_inventory_accounts_match_the_fills(params) -> None:
    result = run(params, seed=1)
    assert result.fill_step.size > 0
    signed = result.fill_side * result.fill_qty
    assert result.inventory[-1] == signed.sum()
    assert result.cash[-1] == -(signed * result.fill_price).sum()
    # The whole inventory and cash paths, not just their end points.
    n = CFG.n_steps
    inventory_path = np.cumsum(np.bincount(result.fill_step, weights=signed, minlength=n))
    cash_path = np.cumsum(
        np.bincount(result.fill_step, weights=-signed * result.fill_price, minlength=n)
    )
    assert np.array_equal(result.inventory, inventory_path.astype(np.int64))
    assert np.array_equal(result.cash, cash_path.astype(np.int64))
    assert np.all(np.diff(result.fill_step) >= 0)


@pytest.mark.parametrize("params", ALL_PARAMS, ids=lambda p: type(p).__name__)
def test_recorded_fills_agree_with_the_book_event_log(params) -> None:
    result = run(params, seed=2, keep_events=True, check_invariants=True)
    assert result.events is not None
    from_log = []
    for event in result.events:
        if not isinstance(event, Fill):
            continue
        if event.resting_owner == OWNER_MAKER:
            from_log.append(
                (-event.aggressor_side, event.price, event.qty, event.aggressor_owner == OWNER_INFORMED, False)
            )
        elif event.aggressor_owner == OWNER_MAKER:
            from_log.append((event.aggressor_side, event.price, event.qty, False, True))
    recorded = list(
        zip(
            result.fill_side.tolist(),
            result.fill_price.tolist(),
            result.fill_qty.tolist(),
            result.fill_informed.tolist(),
            result.fill_aggressive.tolist(),
        )
    )
    assert recorded == from_log
    # The log alone rebuilds the session's book, event for event.
    assert replay(result.events).events == result.events


def test_quotes_are_passive_and_ordered() -> None:
    for params in ALL_PARAMS[:3]:
        result = run(params, seed=3, check_invariants=True)
        both = np.isfinite(result.bid_price) & np.isfinite(result.ask_price)
        assert both.all()
        assert np.all(result.bid_price < result.ask_price)
        assert not result.fill_aggressive.any()  # these strategies never take liquidity
        # Every passive fill executes at the quote the maker had resting that step.
        bought = result.fill_side > 0
        assert np.array_equal(
            result.fill_price[bought], result.bid_price[result.fill_step[bought]]
        )
        assert np.array_equal(
            result.fill_price[~bought], result.ask_price[result.fill_step[~bought]]
        )


def test_fixed_spread_quotes_sit_the_requested_distance_from_mid() -> None:
    cfg = replace(CFG, phi=0.0)
    result = run(FixedSpreadParams(half_spread=3.0), seed=4, cfg=cfg)
    # Quotes are placed from the start-of-step mid, recorded mid is end-of-step, so
    # compare the quoted spread, which does not depend on which mid was used.
    width = result.ask_price - result.bid_price
    assert set(np.unique(width)) <= {6.0, 7.0}  # 6 on an integer mid, 7 on a half-tick mid


def test_informed_fraction_extremes() -> None:
    none = run(FixedSpreadParams(half_spread=0.5), seed=7, cfg=replace(CFG, phi=0.0))
    assert none.n_informed_orders == 0 and not none.fill_informed.any()
    everyone = run(FixedSpreadParams(half_spread=0.5), seed=7, cfg=replace(CFG, phi=1.0))
    assert everyone.n_informed_orders == everyone.n_market_orders > 0
    assert everyone.fill_informed.all()
    partial = run(FixedSpreadParams(half_spread=0.5), seed=7, cfg=replace(CFG, phi=0.3))
    assert partial.n_informed_orders / partial.n_market_orders == pytest.approx(0.3, abs=0.06)
    # All three share arrivals, so the number of market orders is identical.
    assert none.n_market_orders == everyone.n_market_orders == partial.n_market_orders


def test_informed_fills_are_adversely_selected() -> None:
    """Informed traders hit the side the latent price has already moved through."""
    cfg = replace(CFG, n_steps=6_000, phi=0.4)
    informed_edge, uninformed_edge = [], []
    for seed in range(6):
        r = run(FixedSpreadParams(half_spread=0.5), seed=seed, cfg=cfg)
        edge = r.fill_side * (r.latent[r.fill_step] - r.fill_price)
        informed_edge.append(np.average(edge[r.fill_informed], weights=r.fill_qty[r.fill_informed]))
        uninformed_edge.append(
            np.average(edge[~r.fill_informed], weights=r.fill_qty[~r.fill_informed])
        )
    assert np.mean(informed_edge) < 0 < np.mean(uninformed_edge)
    assert all(i < u for i, u in zip(informed_edge, uninformed_edge))


def test_selective_informed_traders_only_take_profitable_trades() -> None:
    literal_cfg = replace(CFG, phi=0.5)
    selective_cfg = replace(literal_cfg, informed_selective=True)
    literal = run(FixedSpreadParams(half_spread=1.0), seed=8, cfg=literal_cfg)
    selective = run(FixedSpreadParams(half_spread=1.0), seed=8, cfg=selective_cfg, keep_events=True)
    assert 0 < selective.n_informed_orders < literal.n_informed_orders
    # Every informed order's first fill is on the right side of the latent price.
    assert selective.events is not None
    first_fill: dict[int, Fill] = {}
    for event in selective.events:
        if isinstance(event, Fill) and event.aggressor_owner == OWNER_INFORMED:
            first_fill.setdefault(event.aggressor_id, event)
    assert len(first_fill) == selective.n_informed_orders
    latent = np.concatenate((np.full(CFG.burn_in_steps, CFG.initial_price), selective.latent))
    for fill in first_fill.values():
        s = latent[int(fill.ts)]
        assert (s - fill.price) * fill.aggressor_side > 0


def test_strategies_share_random_inputs_on_the_same_seed() -> None:
    results = [run(params, seed=9) for params in ALL_PARAMS]
    for other in results[1:]:
        assert np.array_equal(results[0].latent, other.latent)
        assert results[0].n_market_orders == other.n_market_orders


def test_adaptive_respects_limit_and_ends_flat() -> None:
    params = AdaptiveASParams(gamma=1e-4, k=0.6, inventory_limit=6, flatten_fraction=0.1)
    for seed in range(5):
        result = run(params, seed=seed, check_invariants=True)
        assert np.abs(result.inventory).max() <= 6
        assert result.inventory[-1] == 0
        window_start = int(CFG.n_steps * 0.9)
        assert np.all(result.fill_step[result.fill_aggressive] >= window_start)
        # Inside the window the position only ever shrinks.
        tail = np.abs(result.inventory[window_start - 1 :])
        assert np.all(np.diff(tail) <= 0)
        assert set(result.diagnostics) == {"sigma_hat", "k_hat"}
        assert result.diagnostics["sigma_hat"].size == CFG.n_steps


def test_online_estimates_move_and_oracle_estimates_do_not() -> None:
    oracle = run(ALL_PARAMS[3], seed=10)
    online = run(ALL_PARAMS[4], seed=10)
    assert np.all(oracle.diagnostics["sigma_hat"] == 0.30)
    assert np.all(oracle.diagnostics["k_hat"] == 0.6)
    assert np.ptp(online.diagnostics["sigma_hat"]) > 0
    assert np.ptp(online.diagnostics["k_hat"]) > 0
    assert np.all(online.diagnostics["sigma_hat"] > 0)


def test_jump_is_reported_in_session_steps() -> None:
    cfg = replace(CFG, jump_probability=1.0)
    result = run(FixedSpreadParams(), seed=11, cfg=cfg)
    assert 0 <= result.jump_step < CFG.n_steps
    move = result.latent[result.jump_step] - result.latent[result.jump_step - 1]
    assert move == pytest.approx(result.jump_size, abs=6 * cfg.sigma)
    assert abs(result.jump_size) >= cfg.jump_min_size
    quiet = run(FixedSpreadParams(), seed=11)
    assert quiet.jump_step == -1 and quiet.jump_size == 0.0


def test_book_mid_tracks_the_latent_price() -> None:
    result = run(FixedSpreadParams(half_spread=2.0), seed=12, cfg=replace(CFG, n_steps=8_000))
    assert np.isfinite(result.spread).mean() > 0.999  # the book is essentially never one-sided
    assert 1.0 <= np.nanmean(result.spread) <= 8.0
    assert np.std(result.latent - result.mid) < 6.0
    assert np.corrcoef(result.latent, result.mid)[0, 1] > 0.9


def test_a_strategy_that_posts_through_the_book_is_treated_as_taking() -> None:
    class Crosser(Strategy):
        name = "Crosser"

        def quote(self, book: BookState, inventory: int, time_remaining: float) -> Quotes:
            if inventory == 0 and book.best_ask is not None:
                return Quotes(book.best_ask + 1, 1, None, 0, 0)  # bid above the offer
            return Quotes(None, 0, None, 0, 0)

    result = run_session(CFG, Crosser(), 13, check_invariants=True)
    assert result.fill_aggressive.all() and result.fill_side[0] == 1
    assert result.inventory[-1] == result.fill_qty.sum() == 1
    assert result.cash[-1] == -result.fill_price[0]
