"""Tests of the runner, the report writer, the experiment suite and the CLI.

The suite is exercised end to end at toy size: tiny grids, a handful of seeds and
short sessions. These tests establish that every experiment runs, writes what it
says it writes and is reproducible; they say nothing about the results themselves.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from mmsim._platform import disable_power_throttling
from mmsim.cli import build_context_settings, main
from mmsim.config import (
    AdaptiveASParams,
    AnalysisConfig,
    ExperimentConfig,
    FixedSpreadParams,
    FlowConfig,
    MakerConfig,
    StrategyDefaults,
)
from mmsim.experiments import EXPERIMENTS, _breakeven
from mmsim.report import format_number, markdown_table, to_jsonable
from mmsim.runner import Task, make_executor, run_tasks

SEEDS = 4
QUICK_ARGS = ["--quick", "--seeds", str(SEEDS), "--steps", "1500", "--workers", "1"]


@pytest.fixture(scope="module")
def suite(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("outputs")
    assert main(["run", "all", "--out", str(out), *QUICK_ARGS]) == 0
    return out


# ----------------------------------------------------------------------------- CLI


def test_list_names_every_experiment(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["list"]) == 0
    listed = capsys.readouterr().out
    for name in (*EXPERIMENTS, "all"):
        assert name in listed


def test_unknown_experiment_is_rejected() -> None:
    with pytest.raises(SystemExit):
        main(["run", "no_such_experiment"])


def test_command_line_overrides() -> None:
    flow, analysis, experiment = build_context_settings(quick=False, seeds=None, base_seed=None, steps=None)
    assert (flow, analysis, experiment) == (FlowConfig(), AnalysisConfig(), ExperimentConfig())
    assert experiment.n_seeds >= 200  # the default sweep meets the 200-seed requirement
    flow, _, experiment = build_context_settings(quick=True, seeds=17, base_seed=500, steps=1234)
    assert flow.n_steps == 1234
    assert experiment.seeds == tuple(range(500, 517))


# ------------------------------------------------------------------- the whole suite


def test_every_experiment_writes_its_outputs(suite: Path) -> None:
    for name in EXPERIMENTS:
        directory = suite / name
        manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["experiment"] == name
        assert manifest["sessions_simulated"] > 0
        assert (directory / "summary.md").read_text(encoding="utf-8").startswith("# ")
        assert manifest["outputs"]["figures"], name
        for figure in manifest["outputs"]["figures"]:
            assert (directory / figure).stat().st_size > 5_000
        for table in manifest["outputs"]["tables"].values():
            assert len(pd.read_csv(directory / table)) > 0
        for key in ("flow", "maker", "analysis", "strategy_defaults", "experiment"):
            assert key in manifest["config"]
        assert {"python", "numpy", "pandas", "matplotlib", "mmsim"} <= set(manifest["environment"])
    top = json.loads((suite / "manifest.json").read_text(encoding="utf-8"))
    assert set(top["experiments"]) == set(EXPERIMENTS)


def test_seeds_are_recorded_and_match_the_runs(suite: Path) -> None:
    for name in ("spread_sweep", "gamma_frontier", "informed_sweep", "estimation_cost", "comparison"):
        manifest = json.loads((suite / name / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["seeds"]["list"] == list(range(SEEDS))
        runs = pd.read_csv(suite / name / "runs.csv")
        assert sorted(runs.seed.unique()) == list(range(SEEDS))
        assert runs.pnl_recon_error.abs().max() < 1e-6  # decomposition reconciles on every run
    jump = json.loads((suite / "jump_stress" / "manifest.json").read_text(encoding="utf-8"))
    assert jump["seeds"]["count"] == SEEDS  # quick mode uses a multiple of one
    calibration = json.loads((suite / "calibrate" / "manifest.json").read_text(encoding="utf-8"))
    assert calibration["seeds"]["first"] >= 1_000_000  # disjoint from the reporting seeds
    assert 0.02 < calibration["findings"]["k"] < 5.0


def test_experiment_tables_have_the_expected_shape(suite: Path) -> None:
    sweep = pd.read_csv(suite / "spread_sweep" / "summary.csv")
    assert sweep.half_spread.tolist() == [0.5, 2.0, 6.0]
    assert {"pnl_mean", "pnl_mean_lo", "pnl_std", "sharpe", "pnl_p5", "markout_100_informed"} <= set(sweep)
    assert sweep.volume_passive.is_monotonic_decreasing  # wider quotes are hit less

    frontier = pd.read_csv(suite / "gamma_frontier" / "summary.csv")
    assert set(frontier.strategy) == {"InventorySkew", "AvellanedaStoikov", "AdaptiveAS (oracle)", "FixedSpread"}

    informed = pd.read_csv(suite / "informed_sweep" / "summary_by_strategy.csv")
    assert set(informed.model) == {"always trades", "trades only at a profit"}
    assert len(informed) == 2 * 4 * 2  # models x strategies x phi values
    breakeven = pd.read_csv(suite / "informed_sweep" / "breakeven.csv")
    assert len(breakeven) == 2 * 2 and breakeven.eval_seeds.eq(SEEDS // 2).all()
    share = pd.read_csv(suite / "informed_sweep" / "realised_informed_share.csv")
    always = share[share.model == "always trades"].set_index("phi").informed_share_of_orders
    assert always[0.0] == 0.0 and always[0.6] == pytest.approx(0.6, abs=0.08)

    jump = pd.read_csv(suite / "jump_stress" / "summary.csv")
    assert set(jump.regime) == {"no jump", "jump"}
    mechanism = pd.read_csv(suite / "jump_stress" / "mechanism.csv")
    assert mechanism.sessions_with_jump.eq(SEEDS).all()

    results = pd.read_csv(suite / "comparison" / "results_table.csv")
    assert list(results.columns) == [
        "Metric",
        "FixedSpread",
        "InventorySkew",
        "AvellanedaStoikov",
        "AdaptiveAS (oracle)",
        "AdaptiveAS (online)",
    ]
    assert len(results) > 40
    markouts = pd.read_csv(suite / "comparison" / "markouts.csv")
    assert set(markouts.horizon) == {0, 1, 10, 100, 1000, math.inf}


def test_rerunning_an_experiment_reproduces_it_exactly(suite: Path, tmp_path: Path) -> None:
    assert main(["run", "spread_sweep", "--out", str(tmp_path), *QUICK_ARGS]) == 0
    first = (suite / "spread_sweep" / "runs.csv").read_bytes()
    second = (tmp_path / "spread_sweep" / "runs.csv").read_bytes()
    assert first == second
    assert not (tmp_path / "manifest.json").exists()  # only 'all' writes the top-level manifest


# --------------------------------------------------------------------------- runner


def _small_tasks() -> list[Task]:
    flow = FlowConfig(n_steps=800, burn_in_steps=200)
    return [
        Task(flow, params, seed, (("label", label),))
        for label, params in (("fixed", FixedSpreadParams(1.0)), ("adaptive", AdaptiveASParams(online=True)))
        for seed in range(3)
    ]


def test_parallel_and_serial_runs_are_identical() -> None:
    tasks = _small_tasks()
    serial = run_tasks(tasks, MakerConfig(), AnalysisConfig())
    executor = make_executor(2)
    assert executor is not None
    try:
        parallel = run_tasks(tasks, MakerConfig(), AnalysisConfig(), executor, chunksize=1)
    finally:
        executor.shutdown()
    pd.testing.assert_frame_equal(serial, parallel)
    assert serial.label.tolist() == ["fixed"] * 3 + ["adaptive"] * 3  # task order is kept
    assert serial.strategy.tolist() == ["FixedSpread"] * 3 + ["AdaptiveAS (online)"] * 3


def test_make_executor_and_power_throttling_helper() -> None:
    assert make_executor(1) is None
    assert make_executor(0, full_speed=False) is None
    assert isinstance(disable_power_throttling(), bool)  # never raises, on any platform


# --------------------------------------------------------------------------- report


def test_format_number() -> None:
    cases = {
        None: "–",
        True: "yes",
        3: "3",
        12345: "12,345",
        200.0: "200",
        1234.56: "1,235",
        123.456: "123",
        12.346: "12.3",
        1.5: "1.5",
        0.1234: "0.123",
        0.00012: "0.00012",
        1e-5: "1e-05",
        math.nan: "–",
        math.inf: "∞",
        "text": "text",
    }
    for value, expected in cases.items():
        assert format_number(value) == expected, value
    assert format_number(np.float64(-12.5)) == "-12.5"
    assert format_number(np.int64(7)) == "7"


def test_markdown_table() -> None:
    frame = pd.DataFrame({"name": ["a", "b"], "value": [1.5, math.nan], "hidden": [1, 2]})
    lines = markdown_table(frame, {"name": "Name", "value": "Value"}).splitlines()
    assert lines == ["| Name | Value |", "| :--- | ---: |", "| a | 1.5 |", "| b | – |"]
    assert markdown_table(frame).splitlines()[0] == "| name | value | hidden |"


def test_to_jsonable() -> None:
    payload = {
        "config": FixedSpreadParams(half_spread=1.5),
        "array": np.array([1.0, math.nan]),
        "numbers": (np.int64(3), np.float64(2.5), math.inf),
        "flag": np.bool_(True),
        "path": Path("a") / "b",
    }
    converted = to_jsonable(payload)
    assert converted == {
        "config": {"half_spread": 1.5, "quote_size": 2},
        "array": [1.0, None],
        "numbers": [3, 2.5, None],
        "flag": True,
        "path": "a/b",
    }
    json.dumps(converted)  # strictly valid JSON, no NaN or Infinity


# ---------------------------------------------------------------- analysis helpers


def test_breakeven_selects_and_evaluates_on_disjoint_seeds() -> None:
    rows = []
    for seed in range(40):
        even = seed % 2 == 0
        # Half-spread 1 looks best on the selection (even) seeds only; 2 is uniformly fine.
        rows.append({"model": "m", "phi": 0.5, "half_spread": 1.0, "seed": seed, "pnl": 100.0 if even else -50.0})
        rows.append({"model": "m", "phi": 0.5, "half_spread": 2.0, "seed": seed, "pnl": 30.0 + (seed % 3)})
    table = _breakeven(pd.DataFrame(rows), AnalysisConfig())
    (row,) = table.itertuples()
    assert row.best_half_spread == 1.0  # chosen where it looked best ...
    assert row.selection_mean == 100.0
    assert row.eval_mean == -50.0  # ... and reported where the choice was not made
    assert row.eval_seeds == 20 and not row.profitable


def test_strategy_defaults_builders() -> None:
    defaults = StrategyDefaults()
    assert defaults.fixed_spread().half_spread == defaults.half_spread
    assert defaults.fixed_spread(5.0).half_spread == 5.0
    assert defaults.inventory_skew().half_spread == defaults.half_spread
    assert defaults.inventory_skew(0.5).gamma == 0.5
    stoikov = defaults.avellaneda_stoikov()
    assert (stoikov.gamma, stoikov.sigma, stoikov.k) == (defaults.gamma, defaults.sigma, defaults.k)
    assert defaults.sigma == FlowConfig().sigma  # the oracle sigma is the generating sigma
    online = defaults.adaptive(online=True, sigma=0.6)
    assert online.online and online.sigma == 0.6 and online.k == defaults.k
    assert online.inventory_limit == MakerConfig().inventory_limit
    with pytest.raises(ValueError):
        ExperimentConfig(n_seeds=1)
