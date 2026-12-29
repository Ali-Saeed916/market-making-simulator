"""Command-line entry point.

    python -m mmsim list
    python -m mmsim run informed_sweep --out outputs
    python -m mmsim run all --out outputs --seeds 200 --workers 8
    python -m mmsim run all --out outputs_quick --quick
"""

from __future__ import annotations

import argparse
import shlex
import sys
import time
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Sequence

from mmsim.config import AnalysisConfig, ExperimentConfig, FlowConfig, MakerConfig, StrategyDefaults
from mmsim.experiments import EXPERIMENTS, Context, run_experiment
from mmsim.report import environment_info, write_manifest
from mmsim.runner import default_workers, make_executor

__all__ = ["build_context_settings", "main"]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m mmsim", description="Market-making simulator: run a named experiment."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="list the available experiments")
    run = commands.add_parser("run", help="run an experiment and write figures and tables")
    run.add_argument("experiment", choices=[*EXPERIMENTS, "all"], help="experiment name, or 'all'")
    run.add_argument("--out", type=Path, default=Path("outputs"), help="output directory (default: outputs)")
    run.add_argument("--seeds", type=int, default=None, help="seeds per configuration (default: 200)")
    run.add_argument("--base-seed", type=int, default=None, help="first seed (default: 0)")
    run.add_argument("--workers", type=int, default=None, help="worker processes (default: one per CPU)")
    run.add_argument("--steps", type=int, default=None, help="steps per session (default: 10000)")
    run.add_argument(
        "--quick",
        action="store_true",
        help="small grids, few seeds and short sessions: a smoke test, not a result",
    )
    run.add_argument(
        "--allow-throttling",
        action="store_true",
        help="do not opt worker processes out of Windows background power throttling",
    )
    return parser


def build_context_settings(
    *, quick: bool, seeds: int | None, base_seed: int | None, steps: int | None
) -> tuple[FlowConfig, AnalysisConfig, ExperimentConfig]:
    """Flow, analysis and experiment settings for a run, after command-line overrides."""
    flow = FlowConfig()
    analysis = AnalysisConfig()
    experiment = ExperimentConfig()
    if quick:
        flow = replace(flow, n_steps=2_500, burn_in_steps=300)
        analysis = replace(analysis, n_bootstrap=200)
        experiment = replace(
            experiment,
            n_seeds=8,
            half_spread_grid=(0.5, 2.0, 6.0),
            gamma_grid=(0.0, 1e-3),
            frontier_half_spreads=(2.0, 4.0),
            phi_grid=(0.0, 0.6),
            phi_half_spread_grid=(1.0, 3.0),
            jump_seed_multiple=1,
            trace_seeds=1,
            showcase_window=(1_000, 1_400),
            calibration_sessions=3,
        )
    if steps is not None:
        flow = replace(flow, n_steps=steps)
    if seeds is not None:
        experiment = replace(experiment, n_seeds=seeds)
    if base_seed is not None:
        experiment = replace(experiment, base_seed=base_seed)
    return flow, analysis, experiment


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    args = _parser().parse_args(arguments)
    if args.command == "list":
        width = max(len(name) for name in EXPERIMENTS)
        for name, experiment in EXPERIMENTS.items():
            print(f"{name:<{width}}  {experiment.title}")
        print(f"{'all':<{width}}  every experiment above, in that order")
        return 0

    flow, analysis, experiment = build_context_settings(
        quick=args.quick, seeds=args.seeds, base_seed=args.base_seed, steps=args.steps
    )
    workers = args.workers if args.workers is not None else default_workers()
    names = list(EXPERIMENTS) if args.experiment == "all" else [args.experiment]
    command = "python -m mmsim " + " ".join(shlex.quote(a) for a in arguments)
    executor = make_executor(workers, full_speed=not args.allow_throttling)
    context = Context(
        out_dir=args.out,
        flow=flow,
        maker=MakerConfig(),
        analysis=analysis,
        defaults=StrategyDefaults(),
        experiment=experiment,
        executor=executor,
        command=command,
    )
    started = datetime.now(timezone.utc)
    clock = time.perf_counter()
    manifests = []
    try:
        for name in names:
            print(f"[{name}] running ...", flush=True)
            manifest = run_experiment(name, context)
            manifests.append(manifest)
            print(
                f"[{name}] {manifest['sessions_simulated']:,} sessions in "
                f"{manifest['runtime_seconds']:.1f} s -> {args.out / name}",
                flush=True,
            )
    finally:
        if executor is not None:
            executor.shutdown()
    total = time.perf_counter() - clock
    if len(names) > 1:
        write_manifest(
            args.out,
            {
                "command": command,
                "started_utc": started.isoformat(timespec="seconds"),
                "runtime_seconds": round(total, 2),
                "workers": workers,
                "sessions_simulated": sum(int(m["sessions_simulated"]) for m in manifests),
                "seeds": {"first": experiment.base_seed, "count_per_configuration": experiment.n_seeds},
                "experiments": {
                    m["experiment"]: {
                        "runtime_seconds": m["runtime_seconds"],
                        "sessions_simulated": m["sessions_simulated"],
                        "findings": m["findings"],
                    }
                    for m in manifests
                },
                "environment": environment_info(),
            },
        )
        print(f"all done: {sum(int(m['sessions_simulated']) for m in manifests):,} sessions in {total:.1f} s")
    return 0
