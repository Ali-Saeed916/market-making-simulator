"""Figures. One style, one colour per strategy, everywhere.

Colour identifies the entity (a strategy keeps its colour and marker in every
figure); lines also carry distinct markers so identity never rests on colour alone.
Grids are solid hairlines, there are no dual axes, and every figure has a table
twin: the CSV written next to it by the experiment that produced it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Mapping, Sequence

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.axes import Axes  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

from mmsim.simulator import SessionResult  # noqa: E402

__all__ = [
    "STRATEGY_COLORS",
    "plot_breakeven",
    "plot_calibration",
    "plot_estimation_cost",
    "plot_frontier",
    "plot_jump_stress",
    "plot_markout_curves",
    "plot_phi_degradation",
    "plot_phi_heatmap",
    "plot_pnl_histograms",
    "plot_session",
    "plot_spread_sweep",
]

# ------------------------------------------------------------------------- palette

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_SECONDARY = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
AXIS = "#c3c2b7"

BLUE, ORANGE, AQUA, YELLOW, MAGENTA, GREEN, VIOLET, RED = (
    "#2a78d6",
    "#eb6834",
    "#1baf7a",
    "#eda100",
    "#e87ba4",
    "#008300",
    "#6250d6",
    "#e34948",
)

STRATEGY_COLORS: dict[str, str] = {
    "FixedSpread": BLUE,
    "InventorySkew": ORANGE,
    "AvellanedaStoikov": AQUA,
    "AdaptiveAS (oracle)": YELLOW,
    "AdaptiveAS (online)": MAGENTA,
}
STRATEGY_MARKERS: dict[str, str] = {
    "FixedSpread": "o",
    "InventorySkew": "s",
    "AvellanedaStoikov": "^",
    "AdaptiveAS (oracle)": "D",
    "AdaptiveAS (online)": "v",
}
COUNTERPARTY_COLORS = {"uninformed": BLUE, "informed": ORANGE, "all": INK_SECONDARY}
MODEL_COLORS = {"always trades": BLUE, "trades only at a profit": ORANGE}
VARIANT_COLORS = (YELLOW, MAGENTA, GREEN, VIOLET)
VARIANT_MARKERS = ("D", "v", "P", "X")

# Positive PnL blue, negative red, neutral grey at zero.
DIVERGING = LinearSegmentedColormap.from_list("pnl", [RED, "#f0efec", BLUE])

STYLE: dict[str, object] = {
    "figure.facecolor": SURFACE,
    "axes.facecolor": SURFACE,
    "savefig.facecolor": SURFACE,
    "savefig.dpi": 160,
    "savefig.bbox": "tight",
    "font.family": "sans-serif",
    "font.sans-serif": ["Segoe UI", "Helvetica Neue", "Arial", "DejaVu Sans"],
    "font.size": 9.5,
    "text.color": INK,
    "axes.titlesize": 10.5,
    "axes.titleweight": "semibold",
    "axes.titlelocation": "left",
    "axes.titlepad": 8,
    "axes.labelsize": 9.5,
    "axes.labelcolor": INK_SECONDARY,
    "axes.edgecolor": AXIS,
    "axes.linewidth": 0.8,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.grid": True,
    "axes.axisbelow": True,
    "grid.color": GRID,
    "grid.linewidth": 0.7,
    "grid.linestyle": "-",
    "xtick.color": MUTED,
    "ytick.color": MUTED,
    "xtick.labelcolor": INK_SECONDARY,
    "ytick.labelcolor": INK_SECONDARY,
    "xtick.labelsize": 8.5,
    "ytick.labelsize": 8.5,
    "lines.linewidth": 2.0,
    "lines.markersize": 6.0,
    "legend.frameon": False,
    "legend.fontsize": 8.5,
    "figure.titlesize": 12,
    "figure.titleweight": "semibold",
}


# This module owns every figure the project draws, so the style is applied once,
# process-wide, instead of being re-entered around each drawing call.
plt.rcParams.update(STYLE)


def _figure(nrows: int, ncols: int, size: tuple[float, float], **kwargs: object):
    return plt.subplots(nrows, ncols, figsize=size, constrained_layout=True, **kwargs)


def _save(fig: Figure, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)
    return path


def _zero_line(ax: Axes) -> None:
    ax.axhline(0.0, color=AXIS, linewidth=1.2, zorder=1)


def _strategy_style(name: str) -> dict[str, object]:
    return {
        "color": STRATEGY_COLORS.get(name, INK_SECONDARY),
        "marker": STRATEGY_MARKERS.get(name, "o"),
        "markeredgecolor": SURFACE,
        "markeredgewidth": 1.0,
    }


def _ordered_strategies(names: Iterable[str]) -> list[str]:
    present = list(dict.fromkeys(names))
    known = [s for s in STRATEGY_COLORS if s in present]
    return known + [s for s in present if s not in STRATEGY_COLORS]


def _category_axis(ax: Axes, values: Sequence[object], label: str) -> np.ndarray:
    positions = np.arange(len(values))
    ax.set_xticks(positions)
    ax.set_xticklabels([f"{v:g}" if isinstance(v, (int, float, np.floating)) else str(v) for v in values])
    ax.set_xlabel(label)
    return positions


def _ecdf(ax: Axes, values: np.ndarray, **style: object) -> None:
    ordered = np.sort(values)
    ax.step(ordered, np.arange(1, ordered.size + 1) / ordered.size, where="post", **style)


# ------------------------------------------------------------------ single session


def plot_session(
    result: SessionResult,
    pnl: Mapping[str, np.ndarray],
    inventory_limit: int,
    path: Path,
    zoom: tuple[int, int],
) -> Path:
    """One session: quotes and fills in a zoom window, inventory, and PnL decomposition."""
    n = result.latent.size
    start, stop = zoom
    steps = np.arange(n)
    window = slice(start, stop)
    fig, axes = _figure(
        4, 1, (11.0, 10.5), gridspec_kw={"height_ratios": [3.0, 1.6, 1.6, 2.2]}
    )
    ax_price, ax_zoom_inventory, ax_inventory, ax_pnl = axes
    fig.suptitle(f"{result.strategy}: one session (seed {result.seed})", x=0.01, ha="left")

    # ---- quotes and fills in the zoom window
    ax_price.plot(steps[window], result.latent[window], color=INK, linewidth=1.3, label="Latent price S")
    ax_price.plot(steps[window], result.mid[window], color=MUTED, linewidth=1.0, label="Mid (others' quotes)")
    ax_price.step(steps[window], result.bid_price[window], where="post", color=VIOLET, linewidth=1.0, label="Maker bid / ask")
    ax_price.step(steps[window], result.ask_price[window], where="post", color=VIOLET, linewidth=1.0)
    in_window = (result.fill_step >= start) & (result.fill_step < stop) & ~result.fill_aggressive
    for informed, color, name in ((False, BLUE, "uninformed"), (True, ORANGE, "informed")):
        for side, marker, verb in ((1, "^", "buys from"), (-1, "v", "sells to")):
            mask = in_window & (result.fill_informed == informed) & (result.fill_side == side)
            ax_price.scatter(
                result.fill_step[mask],
                result.fill_price[mask],
                marker=marker,
                s=46,
                color=color,
                edgecolor=SURFACE,
                linewidth=0.9,
                zorder=4,
                label=f"Maker {verb} {name}",
            )
    taken = (result.fill_step >= start) & (result.fill_step < stop) & result.fill_aggressive
    if taken.any():
        ax_price.scatter(
            result.fill_step[taken], result.fill_price[taken], marker="x", s=40, color=INK, zorder=4,
            label="Maker market order",
        )
    ax_price.set_title(f"Quotes and fills, steps {start} to {stop}")
    ax_price.set_ylabel("Price (ticks)")
    ax_price.legend(ncol=4, loc="upper left", bbox_to_anchor=(0.0, -0.08), borderaxespad=0.0)

    ax_zoom_inventory.step(steps[window], result.inventory[window], where="post", color=INK, linewidth=1.5)
    _zero_line(ax_zoom_inventory)
    ax_zoom_inventory.set_title("Inventory over the same window")
    ax_zoom_inventory.set_ylabel("Units")
    ax_zoom_inventory.set_xlim(start, stop)
    ax_price.set_xlim(start, stop)

    # ---- whole session
    ax_inventory.step(steps, result.inventory, where="post", color=INK, linewidth=1.1)
    for level in (inventory_limit, -inventory_limit):
        ax_inventory.axhline(level, color=RED, linewidth=1.0)
    ax_inventory.axvspan(start, stop, color=VIOLET, alpha=0.10, linewidth=0)
    _zero_line(ax_inventory)
    ax_inventory.annotate(
        f"reference limit ±{inventory_limit}",
        xy=(n, inventory_limit),
        xytext=(-4, 4),
        textcoords="offset points",
        ha="right",
        fontsize=8,
        color=INK_SECONDARY,
    )
    if result.jump_step >= 0:
        ax_inventory.axvline(result.jump_step, color=INK_SECONDARY, linewidth=1.0)
        ax_pnl.axvline(result.jump_step, color=INK_SECONDARY, linewidth=1.0)
    ax_inventory.set_title("Inventory, whole session (shaded: the window above)")
    ax_inventory.set_ylabel("Units")
    ax_inventory.set_xlim(0, n)

    ax_pnl.plot(steps, pnl["total"], color=INK, linewidth=1.8, label="Total PnL")
    ax_pnl.plot(steps, pnl["realised"], color=BLUE, linewidth=1.5, label="Spread capture (realised round trips)")
    ax_pnl.plot(steps, pnl["open_mtm"], color=ORANGE, linewidth=1.2, label="Mark-to-market of open inventory")
    _zero_line(ax_pnl)
    ax_pnl.set_title("Cumulative PnL and its decomposition (marked to the latent price)")
    ax_pnl.set_ylabel("PnL (ticks × units)")
    ax_pnl.set_xlabel("Step")
    ax_pnl.set_xlim(0, n)
    ax_pnl.legend(ncol=3, loc="upper left")
    return _save(fig, path)


# ------------------------------------------------------------- 1. half-spread sweep


def plot_spread_sweep(summary: pd.DataFrame, path: Path) -> Path:
    """FixedSpread across half-spreads: PnL, where it comes from, fills, markouts."""
    data = summary.sort_values("half_spread")
    fig, axes = _figure(2, 2, (11.5, 8.0))
    (ax_pnl, ax_parts), (ax_volume, ax_markout) = axes
    fig.suptitle("FixedSpread: PnL against quoted half-spread", x=0.01, ha="left")
    values = data.half_spread.tolist()

    x = _category_axis(ax_pnl, values, "Half-spread (ticks)")
    ax_pnl.fill_between(x, data.pnl_mean_lo, data.pnl_mean_hi, color=BLUE, alpha=0.18, linewidth=0)
    ax_pnl.plot(x, data.pnl_mean, color=BLUE, marker="o", markeredgecolor=SURFACE)
    _zero_line(ax_pnl)
    best = int(np.argmax(data.pnl_mean.to_numpy()))
    ax_pnl.annotate(
        f"best: {values[best]:g} ticks\n{data.pnl_mean.iloc[best]:.0f}",
        xy=(x[best], data.pnl_mean.iloc[best]),
        xytext=(0, 12),
        textcoords="offset points",
        ha="center",
        fontsize=8.5,
        color=INK,
    )
    ax_pnl.set_title("Mean session PnL (band: 95% CI)")
    ax_pnl.set_ylabel("PnL (ticks × units)")
    ax_pnl.margins(y=0.18)

    x = _category_axis(ax_parts, values, "Half-spread (ticks)")
    parts = (
        ("edge_uninformed", "Edge on uninformed fills", BLUE, "o"),
        ("edge_informed", "Edge on informed fills", ORANGE, "s"),
        ("carry", "Inventory carry", AQUA, "^"),
    )
    for column, label, color, marker in parts:
        ax_parts.plot(x, data[column], color=color, marker=marker, markeredgecolor=SURFACE, label=label)
    _zero_line(ax_parts)
    ax_parts.set_title("Where the PnL comes from (the three sum to the total)")
    ax_parts.set_ylabel("Mean PnL contribution")
    ax_parts.legend(loc="upper right")

    x = _category_axis(ax_volume, values, "Half-spread (ticks)")
    ax_volume.plot(x, data.volume_passive, color=BLUE, marker="o", markeredgecolor=SURFACE)
    ax_volume.set_yscale("log")
    ax_volume.set_title("Units filled per session (log scale)")
    ax_volume.set_ylabel("Units")

    x = _category_axis(ax_markout, values, "Half-spread (ticks)")
    for cp, marker in (("uninformed", "o"), ("informed", "s")):
        ax_markout.plot(
            x,
            data[f"markout_100_{cp}"],
            color=COUNTERPARTY_COLORS[cp],
            marker=marker,
            markeredgecolor=SURFACE,
            label=f"{cp.capitalize()} counterparty",
        )
    _zero_line(ax_markout)
    ax_markout.set_title("Markout per unit against mid, 100 steps after the fill")
    ax_markout.set_ylabel("Ticks (negative: adversely selected)")
    ax_markout.legend(loc="lower right")
    return _save(fig, path)


# -------------------------------------------------------------- 2. gamma frontier


def plot_frontier(summary: pd.DataFrame, baseline: tuple[str, float], path: Path) -> Path:
    """Mean PnL against PnL standard deviation as gamma (or the half-spread) varies."""
    fig, axes = _figure(1, 2, (12.5, 5.6), gridspec_kw={"width_ratios": [1.5, 1.0]})
    ax, ax_sharpe = axes
    fig.suptitle("Risk and return across risk aversion", x=0.01, ha="left")
    families = _ordered_strategies(summary.strategy)

    for family in families:
        data = summary[summary.strategy == family].sort_values("param")
        style = _strategy_style(family)
        ax.errorbar(
            data.pnl_std,
            data.pnl_mean,
            yerr=[data.pnl_mean - data.pnl_mean_lo, data.pnl_mean_hi - data.pnl_mean],
            ecolor=style["color"],
            elinewidth=0.9,
            capsize=0,
            label=family,
            zorder=3,
            **style,
        )
        unit = "γ" if data.param_name.iloc[0] == "gamma" else "δ"
        ends = [0, len(data) - 1] if len(data) > 1 else [0]
        for i in ends:
            ax.annotate(
                f"{unit}={data.param.iloc[i]:g}",
                xy=(data.pnl_std.iloc[i], data.pnl_mean.iloc[i]),
                xytext=(6, -3),
                textcoords="offset points",
                fontsize=7.5,
                color=INK_SECONDARY,
            )
    base = summary[(summary.strategy == baseline[0]) & np.isclose(summary.param, baseline[1])]
    if len(base):
        ax.scatter(
            base.pnl_std, base.pnl_mean, s=190, facecolor="none", edgecolor=INK, linewidth=1.3, zorder=5
        )
        ax.annotate(
            "fixed-spread baseline",
            xy=(base.pnl_std.iloc[0], base.pnl_mean.iloc[0]),
            xytext=(0, 14),
            textcoords="offset points",
            ha="center",
            fontsize=8.5,
            color=INK,
        )
    _zero_line(ax)
    ax.set_xlim(left=0)
    ax.set_title("Mean against standard deviation of session PnL (bars: 95% CI of the mean)")
    ax.set_xlabel("Standard deviation of PnL across seeds")
    ax.set_ylabel("Mean PnL (ticks × units)")
    ax.legend(loc="lower right")

    gammas = sorted(summary.loc[summary.param_name == "gamma", "param"].unique())
    x = _category_axis(ax_sharpe, gammas, "Risk aversion γ")
    position = {g: i for i, g in enumerate(gammas)}
    for family in families:
        data = summary[(summary.strategy == family) & (summary.param_name == "gamma")].sort_values("param")
        if data.empty:
            continue
        style = _strategy_style(family)
        xs = [position[g] for g in data.param]
        ax_sharpe.fill_between(xs, data.sharpe_lo, data.sharpe_hi, color=style["color"], alpha=0.15, linewidth=0)
        ax_sharpe.plot(xs, data.sharpe, label=family, **style)
    if len(base):
        ax_sharpe.axhline(base.sharpe.iloc[0], color=STRATEGY_COLORS[baseline[0]], linewidth=1.5)
        ax_sharpe.annotate(
            "fixed-spread baseline",
            xy=(x[-1], base.sharpe.iloc[0]),
            xytext=(0, 5),
            textcoords="offset points",
            ha="right",
            fontsize=8.5,
            color=INK,
        )
    _zero_line(ax_sharpe)
    ax_sharpe.tick_params(axis="x", labelrotation=35)
    ax_sharpe.set_title("Sharpe-style ratio (band: 95% bootstrap CI)")
    ax_sharpe.set_ylabel("Mean / standard deviation of PnL")
    return _save(fig, path)


# -------------------------------------------------------------- 3. informed flow


def plot_phi_degradation(summary: pd.DataFrame, path: Path) -> Path:
    """Mean PnL against the informed fraction, per strategy, for each informed model."""
    models = list(dict.fromkeys(summary.model))
    fig, axes = _figure(1, len(models), (6.2 * len(models), 5.2), sharey=True, squeeze=False)
    fig.suptitle("How each strategy degrades as informed flow rises", x=0.01, ha="left")
    for ax, model in zip(axes[0], models):
        panel = summary[summary.model == model]
        for strategy in _ordered_strategies(panel.strategy):
            data = panel[panel.strategy == strategy].sort_values("phi")
            style = _strategy_style(strategy)
            ax.fill_between(data.phi, data.pnl_mean_lo, data.pnl_mean_hi, color=style["color"], alpha=0.16, linewidth=0)
            ax.plot(data.phi, data.pnl_mean, label=strategy, **style)
        _zero_line(ax)
        ax.set_title(f"Informed trader {model}")
        ax.set_xlabel("Informed fraction of market-order arrivals, φ")
        ax.set_xticks(sorted(panel.phi.unique()))
    axes[0][0].set_ylabel("Mean session PnL (band: 95% CI)")
    axes[0][-1].legend(loc="upper right")
    return _save(fig, path)


def plot_phi_heatmap(grid: pd.DataFrame, path: Path) -> Path:
    """FixedSpread mean PnL over the (half-spread, phi) grid, for each informed model."""
    models = list(dict.fromkeys(grid.model))
    fig, axes = _figure(1, len(models), (6.4 * len(models), 4.8), squeeze=False)
    fig.suptitle("FixedSpread: mean PnL by half-spread and informed fraction", x=0.01, ha="left")
    limit = float(np.nanmax(np.abs(grid.pnl_mean.to_numpy())))
    norm = TwoSlopeNorm(vmin=-limit, vcenter=0.0, vmax=limit)
    image = None
    for ax, model in zip(axes[0], models):
        panel = grid[grid.model == model]
        mean = panel.pivot(index="half_spread", columns="phi", values="pnl_mean").sort_index(ascending=False)
        lo = panel.pivot(index="half_spread", columns="phi", values="pnl_mean_lo").reindex_like(mean)
        hi = panel.pivot(index="half_spread", columns="phi", values="pnl_mean_hi").reindex_like(mean)
        ax.grid(False)
        image = ax.imshow(mean.to_numpy(), cmap=DIVERGING, norm=norm, aspect="auto")
        best_rows = np.argmax(mean.to_numpy(), axis=0)
        for i in range(mean.shape[0]):
            for j in range(mean.shape[1]):
                value = mean.iat[i, j]
                undecided = lo.iat[i, j] <= 0.0 <= hi.iat[i, j]
                strong = abs(value) > 0.55 * limit
                ax.text(
                    j,
                    i,
                    f"{value:.0f}",
                    ha="center",
                    va="center",
                    fontsize=8.5,
                    color=SURFACE if strong else (MUTED if undecided else INK),
                    fontweight="bold" if best_rows[j] == i else "normal",
                )
        ax.set_xticks(range(mean.shape[1]))
        ax.set_xticklabels([f"{c:g}" for c in mean.columns])
        ax.set_yticks(range(mean.shape[0]))
        ax.set_yticklabels([f"{r:g}" for r in mean.index])
        ax.set_xlabel("Informed fraction, φ")
        ax.set_ylabel("Half-spread (ticks)")
        ax.set_title(f"Informed trader {model}")
        for spine in ax.spines.values():
            spine.set_visible(False)
    if image is not None:
        bar = fig.colorbar(image, ax=axes[0].tolist(), shrink=0.85, pad=0.02)
        bar.set_label("Mean PnL (ticks × units)")
        bar.outline.set_visible(False)
    fig.text(
        0.01,
        -0.03,
        "Bold: best half-spread at that φ. Grey figures: 95% CI of the mean includes zero.",
        fontsize=8.5,
        color=INK_SECONDARY,
    )
    return _save(fig, path)


def plot_breakeven(table: pd.DataFrame, path: Path) -> Path:
    """Out-of-sample PnL of the best fixed half-spread at each phi."""
    fig, ax = _figure(1, 1, (7.6, 5.0))
    markers = ("o", "s")
    for (model, data), marker in zip(table.groupby("model", sort=False), markers):
        color = MODEL_COLORS.get(model, INK_SECONDARY)
        data = data.sort_values("phi")
        ax.fill_between(data.phi, data.eval_lo, data.eval_hi, color=color, alpha=0.16, linewidth=0)
        ax.plot(data.phi, data.eval_mean, color=color, marker=marker, markeredgecolor=SURFACE, label=f"Informed trader {model}")
        for phi, value, half in zip(data.phi, data.eval_mean, data.best_half_spread):
            ax.annotate(
                f"δ={half:g}", xy=(phi, value), xytext=(0, 8), textcoords="offset points",
                ha="center", fontsize=7.5, color=INK_SECONDARY,
            )
    _zero_line(ax)
    ax.set_xticks(sorted(table.phi.unique()))
    ax.set_title("Best fixed half-spread at each φ, evaluated on held-out seeds")
    ax.set_xlabel("Informed fraction of market-order arrivals, φ")
    ax.set_ylabel("Mean PnL on held-out seeds (band: 95% CI)")
    ax.legend(loc="upper right")
    return _save(fig, path)


# ----------------------------------------------------------------- 4. jump stress


def plot_jump_stress(summary: pd.DataFrame, runs: pd.DataFrame, path: Path) -> Path:
    """Tail PnL with and without a jump, and the inventory carried into the jump."""
    strategies = _ordered_strategies(summary.strategy)
    fig, axes = _figure(1, 3, (15.5, 5.0))
    ax_tail, ax_ecdf, ax_scatter = axes
    fig.suptitle("Jump-risk stress test", x=0.01, ha="left")

    x = _category_axis(ax_tail, [s.replace(" (", "\n(") for s in strategies], "")
    for regime, offset, filled in (("no jump", -0.14, False), ("jump", 0.14, True)):
        for i, strategy in enumerate(strategies):
            row = summary[(summary.strategy == strategy) & (summary.regime == regime)].iloc[0]
            color = STRATEGY_COLORS[strategy]
            ax_tail.errorbar(
                x[i] + offset,
                row.pnl_p5,
                yerr=[[row.pnl_p5 - row.pnl_p5_lo], [row.pnl_p5_hi - row.pnl_p5]],
                color=color,
                marker=STRATEGY_MARKERS[strategy],
                markerfacecolor=color if filled else SURFACE,
                markeredgecolor=color,
                markeredgewidth=1.5,
                markersize=8,
                elinewidth=1.3,
            )
    _zero_line(ax_tail)
    ax_tail.legend(
        handles=[
            Line2D([], [], color=INK_SECONDARY, marker="o", linestyle="", markerfacecolor=SURFACE, markeredgewidth=1.5, label="No jump"),
            Line2D([], [], color=INK_SECONDARY, marker="o", linestyle="", label="One jump per session"),
        ],
        loc="lower right",
    )
    ax_tail.set_title("5th-percentile session PnL (bars: 95% bootstrap CI)")
    ax_tail.set_ylabel("PnL (ticks × units)")

    jump = runs[runs.regime == "jump"]
    for strategy in strategies:
        values = jump.loc[jump.strategy == strategy, "pnl"].to_numpy()
        _ecdf(ax_ecdf, values, color=STRATEGY_COLORS[strategy], linewidth=1.8, label=strategy)
    ax_ecdf.axhline(0.05, color=INK_SECONDARY, linewidth=1.0)
    lo, hi = np.quantile(jump.pnl, [0.005, 0.97])
    ax_ecdf.set_xlim(lo, hi)
    ax_ecdf.set_ylim(0, 0.5)
    ax_ecdf.annotate("5%", xy=(hi, 0.05), xytext=(-4, 4), textcoords="offset points", ha="right", fontsize=8.5, color=INK_SECONDARY)
    ax_ecdf.set_title("Lower half of the PnL distribution with a jump")
    ax_ecdf.set_xlabel("Session PnL (ticks × units)")
    ax_ecdf.set_ylabel("Share of sessions at or below")
    ax_ecdf.legend(loc="upper left")

    wide = runs.pivot_table(index=["strategy", "seed"], columns="regime", values="pnl")
    cost = (wide["jump"] - wide["no jump"]).rename("jump_cost").reset_index()
    merged = cost.merge(jump[["strategy", "seed", "jump_pnl"]], on=["strategy", "seed"])
    for strategy in strategies:
        data = merged[merged.strategy == strategy]
        ax_scatter.scatter(
            data.jump_pnl, data.jump_cost, s=26, color=STRATEGY_COLORS[strategy],
            marker=STRATEGY_MARKERS[strategy], edgecolor=SURFACE, linewidth=0.6, alpha=0.85, label=strategy,
        )
    lo, hi = np.quantile(merged.jump_pnl, [0.01, 0.99])
    pad = 0.08 * (hi - lo)
    ax_scatter.plot([lo - pad, hi + pad], [lo - pad, hi + pad], color=INK_SECONDARY, linewidth=1.0, zorder=1)
    ax_scatter.set_xlim(lo - pad, hi + pad)
    ax_scatter.set_ylim(*np.quantile(merged.jump_cost, [0.01, 0.99]) + np.array([-pad, pad]))
    _zero_line(ax_scatter)
    ax_scatter.axvline(0.0, color=AXIS, linewidth=1.2, zorder=1)
    ax_scatter.set_title("The jump's cost is the inventory carried into it (line: y = x)")
    ax_scatter.set_xlabel("Inventory before the jump × jump size")
    ax_scatter.set_ylabel("PnL with jump − PnL without, same seed")
    return _save(fig, path)


# -------------------------------------------------------------- 5. estimation cost


def plot_estimation_cost(
    runs: pd.DataFrame,
    traces: Mapping[str, Sequence[Mapping[str, np.ndarray]]],
    oracle: tuple[float, float],
    reference: str,
    path: Path,
) -> Path:
    """AdaptiveAS with oracle versus online parameters: PnL, and what was estimated."""
    variants = list(dict.fromkeys(runs.variant))
    colors = dict(zip(variants, VARIANT_COLORS))
    fig, axes = _figure(2, 2, (12.5, 8.4))
    (ax_ecdf, ax_diff), (ax_sigma, ax_k) = axes
    fig.suptitle("Cost of estimating σ and k online", x=0.01, ha="left")
    pnl = runs.pivot(index="seed", columns="variant", values="pnl")

    for variant in variants:
        _ecdf(ax_ecdf, pnl[variant].to_numpy(), color=colors[variant], linewidth=1.8, label=variant)
    ax_ecdf.set_title("Distribution of session PnL")
    ax_ecdf.set_xlabel("Session PnL (ticks × units)")
    ax_ecdf.set_ylabel("Share of sessions at or below")
    ax_ecdf.legend(loc="upper left")

    others = [v for v in variants if v != reference]
    differences = {v: (pnl[v] - pnl[reference]).to_numpy() for v in others}
    pooled = np.concatenate(list(differences.values()))
    bins = np.linspace(*np.quantile(pooled, [0.005, 0.995]), 36)
    for variant in others:
        ax_diff.hist(differences[variant], bins=bins, histtype="step", linewidth=1.8, color=colors[variant], label=variant)
        ax_diff.axvline(differences[variant].mean(), color=colors[variant], linewidth=1.2)
    ax_diff.axvline(0.0, color=INK, linewidth=1.0)
    ax_diff.set_title(f"PnL minus {reference}, same seed (vertical lines: means)")
    ax_diff.set_xlabel("Paired PnL difference (ticks × units)")
    ax_diff.set_ylabel("Sessions")
    ax_diff.legend(loc="upper left")

    for ax, key, truth, name in ((ax_sigma, "sigma_hat", oracle[0], "σ"), (ax_k, "k_hat", oracle[1], "k")):
        for variant, series in traces.items():
            for i, trace in enumerate(series):
                values = trace[key]
                ax.plot(
                    np.arange(values.size), values, color=colors.get(variant, MUTED), linewidth=1.0,
                    alpha=0.75, label=variant if i == 0 else None,
                )
        ax.axhline(truth, color=INK, linewidth=1.4)
        ax.annotate(
            f"oracle {name} = {truth:g}", xy=(0.99, truth), xycoords=("axes fraction", "data"),
            xytext=(0, 4), textcoords="offset points", ha="right", fontsize=8.5, color=INK,
        )
        ax.set_title(f"Online estimate of {name} through the session (a few seeds per variant)")
        ax.set_xlabel("Step")
        ax.set_ylabel(f"Estimated {name}")
    ax_sigma.legend(loc="upper right")
    return _save(fig, path)


# ------------------------------------------------------------ strategy comparison


def plot_pnl_histograms(runs: pd.DataFrame, path: Path) -> Path:
    """Distribution of session PnL across seeds, one row per strategy, shared bins."""
    strategies = _ordered_strategies(runs.strategy)
    fig, axes = _figure(len(strategies), 1, (9.0, 1.75 * len(strategies) + 0.8), sharex=True, squeeze=False)
    fig.suptitle("Session PnL across seeds", x=0.01, ha="left")
    lo, hi = np.quantile(runs.pnl, [0.002, 0.998])
    bins = np.linspace(lo, hi, 61)
    for ax, strategy in zip(axes[:, 0], strategies):
        values = runs.loc[runs.strategy == strategy, "pnl"].to_numpy()
        color = STRATEGY_COLORS.get(strategy, INK_SECONDARY)
        ax.hist(np.clip(values, lo, hi), bins=bins, color=color, edgecolor=SURFACE, linewidth=0.5)
        mean, tail = values.mean(), np.quantile(values, 0.05)
        ax.axvline(mean, color=INK, linewidth=1.4)
        ax.axvline(tail, color=INK_SECONDARY, linewidth=1.0)
        ax.axvline(0.0, color=AXIS, linewidth=1.2, zorder=1)
        ax.set_title(strategy)
        ax.text(
            0.995,
            0.9,
            f"mean {mean:.0f}   sd {values.std(ddof=1):.0f}   5th pct {tail:.0f}",
            transform=ax.transAxes,
            ha="right",
            va="top",
            fontsize=8.5,
            color=INK_SECONDARY,
        )
        ax.set_ylabel("Sessions")
    axes[-1, 0].set_xlabel("Session PnL (ticks × units). Dark line: mean. Grey line: 5th percentile.")
    return _save(fig, path)


def plot_markout_curves(markouts: pd.DataFrame, path: Path) -> Path:
    """Markout per unit against horizon, by strategy, one panel per counterparty type."""
    data = markouts[markouts.side == "both"]
    panels = ("informed", "uninformed", "all")
    horizons = sorted(data.horizon.unique())
    fig, axes = _figure(1, 3, (14.5, 4.8), sharey=True)
    fig.suptitle("Markout curves: what a fill is worth after the fact", x=0.01, ha="left")
    titles = {"informed": "Informed counterparty", "uninformed": "Uninformed counterparty", "all": "All fills"}
    labels = ["latent S" if np.isinf(h) else f"{h:g}" for h in horizons]
    for ax, cp in zip(axes, panels):
        x = _category_axis(ax, labels, "Steps after the fill, marked to mid (0: mid before the trade)")
        for strategy in _ordered_strategies(data.strategy):
            rows = data[(data.strategy == strategy) & (data.counterparty == cp)].sort_values("horizon")
            style = _strategy_style(strategy)
            ax.errorbar(
                x,
                rows.markout,
                yerr=[rows.markout - rows.markout_lo, rows.markout_hi - rows.markout],
                ecolor=style["color"],
                elinewidth=1.0,
                label=strategy,
                **style,
            )
        _zero_line(ax)
        ax.set_title(titles[cp])
    axes[0].set_ylabel("Markout per unit, ticks (negative: adversely selected)")
    fig.text(
        0.01,
        -0.04,
        "\"latent S\": the fill's edge against the latent price at the moment of the fill, which is what "
        "the mid-marked markout converges to.",
        fontsize=8.5,
        color=INK_SECONDARY,
    )
    axes[-1].legend(loc="upper right")
    return _save(fig, path)


def plot_calibration(survival: pd.DataFrame, k: float, path: Path) -> Path:
    """How deep market orders reach, with the exponential the oracle k comes from."""
    fig, ax = _figure(1, 1, (7.2, 4.6))
    ax.plot(survival.depth, survival.share, color=BLUE, marker="o", markeredgecolor=SURFACE, linestyle="", label="Observed")
    grid = np.linspace(0.5, float(survival.depth.max()), 100)
    ax.plot(grid, np.exp(-k * (grid - 0.5)), color=ORANGE, linewidth=1.8, label=f"exp(−k (δ − ½)), k = {k:.3f}")
    ax.set_yscale("log")
    ax.set_title("Share of market orders reaching at least δ ticks from mid")
    ax.set_xlabel("Distance from mid, δ (ticks)")
    ax.set_ylabel("Share of market orders (log scale)")
    ax.legend(loc="upper right")
    return _save(fig, path)
