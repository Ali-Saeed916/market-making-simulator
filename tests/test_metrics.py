"""Tests of the metrics and statistics layer."""

from __future__ import annotations

import math
from collections import deque
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from mmsim.config import (
    AdaptiveASParams,
    AnalysisConfig,
    FixedSpreadParams,
    FlowConfig,
    InventorySkewParams,
    MakerConfig,
)
from mmsim.metrics import (
    LATENT_HORIZON,
    decompose_pnl,
    fifo_round_trips,
    markout_column,
    markout_table,
    paired_difference,
    pnl_paths,
    run_metrics,
    seeds_required,
    summarise,
    summarise_pnl,
)
from mmsim.simulator import SessionResult, run_session
from mmsim.strategies import build_strategy

ANALYSIS = AnalysisConfig(n_bootstrap=400)
MAKER = MakerConfig(inventory_limit=5)
CFG = FlowConfig(n_steps=2_500, burn_in_steps=300)


def craft(
    latent: list[float],
    fills: list[tuple[int, int, int, int]],
    *,
    informed: list[bool] | None = None,
    aggressive: list[bool] | None = None,
    fill_mid: list[float] | None = None,
) -> SessionResult:
    """Build a SessionResult by hand from ``(step, side, price, qty)`` fills."""
    n = len(latent)
    step = np.array([f[0] for f in fills], dtype=np.int64)
    side = np.array([f[1] for f in fills], dtype=np.int64)
    price = np.array([f[2] for f in fills], dtype=np.int64)
    qty = np.array([f[3] for f in fills], dtype=np.int64)
    signed = side * qty
    inventory = np.cumsum(np.bincount(step, weights=signed, minlength=n)).astype(np.int64)
    cash = np.cumsum(np.bincount(step, weights=-signed * price, minlength=n)).astype(np.int64)
    k = len(fills)
    return SessionResult(
        seed=0,
        strategy="crafted",
        config=FlowConfig(n_steps=n, burn_in_steps=0),
        latent=np.asarray(latent, dtype=np.float64),
        mid=np.asarray(latent, dtype=np.float64),
        spread=np.full(n, 2.0),
        inventory=inventory,
        cash=cash,
        bid_price=np.asarray(latent) - 1.0,
        ask_price=np.asarray(latent) + 1.0,
        fill_step=step,
        fill_side=side,
        fill_price=price,
        fill_qty=qty,
        fill_informed=np.array(informed if informed is not None else [False] * k, dtype=np.bool_),
        fill_aggressive=np.array(aggressive if aggressive is not None else [False] * k, dtype=np.bool_),
        fill_mid=np.asarray(fill_mid if fill_mid is not None else [latent[f[0]] for f in fills]),
        n_market_orders=k,
        n_informed_orders=0,
        jump_step=-1,
        jump_size=0.0,
    )


def brute_force_lots(fills: list[tuple[int, int, int, int]]):
    """Unit-by-unit FIFO lot matching; the obvious slow implementation."""
    longs: deque[tuple[int, int]] = deque()  # (step, price) per unit held long
    shorts: deque[tuple[int, int]] = deque()
    realised = 0
    holding = 0
    matched = 0
    for step, side, price, qty in fills:
        for _ in range(qty):
            if side > 0:
                if shorts:
                    open_step, sell_price = shorts.popleft()
                    realised += sell_price - price
                    holding += step - open_step
                    matched += 1
                else:
                    longs.append((step, price))
            elif longs:
                open_step, buy_price = longs.popleft()
                realised += price - buy_price
                holding += step - open_step
                matched += 1
            else:
                shorts.append((step, price))
    return realised, holding, matched, list(longs), list(shorts)


# --------------------------------------------------------------------- round trips


def test_fifo_round_trips_hand_example() -> None:
    # Buy 3 @ 100, sell 4 @ 103, buy 2 @ 101, sell 1 @ 99.
    fills = [(0, 1, 100, 3), (1, -1, 103, 4), (2, 1, 101, 2), (3, -1, 99, 1)]
    step, side, price, qty = (np.array(c, dtype=np.int64) for c in zip(*fills))
    trips = fifo_round_trips(step, side, price, qty)
    assert trips.qty.tolist() == [3, 1, 1]
    assert trips.buy_price.tolist() == [100, 101, 101]
    assert trips.sell_price.tolist() == [103, 103, 99]
    assert trips.pnl.tolist() == [9, 2, -2]
    assert trips.open_step.tolist() == [0, 1, 2]
    assert trips.close_step.tolist() == [1, 2, 3]


def test_fifo_round_trips_with_one_side_only() -> None:
    step = np.array([0, 1], dtype=np.int64)
    side = np.array([1, 1], dtype=np.int64)
    price = np.array([100, 101], dtype=np.int64)
    qty = np.array([2, 3], dtype=np.int64)
    assert fifo_round_trips(step, side, price, qty).qty.size == 0
    empty = np.zeros(0, dtype=np.int64)
    assert fifo_round_trips(empty, empty, empty, empty).qty.size == 0


@pytest.mark.parametrize("seed", range(25))
def test_decomposition_matches_brute_force_and_reconciles(seed: int) -> None:
    rng = np.random.default_rng(seed)
    n_steps, n_fills = 400, int(rng.integers(1, 120))
    steps = np.sort(rng.integers(0, n_steps, n_fills))
    bias = rng.uniform(0.2, 0.8)  # some seeds end long, some short, some near flat
    fills = [
        (int(s), 1 if rng.random() < bias else -1, int(1000 + rng.integers(-20, 21)), int(rng.integers(1, 9)))
        for s in steps
    ]
    latent = (1000 + np.cumsum(rng.standard_normal(n_steps))).tolist()
    result = craft(latent, fills)
    mark = latent[-1]

    realised, holding, matched, longs, shorts = brute_force_lots(fills)
    open_mtm = sum(mark - p for _, p in longs) + sum(p - mark for _, p in shorts)

    parts = decompose_pnl(result)
    assert parts.realised == realised
    assert parts.open_mtm == pytest.approx(open_mtm, abs=1e-7)
    assert parts.total == pytest.approx(result.cash[-1] + result.inventory[-1] * mark)
    assert abs(parts.residual) < 1e-7

    metrics = run_metrics(result, MAKER, ANALYSIS)
    assert metrics["matched_volume"] == matched
    if matched:
        assert metrics["holding_period"] == pytest.approx(holding / matched)
    else:
        assert math.isnan(metrics["holding_period"])
    # The second decomposition is exact too.
    edge = metrics["edge_uninformed"] + metrics["edge_informed"] + metrics["edge_aggressive"]
    assert edge + metrics["carry"] == pytest.approx(metrics["pnl"], abs=1e-6)

    paths = pnl_paths(result)
    assert paths["total"][-1] == pytest.approx(parts.total)
    assert paths["realised"][-1] == pytest.approx(parts.realised)
    assert paths["open_mtm"][-1] == pytest.approx(parts.open_mtm, abs=1e-7)
    assert np.allclose(paths["total"], paths["realised"] + paths["open_mtm"])


@pytest.mark.parametrize(
    "params",
    [
        FixedSpreadParams(half_spread=1.0),
        InventorySkewParams(gamma=2e-3, half_spread=1.0),
        AdaptiveASParams(gamma=2e-3, k=0.6, inventory_limit=10, flatten_fraction=0.1, online=True),
    ],
    ids=lambda p: type(p).__name__,
)
def test_pnl_reconciles_on_simulated_sessions(params) -> None:
    for seed in range(3):
        result = run_session(CFG, build_strategy(params, CFG), seed)
        metrics = run_metrics(result, MAKER, ANALYSIS)
        assert abs(metrics["pnl_recon_error"]) < 1e-6
        assert metrics["pnl_realised"] + metrics["pnl_open_mtm"] == pytest.approx(metrics["pnl"], abs=1e-6)
        edge = metrics["edge_uninformed"] + metrics["edge_informed"] + metrics["edge_aggressive"]
        assert edge + metrics["carry"] == pytest.approx(metrics["pnl"], abs=1e-6)
        assert all(isinstance(v, float) for v in metrics.values())


# ------------------------------------------------------------------------ markouts


def test_markout_sign_convention() -> None:
    latent = [100.0, 100.0, 103.0, 103.0, 103.0, 103.0]
    # Maker SELLS at 101 just before the price rises to 103: it was adversely selected.
    sold = craft(latent, [(1, -1, 101, 2)], informed=[True])
    m = run_metrics(sold, MAKER, replace(ANALYSIS, markout_horizons=(1, 3)))
    assert m[markout_column(0, "ask", "informed", "sum")] == 2 * (101 - 100)  # edge at the fill
    assert m[markout_column(1, "ask", "informed", "sum")] == 2 * (101 - 103)  # negative
    assert m[markout_column(1, "ask", "informed", "vol")] == 2
    assert m[markout_column(1, "bid", "informed", "vol")] == 0
    assert m[markout_column(1, "ask", "uninformed", "vol")] == 0
    # Maker BUYS at 99 before the same rise: a favourable markout.
    bought = craft(latent, [(1, 1, 99, 2)])
    m = run_metrics(bought, MAKER, replace(ANALYSIS, markout_horizons=(1, 3)))
    assert m[markout_column(1, "bid", "uninformed", "sum")] == 2 * (103 - 99)
    assert m[markout_column(3, "bid", "uninformed", "sum")] == 2 * (103 - 99)


def test_markout_ignores_fills_without_enough_future_and_aggressive_fills() -> None:
    latent = [100.0] * 10
    result = craft(
        latent,
        [(2, 1, 99, 1), (8, 1, 99, 1), (9, -1, 98, 1)],
        aggressive=[False, False, True],
    )
    m = run_metrics(result, MAKER, replace(ANALYSIS, markout_horizons=(1, 5)))
    assert m[markout_column(1, "bid", "uninformed", "vol")] == 2  # steps 2 and 8
    assert m[markout_column(5, "bid", "uninformed", "vol")] == 1  # step 8 + 5 is past the end
    assert m[markout_column(0, "ask", "uninformed", "vol")] == 0  # the taker fill is excluded
    assert m["volume_aggressive"] == 1 and m["volume_passive"] == 2
    assert m["edge_aggressive"] == -(100 - 98)


# ---------------------------------------------------------------- other run metrics


def test_inventory_spread_and_fill_metrics() -> None:
    latent = [100.0] * 8
    fills = [(0, 1, 99, 3), (2, 1, 99, 3), (4, -1, 101, 2), (4, -1, 102, 1), (6, -1, 101, 4)]
    result = craft(latent, fills, informed=[False, True, False, False, False])
    m = run_metrics(result, MAKER, ANALYSIS)
    inventory = np.array([3, 3, 6, 6, 3, 3, -1, -1])
    assert np.array_equal(result.inventory, inventory)
    assert m["max_abs_inventory"] == 6
    assert m["inventory_variance"] == pytest.approx(inventory.var())
    assert m["frac_at_limit"] == pytest.approx(2 / 8)  # |q| >= 5 on two steps
    assert m["final_inventory"] == -1
    assert m["volume_bid"] == 6 and m["volume_ask"] == 7
    assert m["n_fills_bid"] == 2 and m["n_fills_ask"] == 3
    assert m["fill_rate_bid"] == pytest.approx(2 / 8)
    assert m["fill_rate_ask"] == pytest.approx(2 / 8)  # two fills at step 4 count once
    assert m["volume_informed"] == 3
    assert m["quoted_half_spread"] == pytest.approx(1.0)
    # Effective spread: 6 units bought 1 below mid, 6 sold 1 above, 1 sold 2 above.
    assert m["effective_spread_sum"] == pytest.approx(6 * 1 + 6 * 1 + 1 * 2)
    assert m["jump_pnl"] == 0.0 and math.isnan(m["inventory_before_jump"])


def test_jump_metrics() -> None:
    cfg = replace(CFG, jump_probability=1.0)
    result = run_session(cfg, build_strategy(FixedSpreadParams(half_spread=1.0), cfg), 3)
    m = run_metrics(result, MAKER, ANALYSIS)
    before = result.inventory[result.jump_step - 1]
    assert m["inventory_before_jump"] == before
    assert m["jump_pnl"] == pytest.approx(before * result.jump_size)


# ------------------------------------------------------------------------ statistics


def test_seeds_required_formula() -> None:
    # 5% two-sided, 80% power: (1.95996 + 0.84162)^2 = 7.849 when effect equals sd.
    assert seeds_required(1.0, 1.0, ANALYSIS) == pytest.approx(7.849, abs=1e-3)
    assert seeds_required(0.5, 1.0, ANALYSIS) == pytest.approx(4 * 7.849, abs=4e-3)
    assert seeds_required(-0.5, 1.0, ANALYSIS) == seeds_required(0.5, 1.0, ANALYSIS)
    assert seeds_required(0.0, 1.0, ANALYSIS) == math.inf


def test_summarise_pnl_values_and_interval_coverage() -> None:
    rng = np.random.default_rng(0)
    pnl = rng.normal(10.0, 4.0, size=500)
    s = summarise_pnl(pnl, ANALYSIS, np.random.default_rng(1))
    assert s["n_seeds"] == 500
    assert s["pnl_mean"] == pytest.approx(pnl.mean())
    assert s["pnl_std"] == pytest.approx(pnl.std(ddof=1))
    assert s["sharpe"] == pytest.approx(pnl.mean() / pnl.std(ddof=1))
    assert s["pnl_p5"] == pytest.approx(np.quantile(pnl, 0.05))
    half = 1.959964 * pnl.std(ddof=1) / math.sqrt(500)
    assert s["pnl_mean_hi"] - s["pnl_mean"] == pytest.approx(half, rel=1e-5)
    for name, truth in (("pnl_mean", 10.0), ("pnl_std", 4.0), ("sharpe", 2.5), ("pnl_p5", 10 - 1.645 * 4)):
        assert s[f"{name}_lo"] < s[name] < s[f"{name}_hi"]
        assert s[f"{name}_lo"] < truth < s[f"{name}_hi"]


def test_summarise_pnl_is_reproducible_and_handles_one_seed() -> None:
    pnl = np.random.default_rng(3).normal(size=50)
    a = summarise_pnl(pnl, ANALYSIS, np.random.default_rng(9))
    b = summarise_pnl(pnl, ANALYSIS, np.random.default_rng(9))
    assert a == b
    single = summarise_pnl(np.array([4.0]), ANALYSIS, np.random.default_rng(0))
    assert single["pnl_mean"] == 4.0 and math.isnan(single["pnl_std"])


def test_paired_difference_exploits_common_random_numbers() -> None:
    rng = np.random.default_rng(4)
    shared = rng.normal(0.0, 50.0, size=200)  # seed-level noise common to both
    a = shared + 2.0 + rng.normal(0.0, 1.0, size=200)
    b = shared + rng.normal(0.0, 1.0, size=200)
    paired = paired_difference(a, b, ANALYSIS, np.random.default_rng(5))
    assert paired["diff"] == pytest.approx(2.0, abs=0.3)
    assert paired["lo"] > 0  # clearly significant when paired
    assert paired["lo"] < paired["diff"] < paired["hi"]
    assert paired["seeds_required"] < 20
    # The same effect without pairing would need thousands of seeds.
    unpaired = seeds_required(2.0, math.sqrt(a.var(ddof=1) + b.var(ddof=1)), ANALYSIS)
    assert unpaired > 100 * paired["seeds_required"]


def test_paired_difference_of_tail_quantile_and_std() -> None:
    rng = np.random.default_rng(6)
    base = rng.normal(0.0, 1.0, size=400)
    fat = base * 3.0  # same seeds, three times the dispersion
    tail = paired_difference(base, fat, ANALYSIS, np.random.default_rng(7), statistic="p5")
    assert tail["diff"] == pytest.approx(np.quantile(base, 0.05) - np.quantile(fat, 0.05))
    assert tail["diff"] > 0 and tail["lo"] > 0
    spread = paired_difference(fat, base, ANALYSIS, np.random.default_rng(7), statistic="std")
    assert spread["diff"] == pytest.approx(2 * base.std(ddof=1))
    assert spread["lo"] > 0 and math.isfinite(spread["seeds_required"])
    with pytest.raises(ValueError):
        paired_difference(base, fat, ANALYSIS, rng, statistic="median")
    with pytest.raises(ValueError):
        paired_difference(base, fat[:-1], ANALYSIS, rng)


def _runs_frame() -> pd.DataFrame:
    rows = []
    for label, params in (("tight", FixedSpreadParams(half_spread=0.5)), ("wide", FixedSpreadParams(half_spread=3.0))):
        for seed in range(6):
            result = run_session(CFG, build_strategy(params, CFG), seed)
            rows.append({"label": label, "seed": seed, **run_metrics(result, MAKER, ANALYSIS)})
    return pd.DataFrame(rows)


def test_summarise_and_markout_table_on_real_runs() -> None:
    runs = _runs_frame()
    summary = summarise(runs, ["label"], ANALYSIS).set_index("label")
    assert list(summary.index) == ["tight", "wide"]
    tight = runs[runs.label == "tight"]
    assert summary.loc["tight", "pnl_mean"] == pytest.approx(tight.pnl.mean())
    assert summary.loc["tight", "n_seeds"] == 6
    assert summary.loc["tight", "recon_error_max"] < 1e-6
    # Tighter quotes trade more and quote a smaller spread.
    assert summary.loc["tight", "volume_passive"] > summary.loc["wide", "volume_passive"]
    assert summary.loc["tight", "quoted_half_spread"] < summary.loc["wide", "quoted_half_spread"]
    # Pooled ratios are volume-weighted across seeds, not averages of per-seed ratios.
    pooled = tight.effective_spread_sum.sum() / tight.volume_passive.sum()
    assert summary.loc["tight", "effective_half_spread"] == pytest.approx(pooled)
    assert 0.0 < summary.loc["tight", "informed_fill_share"] < 1.0

    table = markout_table(runs, ["label"], ANALYSIS)
    assert set(table.horizon) == {0, *ANALYSIS.markout_horizons, LATENT_HORIZON}
    assert set(table.side) == {"bid", "ask", "both"}
    assert set(table.counterparty) == {"informed", "uninformed", "all"}
    row = table[(table.label == "tight") & (table.horizon == 10) & (table.side == "both") & (table.counterparty == "informed")].iloc[0]
    total = sum(tight[markout_column(10, s, "informed", "sum")].sum() for s in ("bid", "ask"))
    volume = sum(tight[markout_column(10, s, "informed", "vol")].sum() for s in ("bid", "ask"))
    assert row.markout == pytest.approx(total / volume)
    assert row.markout_lo <= row.markout <= row.markout_hi
    # "all" is the volume-weighted combination of the two counterparty types.
    everything = table[(table.label == "tight") & (table.horizon == 10) & (table.side == "both")].set_index("counterparty")
    combined = (
        everything.loc["informed", "markout"] * everything.loc["informed", "volume_per_session"]
        + everything.loc["uninformed", "markout"] * everything.loc["uninformed", "volume_per_session"]
    ) / everything.loc["all", "volume_per_session"]
    assert everything.loc["all", "markout"] == pytest.approx(combined)
