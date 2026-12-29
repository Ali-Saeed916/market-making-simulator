"""Per-session metrics and cross-seed statistics.

Everything here is vectorised over a session's arrays or over the table of runs.

Conventions
-----------
* PnL is marked to the latent efficient price ``S`` unless a name says otherwise.
  The mid includes the effect of the maker's own quoting and lags ``S``; marking to
  ``S`` values the position at what it is actually worth.
* ``side`` is the maker's side of a fill: +1 it bought (its bid was hit), -1 it
  sold. A markout is ``side * (mark[t + h] - price)`` per unit, so a negative
  markout means the price moved against the maker after the fill: adverse selection.
* Markouts are marked to the *mid* of the other participants' quotes, which is what
  a desk can observe. (Marked to ``S`` they would be flat in the horizon: ``S`` is a
  martingale, so its expected value at any later time is its value at the fill.)
  Horizon 0 uses the mid just before the trade, so it is the effective half-spread.
  The value the curve converges to, the fill's edge against ``S`` at the moment of
  the fill, is reported alongside as the horizon :data:`LATENT_HORIZON`.
* Two exact decompositions of total PnL are reported:

  - *round-trip*: realised PnL on FIFO-matched buys and sells, plus mark-to-market
    of the open position against its entry prices;
  - *edge and carry*: for every fill, its edge against ``S`` at the moment of the
    fill, plus the PnL of carrying inventory through moves in ``S``.
"""

from __future__ import annotations

import math
from statistics import NormalDist
from typing import Callable, Iterable, NamedTuple, Sequence

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from mmsim.config import AnalysisConfig, MakerConfig
from mmsim.simulator import SessionResult

__all__ = [
    "COUNTERPARTIES",
    "LATENT_HORIZON",
    "PnLDecomposition",
    "RoundTrips",
    "SIDES",
    "bootstrap_statistic",
    "decompose_pnl",
    "fifo_round_trips",
    "markout_column",
    "markout_table",
    "paired_difference",
    "pnl_paths",
    "run_metrics",
    "seeds_required",
    "summarise",
    "summarise_pnl",
]

FloatArray = NDArray[np.float64]
IntArray = NDArray[np.int64]

SIDES: tuple[str, ...] = ("bid", "ask")
COUNTERPARTIES: tuple[str, ...] = ("informed", "uninformed")
LATENT_HORIZON: float = math.inf
"""Pseudo-horizon of a fill's edge against the latent price at the moment of the fill."""


# --------------------------------------------------------------------- round trips


class RoundTrips(NamedTuple):
    """FIFO-matched lots: one row per (buy fill, sell fill) overlap."""

    qty: IntArray
    buy_price: IntArray
    sell_price: IntArray
    open_step: IntArray
    close_step: IntArray

    @property
    def pnl(self) -> IntArray:
        return self.qty * (self.sell_price - self.buy_price)


_EMPTY_INT: IntArray = np.zeros(0, dtype=np.int64)


def fifo_round_trips(step: IntArray, side: IntArray, price: IntArray, qty: IntArray) -> RoundTrips:
    """Match buys against sells first-in-first-out.

    Under FIFO the x-th unit ever bought is paired with the x-th unit ever sold,
    whichever came first, so matching reduces to overlaying the two cumulative
    volume axes; no loop over fills is needed.
    """
    buys = side > 0
    sells = ~buys
    if not buys.any() or not sells.any():
        return RoundTrips(_EMPTY_INT, _EMPTY_INT, _EMPTY_INT, _EMPTY_INT, _EMPTY_INT)
    cum_buy = np.cumsum(qty[buys])
    cum_sell = np.cumsum(qty[sells])
    matched = min(int(cum_buy[-1]), int(cum_sell[-1]))
    edges = np.unique(
        np.concatenate(([0], cum_buy[cum_buy < matched], cum_sell[cum_sell < matched], [matched]))
    )
    start = edges[:-1]
    buy_index = np.searchsorted(cum_buy, start, side="right")
    sell_index = np.searchsorted(cum_sell, start, side="right")
    buy_step = step[buys][buy_index]
    sell_step = step[sells][sell_index]
    return RoundTrips(
        qty=np.diff(edges),
        buy_price=price[buys][buy_index],
        sell_price=price[sells][sell_index],
        open_step=np.minimum(buy_step, sell_step),
        close_step=np.maximum(buy_step, sell_step),
    )


class PnLDecomposition(NamedTuple):
    total: float
    """``cash + inventory * mark``."""
    realised: float
    """Spread capture: PnL of completed round trips."""
    open_mtm: float
    """Mark-to-market of the open position against its FIFO entry prices."""

    @property
    def residual(self) -> float:
        """``total - realised - open_mtm``; zero up to floating-point rounding."""
        return self.total - self.realised - self.open_mtm


def decompose_pnl(result: SessionResult, mark: float | None = None) -> PnLDecomposition:
    """Split final PnL into realised round trips and open-inventory mark-to-market.

    The two parts are computed from the fills alone and ``total`` from the cash and
    inventory accounts, so their agreement is a genuine check, not an identity.
    """
    if mark is None:
        mark = float(result.latent[-1])
    total = float(result.cash[-1]) + float(result.inventory[-1]) * mark
    trips = fifo_round_trips(result.fill_step, result.fill_side, result.fill_price, result.fill_qty)
    realised = int(trips.pnl.sum())

    buys = result.fill_side > 0
    bought = int(result.fill_qty[buys].sum())
    sold = int(result.fill_qty[~buys].sum())
    net = bought - sold
    if net > 0:
        cost = int((result.fill_qty[buys] * result.fill_price[buys]).sum())
        open_cost = cost - int((trips.qty * trips.buy_price).sum())
        open_mtm = net * mark - open_cost
    elif net < 0:
        proceeds = int((result.fill_qty[~buys] * result.fill_price[~buys]).sum())
        open_proceeds = proceeds - int((trips.qty * trips.sell_price).sum())
        open_mtm = open_proceeds + net * mark
    else:
        open_mtm = 0.0
    return PnLDecomposition(total, float(realised), float(open_mtm))


def pnl_paths(result: SessionResult) -> dict[str, FloatArray]:
    """Cumulative PnL over the session and its round-trip decomposition.

    A round trip's PnL is booked at the step it closes.
    """
    total = result.cash.astype(np.float64) + result.inventory * result.latent
    trips = fifo_round_trips(result.fill_step, result.fill_side, result.fill_price, result.fill_qty)
    booked = np.bincount(trips.close_step, weights=trips.pnl, minlength=total.size)
    realised = np.cumsum(booked)
    return {"total": total, "realised": realised, "open_mtm": total - realised}


# ------------------------------------------------------------------ per-run metrics


def _horizon_key(horizon: float) -> str:
    return "latent" if math.isinf(horizon) else str(int(horizon))


def markout_column(horizon: float, side: str, counterparty: str, kind: str) -> str:
    """Column name of a markout accumulator: ``kind`` is ``"sum"`` or ``"vol"``."""
    return f"mo{_horizon_key(horizon)}_{side}_{counterparty}_{kind}"


def run_metrics(
    result: SessionResult, maker: MakerConfig, analysis: AnalysisConfig
) -> dict[str, float]:
    """All metrics of one session as a flat record.

    Ratios that should be pooled across seeds (markouts, effective spread) are
    returned as a sum and a volume, so that averaging across seeds can weight by
    volume instead of averaging ratios.
    """
    latent = result.latent
    inventory = result.inventory
    n = latent.size
    dt = result.config.dt
    out: dict[str, float] = {}

    # ---- PnL and the round-trip decomposition
    parts = decompose_pnl(result)
    out["pnl"] = parts.total
    out["pnl_realised"] = parts.realised
    out["pnl_open_mtm"] = parts.open_mtm
    out["pnl_recon_error"] = parts.residual
    out["pnl_mid_marked"] = float(result.cash[-1]) + float(inventory[-1]) * float(result.mid[-1])

    # ---- edge-and-carry decomposition
    step, side, price, qty = result.fill_step, result.fill_side, result.fill_price, result.fill_qty
    passive = ~result.fill_aggressive
    informed = result.fill_informed
    edge = side * (latent[step] - price) * qty
    out["edge_uninformed"] = float(edge[passive & ~informed].sum())
    out["edge_informed"] = float(edge[passive & informed].sum())
    out["edge_aggressive"] = float(edge[~passive].sum())
    out["carry"] = float(np.dot(inventory[:-1], np.diff(latent)))

    # ---- inventory
    abs_inventory = np.abs(inventory)
    out["max_abs_inventory"] = float(abs_inventory.max())
    out["inventory_variance"] = float(inventory.var())  # equal steps: time-weighted
    out["inventory_mean"] = float(inventory.mean())
    out["frac_at_limit"] = float((abs_inventory >= maker.inventory_limit).mean())
    out["final_inventory"] = float(inventory[-1])

    # ---- fills
    bid_fill = passive & (side > 0)
    ask_fill = passive & (side < 0)
    bid_steps = int(np.isfinite(result.bid_price).sum())
    ask_steps = int(np.isfinite(result.ask_price).sum())
    out["fill_rate_bid"] = np.unique(step[bid_fill]).size / bid_steps if bid_steps else math.nan
    out["fill_rate_ask"] = np.unique(step[ask_fill]).size / ask_steps if ask_steps else math.nan
    out["n_fills_bid"] = float(bid_fill.sum())
    out["n_fills_ask"] = float(ask_fill.sum())
    out["volume_bid"] = float(qty[bid_fill].sum())
    out["volume_ask"] = float(qty[ask_fill].sum())
    out["volume_passive"] = out["volume_bid"] + out["volume_ask"]
    out["volume_aggressive"] = float(qty[~passive].sum())
    out["volume_informed"] = float(qty[passive & informed].sum())

    # ---- round trips
    trips = fifo_round_trips(step, side, price, qty)
    matched = int(trips.qty.sum())
    out["n_round_trips"] = float(trips.qty.size)
    out["matched_volume"] = float(matched)
    out["holding_period"] = (
        float(np.dot(trips.qty, trips.close_step - trips.open_step)) * dt / matched
        if matched
        else math.nan
    )

    # ---- spreads
    both = np.isfinite(result.bid_price) & np.isfinite(result.ask_price)
    out["quoted_half_spread"] = (
        float((result.ask_price[both] - result.bid_price[both]).mean()) / 2 if both.any() else math.nan
    )
    out["quote_time_frac"] = float(both.mean())
    effective = side[passive] * (result.fill_mid[passive] - price[passive]) * qty[passive]
    out["effective_spread_sum"] = float(effective.sum())

    # ---- markouts: passive fills only, by side and counterparty
    p_step, p_side, p_price, p_qty = step[passive], side[passive], price[passive], qty[passive]
    groups = {
        ("bid", "informed"): (p_side > 0) & informed[passive],
        ("bid", "uninformed"): (p_side > 0) & ~informed[passive],
        ("ask", "informed"): (p_side < 0) & informed[passive],
        ("ask", "uninformed"): (p_side < 0) & ~informed[passive],
    }
    p_mid = result.fill_mid[passive]
    for horizon in (0, *analysis.markout_horizons, LATENT_HORIZON):
        if horizon == 0:
            observed = np.ones(p_step.size, dtype=np.bool_)
            mark = p_mid  # mid just before the trade
        elif math.isinf(horizon):
            observed = np.ones(p_step.size, dtype=np.bool_)
            mark = latent[p_step]
        else:
            target = p_step + horizon
            observed = target < n  # fills too close to the end have no markout this far out
            mark = result.mid[np.minimum(target, n - 1)]
        value = np.where(observed, p_side * (mark - p_price) * p_qty, 0.0)
        for (side_name, cp_name), mask in groups.items():
            keep = mask & observed
            out[markout_column(horizon, side_name, cp_name, "sum")] = float(value[keep].sum())
            out[markout_column(horizon, side_name, cp_name, "vol")] = float(p_qty[keep].sum())

    # ---- environment and stress diagnostics
    out["n_market_orders"] = float(result.n_market_orders)
    out["n_informed_orders"] = float(result.n_informed_orders)
    out["ambient_spread"] = float(np.nanmean(result.spread)) if np.isfinite(result.spread).any() else math.nan
    out["tracking_error_sd"] = float(np.std(latent - result.mid))
    out["jump_size"] = float(result.jump_size)
    if result.jump_step >= 0:
        before = float(inventory[result.jump_step - 1]) if result.jump_step > 0 else 0.0
        out["inventory_before_jump"] = before
        out["jump_pnl"] = before * result.jump_size
    else:
        out["inventory_before_jump"] = math.nan
        out["jump_pnl"] = 0.0
    for name, series in result.diagnostics.items():
        if series.size:
            out[f"{name}_mean"] = float(series.mean())
            out[f"{name}_final"] = float(series[-1])
    return out


# ------------------------------------------------------------------------ statistics


def _z(probability: float) -> float:
    return NormalDist().inv_cdf(probability)


def seeds_required(effect: float, sd: float, analysis: AnalysisConfig) -> float:
    """Seeds needed to detect a mean ``effect`` given per-seed standard deviation ``sd``.

    Two-sided test at ``1 - ci_level`` with power ``analysis.power``:
    ``n = ((z_{1 - alpha/2} + z_{power}) * sd / effect) ** 2``.
    """
    if effect == 0 or not math.isfinite(effect) or not math.isfinite(sd):
        return math.inf
    alpha = 1.0 - analysis.ci_level
    return ((_z(1.0 - alpha / 2.0) + _z(analysis.power)) * sd / abs(effect)) ** 2


def _resample_indices(n: int, analysis: AnalysisConfig, rng: np.random.Generator) -> IntArray:
    return rng.integers(0, n, size=(analysis.n_bootstrap, n))


def _percentile_interval(samples: FloatArray, analysis: AnalysisConfig) -> tuple[float, float]:
    alpha = 1.0 - analysis.ci_level
    lo, hi = np.nanquantile(samples, [alpha / 2.0, 1.0 - alpha / 2.0])
    return float(lo), float(hi)


def bootstrap_statistic(
    values: FloatArray,
    statistic: Callable[[FloatArray], FloatArray],
    analysis: AnalysisConfig,
    rng: np.random.Generator,
) -> tuple[float, float]:
    """Percentile bootstrap interval for ``statistic``.

    ``statistic`` receives a ``(n_bootstrap, n)`` array of resamples and must reduce
    along the last axis, so all resamples are evaluated in one vectorised call.
    """
    values = np.asarray(values, dtype=np.float64)
    resamples = values[_resample_indices(values.size, analysis, rng)]
    return _percentile_interval(statistic(resamples), analysis)


def _sharpe(samples: FloatArray) -> FloatArray:
    sd = samples.std(axis=-1, ddof=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(sd > 0, samples.mean(axis=-1) / sd, np.nan)


def summarise_pnl(
    pnl: FloatArray, analysis: AnalysisConfig, rng: np.random.Generator
) -> dict[str, float]:
    """Mean, standard deviation, Sharpe-style ratio and tail quantile with intervals.

    The mean uses a normal interval; the others a seed-level percentile bootstrap.
    The Sharpe-style ratio is mean over standard deviation of per-session PnL.
    """
    pnl = np.asarray(pnl, dtype=np.float64)
    n = pnl.size
    q = analysis.tail_quantile
    mean = float(pnl.mean())
    sd = float(pnl.std(ddof=1)) if n > 1 else math.nan
    half = _z(1.0 - (1.0 - analysis.ci_level) / 2.0) * sd / math.sqrt(n) if n > 1 else math.nan
    out = {
        "n_seeds": float(n),
        "pnl_mean": mean,
        "pnl_mean_lo": mean - half,
        "pnl_mean_hi": mean + half,
        "pnl_std": sd,
        "sharpe": mean / sd if n > 1 and sd > 0 else math.nan,
        "pnl_p5": float(np.quantile(pnl, q)),
    }
    if n > 1:
        resamples = pnl[_resample_indices(n, analysis, rng)]
        out["pnl_std_lo"], out["pnl_std_hi"] = _percentile_interval(
            resamples.std(axis=1, ddof=1), analysis
        )
        out["sharpe_lo"], out["sharpe_hi"] = _percentile_interval(_sharpe(resamples), analysis)
        out["pnl_p5_lo"], out["pnl_p5_hi"] = _percentile_interval(
            np.quantile(resamples, q, axis=1), analysis
        )
    else:
        for name in ("pnl_std", "sharpe", "pnl_p5"):
            out[f"{name}_lo"] = out[f"{name}_hi"] = math.nan
    return out


def paired_difference(
    a: FloatArray,
    b: FloatArray,
    analysis: AnalysisConfig,
    rng: np.random.Generator,
    statistic: str = "mean",
) -> dict[str, float]:
    """``statistic(a) - statistic(b)`` for two configurations run on the same seeds.

    ``a`` and ``b`` must be aligned by seed. Because the runs share their random
    inputs, the difference is far less noisy than either level.

    ``seeds_required`` is the number of seeds at which the observed difference would
    be detected with the configured power. For the mean it comes from the standard
    deviation of the per-seed differences; for the tail quantile and the standard
    deviation it scales the bootstrap standard error, which falls as ``1/sqrt(n)``.
    """
    a = np.asarray(a, dtype=np.float64)
    b = np.asarray(b, dtype=np.float64)
    if a.shape != b.shape:
        raise ValueError("paired samples must have the same shape")
    n = a.size
    z = _z(1.0 - (1.0 - analysis.ci_level) / 2.0)
    if statistic == "mean":
        d = a - b
        diff = float(d.mean())
        sd = float(d.std(ddof=1))
        se = sd / math.sqrt(n)
        return {
            "diff": diff,
            "lo": diff - z * se,
            "hi": diff + z * se,
            "se": se,
            "seeds_required": seeds_required(diff, sd, analysis),
        }
    reducers: dict[str, Callable[[FloatArray], FloatArray]] = {
        "p5": lambda x: np.quantile(x, analysis.tail_quantile, axis=-1),
        "std": lambda x: x.std(axis=-1, ddof=1),
    }
    if statistic not in reducers:
        raise ValueError(f"unknown statistic {statistic!r}")
    reduce = reducers[statistic]
    diff = float(reduce(a) - reduce(b))
    index = _resample_indices(n, analysis, rng)  # the same seeds for both: paired
    samples = reduce(a[index]) - reduce(b[index])
    lo, hi = _percentile_interval(samples, analysis)
    se = float(samples.std(ddof=1))
    return {
        "diff": diff,
        "lo": lo,
        "hi": hi,
        "se": se,
        "seeds_required": seeds_required(diff, se * math.sqrt(n), analysis),
    }


_MEAN_COLUMNS: tuple[str, ...] = (
    "pnl_realised",
    "pnl_open_mtm",
    "pnl_mid_marked",
    "edge_uninformed",
    "edge_informed",
    "edge_aggressive",
    "carry",
    "max_abs_inventory",
    "inventory_variance",
    "frac_at_limit",
    "final_inventory",
    "fill_rate_bid",
    "fill_rate_ask",
    "volume_bid",
    "volume_ask",
    "volume_passive",
    "volume_aggressive",
    "n_round_trips",
    "holding_period",
    "quoted_half_spread",
    "ambient_spread",
    "tracking_error_sd",
    "n_market_orders",
    "n_informed_orders",
    "inventory_before_jump",
    "jump_pnl",
    "sigma_hat_mean",
    "k_hat_mean",
)


def _ratio(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else math.nan


def _pooled_markout(
    frame: pd.DataFrame, horizon: float, sides: Iterable[str], counterparties: Iterable[str]
) -> tuple[FloatArray, FloatArray]:
    """Per-seed markout sum and volume, added over the requested groups."""
    total = np.zeros(len(frame))
    volume = np.zeros(len(frame))
    for side in sides:
        for cp in counterparties:
            total += frame[markout_column(horizon, side, cp, "sum")].to_numpy()
            volume += frame[markout_column(horizon, side, cp, "vol")].to_numpy()
    return total, volume


def summarise(
    runs: pd.DataFrame, by: Sequence[str], analysis: AnalysisConfig
) -> pd.DataFrame:
    """One row per configuration: the full metric set aggregated across seeds."""
    rng = np.random.default_rng(analysis.bootstrap_seed)
    rows: list[dict[str, object]] = []
    for key, frame in runs.groupby(list(by), sort=False, dropna=False):
        row: dict[str, object] = dict(zip(by, key if isinstance(key, tuple) else (key,)))
        row.update(summarise_pnl(frame["pnl"].to_numpy(), analysis, rng))
        for column in _MEAN_COLUMNS:
            if column in frame:
                row[column] = float(frame[column].mean())
        row["max_abs_inventory_worst"] = float(frame["max_abs_inventory"].max())
        row["recon_error_max"] = float(frame["pnl_recon_error"].abs().max())
        row["informed_fill_share"] = _ratio(
            float(frame["volume_informed"].sum()), float(frame["volume_passive"].sum())
        )
        row["effective_half_spread"] = _ratio(
            float(frame["effective_spread_sum"].sum()), float(frame["volume_passive"].sum())
        )
        for horizon in (0, *analysis.markout_horizons, LATENT_HORIZON):
            for label, cps in (("all", COUNTERPARTIES), ("informed", ("informed",)), ("uninformed", ("uninformed",))):
                total, volume = _pooled_markout(frame, horizon, SIDES, cps)
                row[f"markout_{_horizon_key(horizon)}_{label}"] = _ratio(
                    float(total.sum()), float(volume.sum())
                )
        rows.append(row)
    return pd.DataFrame(rows)


def markout_table(
    runs: pd.DataFrame, by: Sequence[str], analysis: AnalysisConfig
) -> pd.DataFrame:
    """Markout per unit by horizon, side and counterparty, in long form.

    Each estimate is total markout over total volume across seeds. Its interval is a
    bootstrap over seeds (whole sessions are resampled, since fills within a session
    are not independent).
    """
    rng = np.random.default_rng(analysis.bootstrap_seed)
    rows: list[dict[str, object]] = []
    side_groups = {"bid": ("bid",), "ask": ("ask",), "both": SIDES}
    cp_groups = {"informed": ("informed",), "uninformed": ("uninformed",), "all": COUNTERPARTIES}
    for key, frame in runs.groupby(list(by), sort=False, dropna=False):
        labels = dict(zip(by, key if isinstance(key, tuple) else (key,)))
        index = _resample_indices(len(frame), analysis, rng)
        for horizon in (0, *analysis.markout_horizons, LATENT_HORIZON):
            for side_label, sides in side_groups.items():
                for cp_label, cps in cp_groups.items():
                    total, volume = _pooled_markout(frame, horizon, sides, cps)
                    with np.errstate(divide="ignore", invalid="ignore"):
                        samples = total[index].sum(axis=1) / volume[index].sum(axis=1)
                    lo, hi = (
                        _percentile_interval(samples, analysis)
                        if np.isfinite(samples).any()
                        else (math.nan, math.nan)
                    )
                    rows.append(
                        {
                            **labels,
                            "horizon": horizon,
                            "side": side_label,
                            "counterparty": cp_label,
                            "markout": _ratio(float(total.sum()), float(volume.sum())),
                            "markout_lo": lo,
                            "markout_hi": hi,
                            "volume_per_session": float(volume.mean()),
                        }
                    )
    return pd.DataFrame(rows)
