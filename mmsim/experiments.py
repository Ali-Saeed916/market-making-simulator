"""The experiment suite.

Each experiment is a function of a :class:`Context`. It builds a list of tasks, runs
them, reduces the per-run table to summary tables, draws its figures and writes
everything, with a manifest recording seeds and settings, to
``<out_dir>/<experiment name>/``.

All experiments use the same seeds, so any two configurations anywhere in the suite
are paired: they saw the same latent price path, the same arrival times and the
same order sizes. Differences between configurations are therefore estimated from
per-seed differences, and each difference table reports how many seeds would be
needed to detect the observed effect.
"""

from __future__ import annotations

import math
import time
from concurrent.futures import Executor
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Mapping, Sequence

import numpy as np
import pandas as pd

from mmsim import plotting
from mmsim.config import (
    AnalysisConfig,
    ExperimentConfig,
    FlowConfig,
    MakerConfig,
    StrategyDefaults,
    StrategyParams,
)
from mmsim.estimators import k_from_mean_excess
from mmsim.metrics import markout_table, paired_difference, pnl_paths, summarise
from mmsim.report import (
    environment_info,
    markdown_table,
    write_manifest,
    write_summary,
    write_table,
)
from mmsim.runner import Task, run_tasks
from mmsim.simulator import run_session
from mmsim.strategies import BookState, Quotes, Strategy, build_strategy, strategy_label

__all__ = ["Context", "EXPERIMENTS", "Experiment", "run_experiment"]

INFORMED_MODELS: dict[bool, str] = {False: "always trades", True: "trades only at a profit"}
"""Display names of the two informed-trader models (``FlowConfig.informed_selective``)."""


@dataclass(frozen=True)
class Context:
    """Everything an experiment needs: configuration, output location, worker pool."""

    out_dir: Path
    flow: FlowConfig
    maker: MakerConfig
    analysis: AnalysisConfig
    defaults: StrategyDefaults
    experiment: ExperimentConfig
    executor: Executor | None = None
    command: str = ""

    def run(self, tasks: Sequence[Task]) -> pd.DataFrame:
        return run_tasks(tasks, self.maker, self.analysis, self.executor)

    def rng(self) -> np.random.Generator:
        """Generator for bootstrap resampling in this experiment's analysis."""
        return np.random.default_rng(self.analysis.bootstrap_seed)


@dataclass(frozen=True)
class Experiment:
    name: str
    title: str
    question: str
    run: Callable[[Context], "Outcome"]


@dataclass(frozen=True)
class Outcome:
    """What an experiment produced, before it is written to disk."""

    runs: pd.DataFrame | None
    tables: Mapping[str, pd.DataFrame]
    figures: Sequence[Path]
    sections: Sequence[tuple[str, str]]
    findings: Mapping[str, object]
    seeds: Sequence[int]


# ----------------------------------------------------------------------- helpers

PNL_COLUMNS: dict[str, str] = {
    "n_seeds": "Seeds",
    "pnl_mean": "Mean PnL",
    "pnl_mean_lo": "95% lo",
    "pnl_mean_hi": "95% hi",
    "pnl_std": "SD",
    "sharpe": "Sharpe",
    "pnl_p5": "5th pct",
}


def _tasks(
    flow: FlowConfig, params: StrategyParams, seeds: Sequence[int], **labels: object
) -> list[Task]:
    return [Task(flow, params, seed, tuple(labels.items())) for seed in seeds]


def _difference_row(
    a: pd.Series,
    b: pd.Series,
    ctx: Context,
    rng: np.random.Generator,
    statistics: Sequence[str] = ("mean", "std", "p5"),
) -> dict[str, float]:
    """Paired ``a - b`` for several statistics, flattened into one table row."""
    row: dict[str, float] = {}
    for statistic in statistics:
        result = paired_difference(a.to_numpy(), b.to_numpy(), ctx.analysis, rng, statistic)
        row[f"{statistic}_diff"] = result["diff"]
        row[f"{statistic}_lo"] = result["lo"]
        row[f"{statistic}_hi"] = result["hi"]
        row[f"{statistic}_seeds_required"] = result["seeds_required"]
    return row


def _seed_note(differences: pd.DataFrame, n_seeds: int, columns: Sequence[str]) -> str:
    """Plain statement of how the sample size compares with what the differences need."""
    lines = [
        f"Each configuration was run on the same {n_seeds} seeds, so differences are paired. "
        "`seeds_required` is the number of seeds at which the observed difference would be "
        "detected at the 5% level with 80% power, given the observed spread of per-seed "
        "differences. A value above the number of seeds used means that difference is not "
        "established by this run.",
        "",
    ]
    for column in columns:
        needed = differences[column].replace([np.inf, -np.inf], np.nan).dropna()
        if needed.empty:
            continue
        within = int((needed <= n_seeds).sum())
        lines.append(
            f"- `{column}`: {within} of {len(needed)} comparisons need no more than the "
            f"{n_seeds} seeds used (median requirement {needed.median():,.0f}, "
            f"largest {needed.max():,.0f})."
        )
    return "\n".join(lines)


# ------------------------------------------------------------ 0. calibration


class _DepthRecorder(Strategy):
    """Quotes nothing and records how deep each market order reaches."""

    name = "DepthRecorder"
    observes_trades = True

    def __init__(self) -> None:
        self.depths: list[float] = []

    def quote(self, book: BookState, inventory: int, time_remaining: float) -> Quotes:
        return Quotes(None, 0, None, 0, 0)

    def on_trade(self, depth: float) -> None:
        self.depths.append(depth)


def calibrate(ctx: Context) -> Outcome:
    """Measure the fill-intensity decay ``k`` and describe the book with no maker in it."""
    exp = ctx.experiment
    seeds = list(range(exp.calibration_base_seed, exp.calibration_base_seed + exp.calibration_sessions))
    depths: list[float] = []
    book_rows = []
    for seed in seeds:
        recorder = _DepthRecorder()
        result = run_session(ctx.flow, recorder, seed)
        depths.extend(recorder.depths)
        book_rows.append(
            {
                "seed": seed,
                "mean_spread": float(np.nanmean(result.spread)),
                "one_sided_share": float(np.isnan(result.spread).mean()),
                "tracking_error_sd": float(np.std(result.latent - result.mid)),
                "mid_change_sd_per_step": float(np.std(np.diff(result.mid))),
            }
        )
    depth = np.asarray(depths)
    excess = np.maximum(depth - 0.5, 0.0)
    estimator = ctx.defaults.estimator
    k = k_from_mean_excess(float(excess.mean()), estimator.k_min, estimator.k_max)
    grid = np.arange(0.5, 10.5, 0.5)
    survival = pd.DataFrame({"depth": grid, "share": [(depth >= d).mean() for d in grid]})
    survival = survival[survival.share > 0]
    survival["fitted"] = np.exp(-k * (survival.depth - 0.5))
    book = pd.DataFrame(book_rows)
    figure = plotting.plot_calibration(survival, k, ctx.out_dir / "calibrate" / "fill_intensity.png")
    ambient = book.drop(columns="seed").mean()
    body = (
        f"Sessions with no market maker: {len(seeds)} (seeds {seeds[0]} to {seeds[-1]}).\n\n"
        f"- Market orders observed: {depth.size:,}\n"
        f"- Mean depth reached from mid: {depth.mean():.3f} ticks\n"
        f"- Fill-intensity decay (geometric MLE): **k = {k:.4f}** per tick\n"
        f"- `StrategyDefaults.k` in use: {ctx.defaults.k}\n"
        f"- `FlowConfig.background_decay` (where background orders are placed): "
        f"{ctx.flow.background_decay}\n"
        f"- Mean spread of the book: {ambient.mean_spread:.2f} ticks\n"
        f"- Share of steps with an empty side: {ambient.one_sided_share:.4%}\n"
        f"- Standard deviation of (latent price − mid): {ambient.tracking_error_sd:.2f} ticks\n"
    )
    return Outcome(
        runs=book,
        tables={"survival": survival},
        figures=[figure],
        sections=[("Result", body), ("Depth reached by market orders", markdown_table(survival))],
        findings={
            "k": k,
            "mean_depth": float(depth.mean()),
            "mean_spread": float(ambient.mean_spread),
            "tracking_error_sd": float(ambient.tracking_error_sd),
            "one_sided_share": float(ambient.one_sided_share),
        },
        seeds=seeds,
    )


# --------------------------------------------------------- 1. half-spread sweep


def spread_sweep(ctx: Context) -> Outcome:
    exp, defaults = ctx.experiment, ctx.defaults
    seeds = exp.seeds
    tasks = [
        task
        for half in exp.half_spread_grid
        for task in _tasks(ctx.flow, defaults.fixed_spread(half), seeds, half_spread=half)
    ]
    runs = ctx.run(tasks)
    summary = summarise(runs, ["half_spread"], ctx.analysis)

    pnl = runs.pivot(index="seed", columns="half_spread", values="pnl")
    best = float(summary.loc[summary.pnl_mean.idxmax(), "half_spread"])
    rng = ctx.rng()
    differences = pd.DataFrame(
        [
            {"best_half_spread": best, "half_spread": half, **_difference_row(pnl[best], pnl[half], ctx, rng, ("mean",))}
            for half in exp.half_spread_grid
            if half != best
        ]
    )
    failure_columns = {
        "half_spread": "Half-spread",
        "quoted_half_spread": "Quoted half-spread",
        "volume_passive": "Units filled",
        "informed_fill_share": "Informed share of fills",
        "effective_half_spread": "Effective half-spread",
        "markout_100_uninformed": "Markout@100 uninformed",
        "markout_100_informed": "Markout@100 informed",
        "markout_latent_informed": "Latent edge, informed",
        "edge_uninformed": "Edge: uninformed",
        "edge_informed": "Edge: informed",
        "carry": "Inventory carry",
        "pnl_mean": "Mean PnL",
        "pnl_std": "SD",
        "max_abs_inventory": "Mean max |inventory|",
    }
    figure = plotting.plot_spread_sweep(summary, ctx.out_dir / "spread_sweep" / "spread_sweep.png")

    tightest, widest = min(exp.half_spread_grid), max(exp.half_spread_grid)
    rows = summary.set_index("half_spread")
    interpretation = (
        f"Mean PnL peaks at a half-spread of {best:g} ticks ({rows.loc[best, 'pnl_mean']:.0f}) and "
        f"falls on both sides: {rows.loc[tightest, 'pnl_mean']:.0f} at {tightest:g} ticks and "
        f"{rows.loc[widest, 'pnl_mean']:.0f} at {widest:g} ticks.\n\n"
        f"- Too tight ({tightest:g}): {rows.loc[tightest, 'volume_passive']:.0f} units filled per session; "
        f"informed fills cost {rows.loc[tightest, 'edge_informed']:.0f} and inventory carry "
        f"{rows.loc[tightest, 'carry']:.0f}, against {rows.loc[tightest, 'edge_uninformed']:.0f} earned from "
        f"uninformed fills. Per unit, an informed fill is worth "
        f"{rows.loc[tightest, 'markout_latent_informed']:.2f} ticks against the latent price at the "
        f"moment of the fill, and {rows.loc[tightest, 'markout_100_informed']:.2f} ticks against the "
        f"mid 100 steps later.\n"
        f"- Too wide ({widest:g}): {rows.loc[widest, 'volume_passive']:.1f} units filled per session; each "
        f"fill is profitable but there are too few of them."
    )
    return Outcome(
        runs=runs,
        tables={"summary": summary, "differences_vs_best": differences},
        figures=[figure],
        sections=[
            ("Result", interpretation),
            ("PnL by half-spread", markdown_table(summary, {"half_spread": "Half-spread", **PNL_COLUMNS})),
            ("The two failure modes", markdown_table(summary, failure_columns)),
            (
                "Best half-spread against each other one (paired, mean PnL)",
                markdown_table(
                    differences,
                    {
                        "half_spread": "Half-spread",
                        "mean_diff": "PnL of best − PnL of this",
                        "mean_lo": "95% lo",
                        "mean_hi": "95% hi",
                        "mean_seeds_required": "Seeds required",
                    },
                )
                + "\n\nThe best half-spread is chosen on the same seeds it is compared on, which "
                "flatters it slightly against its close neighbours; the comparisons against the "
                "tight and wide ends are far outside that effect.",
            ),
            ("Sample size", _seed_note(differences, len(seeds), ["mean_seeds_required"])),
        ],
        findings={
            "best_half_spread": best,
            "pnl_by_half_spread": dict(zip(summary.half_spread, summary.pnl_mean)),
        },
        seeds=seeds,
    )


# ------------------------------------------------------------ 2. gamma frontier


def gamma_frontier(ctx: Context) -> Outcome:
    exp, defaults = ctx.experiment, ctx.defaults
    seeds = exp.seeds
    half_spreads = sorted(set(exp.frontier_half_spreads) | {defaults.half_spread})
    tasks: list[Task] = []
    for gamma in exp.gamma_grid:
        for params in (
            defaults.inventory_skew(gamma),
            defaults.avellaneda_stoikov(gamma),
            defaults.adaptive(gamma=gamma),
        ):
            tasks += _tasks(ctx.flow, params, seeds, param_name="gamma", param=gamma)
    for half in half_spreads:
        tasks += _tasks(ctx.flow, defaults.fixed_spread(half), seeds, param_name="half_spread", param=half)
    runs = ctx.run(tasks)
    summary = summarise(runs, ["strategy", "param_name", "param"], ctx.analysis)

    baseline_name = strategy_label(defaults.fixed_spread())
    keyed = runs.assign(config=runs.strategy + "|" + runs.param.map("{:g}".format))
    pnl = keyed.pivot(index="seed", columns="config", values="pnl")
    baseline = pnl[f"{baseline_name}|{defaults.half_spread:g}"]
    rng = ctx.rng()
    rows = []
    for row in summary[summary.param_name == "gamma"].itertuples():
        rows.append(
            {
                "strategy": row.strategy,
                "gamma": row.param,
                "pnl_mean": row.pnl_mean,
                "pnl_std": row.pnl_std,
                "sharpe": row.sharpe,
                **_difference_row(pnl[f"{row.strategy}|{row.param:g}"], baseline, ctx, rng, ("mean", "std")),
            }
        )
    differences = pd.DataFrame(rows)
    figure = plotting.plot_frontier(
        summary, (baseline_name, defaults.half_spread), ctx.out_dir / "gamma_frontier" / "frontier.png"
    )

    base_row = summary[(summary.strategy == baseline_name) & np.isclose(summary.param, defaults.half_spread)].iloc[0]
    lines = [
        f"Fixed-spread baseline (half-spread {defaults.half_spread:g}): mean {base_row.pnl_mean:.0f}, "
        f"SD {base_row.pnl_std:.0f}, Sharpe {base_row.sharpe:.2f}.",
        "",
    ]
    best_rows = {}
    for strategy, frame in differences.groupby("strategy", sort=False):
        top = frame.loc[frame.sharpe.idxmax()]
        best_rows[strategy] = top
        lines.append(
            f"- {strategy}: best Sharpe {top.sharpe:.2f} at γ = {top.gamma:g} "
            f"(mean {top.pnl_mean:.0f}, SD {top.pnl_std:.0f}). Against the baseline on the same seeds: "
            f"mean {top.mean_diff:+.0f} [{top.mean_lo:+.0f}, {top.mean_hi:+.0f}], "
            f"SD {top.std_diff:+.0f} [{top.std_lo:+.0f}, {top.std_hi:+.0f}]."
        )
    summary_columns = {"strategy": "Strategy", "param_name": "Swept", "param": "Value", **PNL_COLUMNS}
    return Outcome(
        runs=runs,
        tables={"summary": summary, "differences_vs_baseline": differences},
        figures=[figure],
        sections=[
            ("Result", "\n".join(lines)),
            ("Frontier points", markdown_table(summary, summary_columns)),
            (
                "Each point against the fixed-spread baseline (paired)",
                markdown_table(
                    differences,
                    {
                        "strategy": "Strategy",
                        "gamma": "γ",
                        "mean_diff": "Δ mean",
                        "mean_lo": "lo",
                        "mean_hi": "hi",
                        "mean_seeds_required": "Seeds req. (mean)",
                        "std_diff": "Δ SD",
                        "std_lo": "SD lo",
                        "std_hi": "SD hi",
                        "std_seeds_required": "Seeds req. (SD)",
                    },
                ),
            ),
            ("Sample size", _seed_note(differences, len(seeds), ["mean_seeds_required", "std_seeds_required"])),
        ],
        findings={
            "baseline": {"mean": base_row.pnl_mean, "std": base_row.pnl_std, "sharpe": base_row.sharpe},
            "best_sharpe": {
                s: {"gamma": r.gamma, "mean": r.pnl_mean, "std": r.pnl_std, "sharpe": r.sharpe}
                for s, r in best_rows.items()
            },
        },
        seeds=seeds,
    )


# -------------------------------------------------------- 3. informed-flow sweep


def _breakeven(grid: pd.DataFrame, analysis: AnalysisConfig) -> pd.DataFrame:
    """Best fixed half-spread at each phi, chosen and evaluated on separate seeds.

    Taking the maximum of several noisy means overstates the best one. The best
    half-spread is therefore chosen on every other seed and its PnL reported on
    the remaining seeds, which the choice never saw.
    """
    from statistics import NormalDist

    z = NormalDist().inv_cdf(1.0 - (1.0 - analysis.ci_level) / 2.0)
    rows = []
    for (model, phi), frame in grid.groupby(["model", "phi"], sort=False):
        pnl = frame.pivot(index="seed", columns="half_spread", values="pnl").sort_index()
        selection, evaluation = pnl.iloc[::2], pnl.iloc[1::2]
        best = float(selection.mean().idxmax())
        held_out = evaluation[best]
        mean = float(held_out.mean())
        se = float(held_out.std(ddof=1)) / math.sqrt(len(held_out))
        rows.append(
            {
                "model": model,
                "phi": phi,
                "best_half_spread": best,
                "selection_mean": float(selection[best].mean()),
                "eval_mean": mean,
                "eval_lo": mean - z * se,
                "eval_hi": mean + z * se,
                "eval_seeds": len(held_out),
                "profitable": mean - z * se > 0.0,
            }
        )
    return pd.DataFrame(rows)


def informed_sweep(ctx: Context) -> Outcome:
    exp, defaults = ctx.experiment, ctx.defaults
    seeds = exp.seeds
    half_spreads = sorted(set(exp.phi_half_spread_grid) | {defaults.half_spread})
    tasks: list[Task] = []
    for selective, model in INFORMED_MODELS.items():
        for phi in exp.phi_grid:
            flow = replace(ctx.flow, phi=phi, informed_selective=selective)
            for half in half_spreads:
                tasks += _tasks(flow, defaults.fixed_spread(half), seeds, model=model, phi=phi, half_spread=half)
            for params in (defaults.inventory_skew(), defaults.avellaneda_stoikov(), defaults.adaptive()):
                tasks += _tasks(flow, params, seeds, model=model, phi=phi, half_spread=math.nan)
    runs = ctx.run(tasks)

    fixed_name = strategy_label(defaults.fixed_spread())
    grid = runs[runs.strategy == fixed_name]
    line = pd.concat(
        [grid[np.isclose(grid.half_spread, defaults.half_spread)], runs[runs.strategy != fixed_name]],
        ignore_index=True,
    )
    by_strategy = summarise(line, ["model", "strategy", "phi"], ctx.analysis)
    by_grid = summarise(grid, ["model", "phi", "half_spread"], ctx.analysis)
    breakeven = _breakeven(grid, ctx.analysis)

    rng = ctx.rng()
    degradation_rows, versus_rows = [], []
    for model in INFORMED_MODELS.values():
        panel = line[line.model == model]
        pnl = panel.assign(key=panel.strategy + "|" + panel.phi.map("{:g}".format)).pivot(
            index="seed", columns="key", values="pnl"
        )
        for strategy in dict.fromkeys(panel.strategy):
            for phi in exp.phi_grid:
                here = pnl[f"{strategy}|{phi:g}"]
                if phi != exp.phi_grid[0]:
                    start = pnl[f"{strategy}|{exp.phi_grid[0]:g}"]
                    degradation_rows.append(
                        {"model": model, "strategy": strategy, "phi": phi, **_difference_row(here, start, ctx, rng, ("mean",))}
                    )
                if strategy != fixed_name:
                    versus_rows.append(
                        {
                            "model": model,
                            "strategy": strategy,
                            "phi": phi,
                            **_difference_row(here, pnl[f"{fixed_name}|{phi:g}"], ctx, rng, ("mean", "std")),
                        }
                    )
    degradation = pd.DataFrame(degradation_rows)
    versus_fixed = pd.DataFrame(versus_rows)

    directory = ctx.out_dir / "informed_sweep"
    figures = [
        plotting.plot_phi_degradation(by_strategy, directory / "pnl_vs_phi.png"),
        plotting.plot_phi_heatmap(by_grid, directory / "fixed_spread_grid.png"),
        plotting.plot_breakeven(breakeven, directory / "best_spread_vs_phi.png"),
    ]

    realised = (
        runs.groupby(["model", "phi"], sort=False)[["n_informed_orders", "n_market_orders"]].mean().reset_index()
    )
    realised["informed_share_of_orders"] = realised.n_informed_orders / realised.n_market_orders
    lines, thresholds = [], {}
    for model in INFORMED_MODELS.values():
        table = breakeven[breakeven.model == model].sort_values("phi")
        unprofitable = table[~table.profitable]
        thresholds[model] = float(unprofitable.phi.iloc[0]) if len(unprofitable) else None
        last = table.iloc[-1]
        if thresholds[model] is None:
            lines.append(
                f"- Informed trader {model}: the best fixed half-spread stays profitable on held-out "
                f"seeds at every φ tested, up to φ = {last.phi:g} (mean {last.eval_mean:.0f}, 95% CI "
                f"[{last.eval_lo:.0f}, {last.eval_hi:.0f}], half-spread {last.best_half_spread:g})."
            )
        else:
            first = unprofitable.iloc[0]
            lines.append(
                f"- Informed trader {model}: from φ = {first.phi:g} the best fixed half-spread is no "
                f"longer distinguishable from zero on held-out seeds (mean {first.eval_mean:.0f}, 95% CI "
                f"[{first.eval_lo:.0f}, {first.eval_hi:.0f}], half-spread {first.best_half_spread:g})."
            )
    strategy_columns = {"model": "Informed trader", "strategy": "Strategy", "phi": "φ", **PNL_COLUMNS}
    return Outcome(
        runs=runs,
        tables={
            "summary_by_strategy": by_strategy,
            "summary_fixed_spread_grid": by_grid,
            "breakeven": breakeven,
            "degradation_vs_phi0": degradation,
            "differences_vs_fixed_spread": versus_fixed,
            "realised_informed_share": realised,
        },
        figures=figures,
        sections=[
            ("Where market making stops paying", "\n".join(lines)),
            ("PnL by strategy and informed fraction", markdown_table(by_strategy, strategy_columns)),
            (
                "Best fixed half-spread at each φ (chosen on even seeds, evaluated on odd)",
                markdown_table(
                    breakeven,
                    {
                        "model": "Informed trader",
                        "phi": "φ",
                        "best_half_spread": "Best half-spread",
                        "selection_mean": "Mean (selection seeds)",
                        "eval_mean": "Mean (held-out seeds)",
                        "eval_lo": "95% lo",
                        "eval_hi": "95% hi",
                        "profitable": "Profitable",
                    },
                ),
            ),
            (
                "Realised informed share of market orders",
                markdown_table(
                    realised,
                    {"model": "Informed trader", "phi": "φ", "informed_share_of_orders": "Informed share of orders sent"},
                ),
            ),
            (
                "Each strategy against FixedSpread at the same φ (paired)",
                markdown_table(
                    versus_fixed,
                    {
                        "model": "Informed trader",
                        "strategy": "Strategy",
                        "phi": "φ",
                        "mean_diff": "Δ mean",
                        "mean_lo": "lo",
                        "mean_hi": "hi",
                        "mean_seeds_required": "Seeds req. (mean)",
                        "std_diff": "Δ SD",
                        "std_seeds_required": "Seeds req. (SD)",
                    },
                ),
            ),
            (
                "Sample size",
                _seed_note(versus_fixed, len(seeds), ["mean_seeds_required", "std_seeds_required"])
                + "\n\n"
                + _seed_note(degradation, len(seeds), ["mean_seeds_required"]).split("\n\n")[-1]
                + " (each strategy at each φ against the same strategy at φ = 0).",
            ),
        ],
        findings={"first_unprofitable_phi": thresholds},
        seeds=seeds,
    )


# ------------------------------------------------------------- 4. jump stress


def jump_stress(ctx: Context) -> Outcome:
    exp, defaults = ctx.experiment, ctx.defaults
    seeds = list(range(exp.base_seed, exp.base_seed + exp.n_seeds * exp.jump_seed_multiple))
    regimes = {
        "no jump": replace(ctx.flow, jump_probability=0.0),
        "jump": replace(ctx.flow, jump_probability=exp.jump_probability),
    }
    strategies = (
        defaults.fixed_spread(),
        defaults.inventory_skew(),
        defaults.avellaneda_stoikov(),
        defaults.adaptive(),
    )
    tasks = [
        task
        for regime, flow in regimes.items()
        for params in strategies
        for task in _tasks(flow, params, seeds, regime=regime)
    ]
    runs = ctx.run(tasks)
    summary = summarise(runs, ["regime", "strategy"], ctx.analysis)

    fixed_name = strategy_label(defaults.fixed_spread())
    jump = runs[runs.regime == "jump"]
    quiet = runs[runs.regime == "no jump"]
    pnl_jump = jump.pivot(index="seed", columns="strategy", values="pnl")
    pnl_quiet = quiet.pivot(index="seed", columns="strategy", values="pnl")
    rng = ctx.rng()
    differences = pd.DataFrame(
        [
            {"strategy": name, **_difference_row(pnl_jump[name], pnl_jump[fixed_name], ctx, rng, ("p5", "mean", "std"))}
            for name in pnl_jump.columns
            if name != fixed_name
        ]
    )
    mechanism_rows = []
    for name in dict.fromkeys(jump.strategy):
        frame = jump[jump.strategy == name].set_index("seed")
        fired = frame[frame.jump_size != 0.0]
        cost = (pnl_jump[name] - pnl_quiet[name]).loc[fired.index]
        exposure = fired.inventory_before_jump * fired.jump_size
        mechanism_rows.append(
            {
                "strategy": name,
                "sessions_with_jump": len(fired),
                "mean_abs_inventory_before_jump": float(fired.inventory_before_jump.abs().mean()),
                "wrong_way_share": float((exposure < 0).mean()),
                "flat_share": float((fired.inventory_before_jump == 0).mean()),
                "mean_exposure_pnl": float(exposure.mean()),
                "p5_exposure_pnl": float(exposure.quantile(ctx.analysis.tail_quantile)),
                "mean_jump_cost": float(cost.mean()),
                "p5_jump_cost": float(cost.quantile(ctx.analysis.tail_quantile)),
                "worst_jump_cost": float(cost.min()),
                "corr_exposure_cost": float(np.corrcoef(exposure, cost)[0, 1]) if exposure.std() > 0 else math.nan,
            }
        )
    mechanism = pd.DataFrame(mechanism_rows)
    figure = plotting.plot_jump_stress(summary, runs, ctx.out_dir / "jump_stress" / "jump_stress.png")

    tail = summary[summary.regime == "jump"].set_index("strategy")
    calm = summary[summary.regime == "no jump"].set_index("strategy")
    lines = [
        f"5th-percentile PnL with one jump per session ({len(seeds)} seeds; jump at least "
        f"{ctx.flow.jump_min_size:g} ticks, Pareto tail exponent {ctx.flow.jump_tail_exponent:g}):",
        "",
    ]
    for name in tail.index:
        lines.append(
            f"- {name}: {tail.loc[name, 'pnl_p5']:.0f} [{tail.loc[name, 'pnl_p5_lo']:.0f}, "
            f"{tail.loc[name, 'pnl_p5_hi']:.0f}] with the jump, {calm.loc[name, 'pnl_p5']:.0f} without."
        )
    lines.append("")
    for row in differences.itertuples():
        lines.append(
            f"- {row.strategy} minus {fixed_name}, 5th percentile, same seeds: {row.p5_diff:+.0f} "
            f"[{row.p5_lo:+.0f}, {row.p5_hi:+.0f}]; seeds required {row.p5_seeds_required:,.0f}."
        )
    regime_columns = {"regime": "Regime", "strategy": "Strategy", **PNL_COLUMNS, "pnl_p5_lo": "5th pct lo", "pnl_p5_hi": "5th pct hi"}
    return Outcome(
        runs=runs,
        tables={"summary": summary, "differences_vs_fixed_spread": differences, "mechanism": mechanism},
        figures=[figure],
        sections=[
            ("Result", "\n".join(lines)),
            ("PnL by regime and strategy", markdown_table(summary, regime_columns)),
            (
                "Why: the position carried into the jump",
                markdown_table(
                    mechanism,
                    {
                        "strategy": "Strategy",
                        "mean_abs_inventory_before_jump": "Mean |inventory| before jump",
                        "wrong_way_share": "Share caught wrong way",
                        "flat_share": "Share flat",
                        "mean_jump_cost": "Mean cost of jump",
                        "p5_jump_cost": "5th pct cost of jump",
                        "worst_jump_cost": "Worst cost of jump",
                        "corr_exposure_cost": "Corr(inventory × jump, cost)",
                    },
                )
                + "\n\nThe cost of the jump is PnL with the jump minus PnL without it on the same seed. "
                "Exposure is the inventory held just before the jump times the jump size.",
            ),
            (
                "Against FixedSpread with the jump (paired)",
                markdown_table(
                    differences,
                    {
                        "strategy": "Strategy",
                        "p5_diff": "Δ 5th pct",
                        "p5_lo": "lo",
                        "p5_hi": "hi",
                        "p5_seeds_required": "Seeds req. (5th pct)",
                        "mean_diff": "Δ mean",
                        "mean_seeds_required": "Seeds req. (mean)",
                        "std_diff": "Δ SD",
                        "std_seeds_required": "Seeds req. (SD)",
                    },
                ),
            ),
            (
                "Sample size",
                _seed_note(differences, len(seeds), ["p5_seeds_required", "mean_seeds_required", "std_seeds_required"])
                + f"\n\nA 5th percentile of {len(seeds)} sessions rests on about "
                f"{int(len(seeds) * ctx.analysis.tail_quantile)} observations, which is why this "
                f"experiment uses {exp.jump_seed_multiple} times the seeds of the others.",
            ),
        ],
        findings={
            "p5_with_jump": tail.pnl_p5.to_dict(),
            "p5_without_jump": calm.pnl_p5.to_dict(),
            "mean_abs_inventory_before_jump": mechanism.set_index("strategy").mean_abs_inventory_before_jump.to_dict(),
        },
        seeds=seeds,
    )


# ---------------------------------------------------------- 5. estimation cost


def estimation_cost(ctx: Context) -> Outcome:
    exp, defaults = ctx.experiment, ctx.defaults
    seeds = exp.seeds
    m = exp.prior_misspecification
    reference = "Oracle σ and k"
    variants: dict[str, StrategyParams] = {
        reference: defaults.adaptive(online=False),
        "Online, prior = oracle": defaults.adaptive(online=True),
        f"Online, prior σ×{m:g}, k÷{m:g}": defaults.adaptive(online=True, sigma=defaults.sigma * m, k=defaults.k / m),
        f"Online, prior σ÷{m:g}, k×{m:g}": defaults.adaptive(online=True, sigma=defaults.sigma / m, k=defaults.k * m),
    }
    tasks = [task for name, params in variants.items() for task in _tasks(ctx.flow, params, seeds, variant=name)]
    runs = ctx.run(tasks)
    summary = summarise(runs, ["variant"], ctx.analysis)

    pnl = runs.pivot(index="seed", columns="variant", values="pnl")
    rng = ctx.rng()
    differences = pd.DataFrame(
        [
            {"variant": name, **_difference_row(pnl[name], pnl[reference], ctx, rng)}
            for name in variants
            if name != reference
        ]
    )
    traces: dict[str, list[dict[str, np.ndarray]]] = {}
    for name, params in variants.items():
        if name == reference:
            continue
        traces[name] = [
            run_session(ctx.flow, build_strategy(params, ctx.flow), seed).diagnostics
            for seed in seeds[: exp.trace_seeds]
        ]
    figure = plotting.plot_estimation_cost(
        runs, traces, (defaults.sigma, defaults.k), reference, ctx.out_dir / "estimation_cost" / "estimation_cost.png"
    )

    rows = summary.set_index("variant")
    oracle = rows.loc[reference]
    lines = [
        f"Oracle parameters (σ = {defaults.sigma:g}, k = {defaults.k:g}): mean {oracle.pnl_mean:.0f}, "
        f"SD {oracle.pnl_std:.0f}, Sharpe {oracle.sharpe:.2f}, 5th percentile {oracle.pnl_p5:.0f}.",
        "",
    ]
    for row in differences.itertuples():
        stats = rows.loc[row.variant]
        lines.append(
            f"- {row.variant}: mean {row.mean_diff:+.0f} [{row.mean_lo:+.0f}, {row.mean_hi:+.0f}], "
            f"SD {row.std_diff:+.0f} [{row.std_lo:+.0f}, {row.std_hi:+.0f}], 5th percentile "
            f"{row.p5_diff:+.0f} [{row.p5_lo:+.0f}, {row.p5_hi:+.0f}] relative to oracle; Sharpe "
            f"{stats.sharpe:.2f}. Average estimates over the session: σ̂ = {stats.sigma_hat_mean:.3f}, "
            f"k̂ = {stats.k_hat_mean:.3f}."
        )
    return Outcome(
        runs=runs,
        tables={"summary": summary, "differences_vs_oracle": differences},
        figures=[figure],
        sections=[
            ("Result", "\n".join(lines)),
            (
                "PnL and estimates by variant",
                markdown_table(
                    summary,
                    {
                        "variant": "Variant",
                        **PNL_COLUMNS,
                        "sigma_hat_mean": "Mean σ̂",
                        "k_hat_mean": "Mean k̂",
                        "quoted_half_spread": "Quoted half-spread",
                        "volume_passive": "Units filled",
                        "max_abs_inventory": "Mean max |inventory|",
                    },
                ),
            ),
            (
                "Against the oracle version (paired)",
                markdown_table(
                    differences,
                    {
                        "variant": "Variant",
                        "mean_diff": "Δ mean",
                        "mean_lo": "lo",
                        "mean_hi": "hi",
                        "mean_seeds_required": "Seeds req. (mean)",
                        "std_diff": "Δ SD",
                        "std_seeds_required": "Seeds req. (SD)",
                        "p5_diff": "Δ 5th pct",
                        "p5_seeds_required": "Seeds req. (5th pct)",
                    },
                ),
            ),
            (
                "Sample size",
                _seed_note(differences, len(seeds), ["mean_seeds_required", "std_seeds_required", "p5_seeds_required"]),
            ),
        ],
        findings={
            "oracle": {"mean": oracle.pnl_mean, "std": oracle.pnl_std, "sharpe": oracle.sharpe},
            "mean_diff_vs_oracle": dict(zip(differences.variant, differences.mean_diff)),
            "std_diff_vs_oracle": dict(zip(differences.variant, differences.std_diff)),
        },
        seeds=seeds,
    )


# ------------------------------------------------------------- comparison table

RESULT_ROWS: tuple[tuple[str, str], ...] = (
    ("Seeds", "n_seeds"),
    ("Mean PnL", "pnl_mean"),
    ("  95% CI low", "pnl_mean_lo"),
    ("  95% CI high", "pnl_mean_hi"),
    ("PnL standard deviation", "pnl_std"),
    ("Sharpe-style ratio (mean / SD)", "sharpe"),
    ("  95% CI low", "sharpe_lo"),
    ("  95% CI high", "sharpe_hi"),
    ("5th-percentile PnL", "pnl_p5"),
    ("  95% CI low", "pnl_p5_lo"),
    ("  95% CI high", "pnl_p5_hi"),
    ("Spread capture (realised round trips)", "pnl_realised"),
    ("Mark-to-market of open inventory", "pnl_open_mtm"),
    ("Largest reconciliation error", "recon_error_max"),
    ("Edge on uninformed fills", "edge_uninformed"),
    ("Edge on informed fills", "edge_informed"),
    ("Edge on own market orders", "edge_aggressive"),
    ("Inventory carry", "carry"),
    ("PnL marked to mid instead", "pnl_mid_marked"),
    ("Max |inventory|, mean over sessions", "max_abs_inventory"),
    ("Max |inventory|, worst session", "max_abs_inventory_worst"),
    ("Time-weighted inventory variance", "inventory_variance"),
    ("Share of time at the inventory limit", "frac_at_limit"),
    ("Final inventory, mean", "final_inventory"),
    ("Fill rate, bid (share of quoting steps)", "fill_rate_bid"),
    ("Fill rate, ask (share of quoting steps)", "fill_rate_ask"),
    ("Units bought passively", "volume_bid"),
    ("Units sold passively", "volume_ask"),
    ("Units traded by own market orders", "volume_aggressive"),
    ("Informed share of passive fills", "informed_fill_share"),
    ("Round trips (FIFO lot pairs)", "n_round_trips"),
    ("Average holding period (steps)", "holding_period"),
    ("Quoted half-spread (ticks)", "quoted_half_spread"),
    ("Effective half-spread earned (ticks)", "effective_half_spread"),
    ("Markout to mid +1 step, all fills", "markout_1_all"),
    ("Markout to mid +10, all", "markout_10_all"),
    ("Markout to mid +100, all", "markout_100_all"),
    ("Markout to mid +1000, all", "markout_1000_all"),
    ("Edge against latent price at fill, all", "markout_latent_all"),
    ("Markout to mid +1, informed", "markout_1_informed"),
    ("Markout to mid +10, informed", "markout_10_informed"),
    ("Markout to mid +100, informed", "markout_100_informed"),
    ("Markout to mid +1000, informed", "markout_1000_informed"),
    ("Edge against latent price at fill, informed", "markout_latent_informed"),
    ("Markout to mid +1, uninformed", "markout_1_uninformed"),
    ("Markout to mid +10, uninformed", "markout_10_uninformed"),
    ("Markout to mid +100, uninformed", "markout_100_uninformed"),
    ("Markout to mid +1000, uninformed", "markout_1000_uninformed"),
    ("Edge against latent price at fill, uninformed", "markout_latent_uninformed"),
)


def comparison(ctx: Context) -> Outcome:
    exp, defaults = ctx.experiment, ctx.defaults
    seeds = exp.seeds
    strategies = (
        defaults.fixed_spread(),
        defaults.inventory_skew(),
        defaults.avellaneda_stoikov(),
        defaults.adaptive(online=False),
        defaults.adaptive(online=True),
    )
    tasks = [task for params in strategies for task in _tasks(ctx.flow, params, seeds)]
    runs = ctx.run(tasks)
    summary = summarise(runs, ["strategy"], ctx.analysis)
    markouts = markout_table(runs, ["strategy"], ctx.analysis)

    indexed = summary.set_index("strategy")
    rows = [(label, column) for label, column in RESULT_ROWS if column in indexed.columns]
    results = pd.DataFrame(
        {"Metric": [label for label, _ in rows], **{name: [indexed.loc[name, c] for _, c in rows] for name in indexed.index}}
    )
    fixed_name = strategy_label(defaults.fixed_spread())
    pnl = runs.pivot(index="seed", columns="strategy", values="pnl")
    rng = ctx.rng()
    differences = pd.DataFrame(
        [
            {"strategy": name, **_difference_row(pnl[name], pnl[fixed_name], ctx, rng)}
            for name in indexed.index
            if name != fixed_name
        ]
    )
    directory = ctx.out_dir / "comparison"
    figures = [
        plotting.plot_pnl_histograms(runs, directory / "pnl_histograms.png"),
        plotting.plot_markout_curves(markouts, directory / "markout_curves.png"),
    ]
    by_side = markouts[markouts.side != "both"]
    parameters = "\n".join(f"- {strategy_label(p)}: `{p}`" for p in strategies)
    return Outcome(
        runs=runs,
        tables={"summary": summary, "results_table": results, "markouts": markouts, "differences_vs_fixed_spread": differences},
        figures=figures,
        sections=[
            ("Parameters", parameters),
            (
                "Results table",
                markdown_table(results)
                + "\n\nPnL figures are in ticks × units per session, marked to the latent price. Markouts "
                "and spreads are in ticks per unit. Markouts are marked to the mid of the other "
                "participants' quotes; the edge against the latent price at the fill is the value "
                "they converge to.",
            ),
            (
                "Markout per unit by side and counterparty (horizon ∞: edge against the latent price at the fill)",
                markdown_table(
                    by_side,
                    {
                        "strategy": "Strategy",
                        "horizon": "Horizon",
                        "side": "Side",
                        "counterparty": "Counterparty",
                        "markout": "Markout",
                        "markout_lo": "95% lo",
                        "markout_hi": "95% hi",
                        "volume_per_session": "Units per session",
                    },
                ),
            ),
            (
                "Against FixedSpread (paired)",
                markdown_table(
                    differences,
                    {
                        "strategy": "Strategy",
                        "mean_diff": "Δ mean",
                        "mean_lo": "lo",
                        "mean_hi": "hi",
                        "mean_seeds_required": "Seeds req. (mean)",
                        "std_diff": "Δ SD",
                        "std_seeds_required": "Seeds req. (SD)",
                        "p5_diff": "Δ 5th pct",
                        "p5_seeds_required": "Seeds req. (5th pct)",
                    },
                ),
            ),
            (
                "Sample size",
                _seed_note(differences, len(seeds), ["mean_seeds_required", "std_seeds_required", "p5_seeds_required"]),
            ),
        ],
        findings={"pnl_mean": indexed.pnl_mean.to_dict(), "pnl_std": indexed.pnl_std.to_dict(), "sharpe": indexed.sharpe.to_dict()},
        seeds=seeds,
    )


# ---------------------------------------------------------------------- showcase


def showcase(ctx: Context) -> Outcome:
    """One session per strategy on the same seed, drawn in full."""
    exp, defaults = ctx.experiment, ctx.defaults
    strategies = (
        defaults.fixed_spread(),
        defaults.inventory_skew(),
        defaults.avellaneda_stoikov(),
        defaults.adaptive(online=False),
    )
    start, stop = exp.showcase_window
    stop = min(stop, ctx.flow.n_steps)
    start = min(start, max(0, stop - 1))
    figures, rows = [], []
    for params in strategies:
        result = run_session(ctx.flow, build_strategy(params, ctx.flow), exp.showcase_seed)
        paths = pnl_paths(result)
        slug = strategy_label(params).lower().replace(" (", "_").replace(")", "").replace(" ", "_")
        figures.append(
            plotting.plot_session(
                result,
                paths,
                ctx.maker.inventory_limit,
                ctx.out_dir / "showcase" / f"session_{slug}.png",
                (start, stop),
            )
        )
        rows.append(
            {
                "strategy": strategy_label(params),
                "pnl": float(paths["total"][-1]),
                "pnl_realised": float(paths["realised"][-1]),
                "pnl_open_mtm": float(paths["open_mtm"][-1]),
                "max_abs_inventory": int(np.abs(result.inventory).max()),
                "units_filled": int(result.fill_qty.sum()),
            }
        )
    table = pd.DataFrame(rows)
    return Outcome(
        runs=None,
        tables={"sessions": table},
        figures=figures,
        sections=[
            (
                "Sessions",
                f"All four strategies on seed {exp.showcase_seed}: same latent price, same arrivals.\n\n"
                + markdown_table(table),
            )
        ],
        findings={},
        seeds=[exp.showcase_seed],
    )


# ---------------------------------------------------------------------- registry

EXPERIMENTS: dict[str, Experiment] = {
    e.name: e
    for e in (
        Experiment(
            "calibrate",
            "Calibration of the fill-intensity decay k",
            "How fast does the chance of a quote being hit fall with its distance from mid?",
            calibrate,
        ),
        Experiment(
            "spread_sweep",
            "Experiment 1: FixedSpread half-spread sweep",
            "Is PnL non-monotonic in the quoted spread, and what breaks at each end?",
            spread_sweep,
        ),
        Experiment(
            "gamma_frontier",
            "Experiment 2: risk-aversion frontier",
            "What mean-versus-risk frontier does gamma trace, and where does the fixed-spread baseline sit?",
            gamma_frontier,
        ),
        Experiment(
            "informed_sweep",
            "Experiment 3: informed-flow sweep",
            "How does each strategy degrade as the informed fraction rises, and when does market making stop paying?",
            informed_sweep,
        ),
        Experiment(
            "jump_stress",
            "Experiment 4: jump-risk stress test",
            "Does inventory skewing protect the tail when the latent price jumps?",
            jump_stress,
        ),
        Experiment(
            "estimation_cost",
            "Experiment 5: cost of online estimation",
            "How much does AdaptiveAS lose by estimating sigma and k instead of being given them?",
            estimation_cost,
        ),
        Experiment(
            "comparison",
            "Strategy comparison: full metric set",
            "How do the strategies compare on every metric at the baseline parameters?",
            comparison,
        ),
        Experiment(
            "showcase",
            "Single-session figures",
            "What does one session look like for each strategy?",
            showcase,
        ),
    )
}


def run_experiment(name: str, ctx: Context) -> dict[str, object]:
    """Run one experiment and write its tables, figures, summary and manifest."""
    experiment = EXPERIMENTS[name]
    directory = ctx.out_dir / name
    directory.mkdir(parents=True, exist_ok=True)
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    outcome = experiment.run(ctx)
    runtime = time.perf_counter() - clock

    tables = {}
    if outcome.runs is not None:
        tables["runs"] = write_table(outcome.runs, directory, "runs").name
    for table_name, frame in outcome.tables.items():
        tables[table_name] = write_table(frame, directory, table_name).name
    n_runs = len(outcome.runs) if outcome.runs is not None else len(outcome.seeds) * len(outcome.figures)
    seeds = list(outcome.seeds)
    reproduce = (
        f"`{ctx.command}`" if ctx.command else f"`python -m mmsim run {name}`"
    ) + f"\n\nSeeds {seeds[0]} to {seeds[-1]} ({len(seeds)}). Sessions simulated: {n_runs:,}. Runtime: {runtime:.1f} s."
    write_summary(
        directory,
        experiment.title,
        [("Question", experiment.question), *outcome.sections, ("Reproduce", reproduce)],
    )
    manifest = {
        "experiment": name,
        "title": experiment.title,
        "question": experiment.question,
        "command": ctx.command,
        "started_utc": started.isoformat(timespec="seconds"),
        "runtime_seconds": round(runtime, 2),
        "sessions_simulated": n_runs,
        "seeds": {"first": seeds[0], "last": seeds[-1], "count": len(seeds), "list": seeds},
        "config": {
            "flow": ctx.flow,
            "maker": ctx.maker,
            "analysis": ctx.analysis,
            "strategy_defaults": ctx.defaults,
            "experiment": ctx.experiment,
        },
        "environment": environment_info(),
        "outputs": {"tables": tables, "figures": [p.name for p in outcome.figures], "summary": "summary.md"},
        "findings": outcome.findings,
    }
    write_manifest(directory, manifest)
    return manifest
