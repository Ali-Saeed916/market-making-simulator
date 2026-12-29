"""Running many sessions, serially or across processes.

A :class:`Task` is one (flow configuration, strategy parameters, seed) triple plus
free-form labels that become columns of the result table. Each task is simulated
and reduced to its metrics record inside the worker, so only a small dictionary
crosses the process boundary.

Results do not depend on the number of workers: every task carries its own seed and
the output is returned in task order.
"""

from __future__ import annotations

import os
from concurrent.futures import Executor, ProcessPoolExecutor
from dataclasses import dataclass
from functools import partial
from typing import Iterable, Sequence

import pandas as pd

from mmsim._platform import disable_power_throttling
from mmsim.config import AnalysisConfig, FlowConfig, MakerConfig, StrategyParams
from mmsim.metrics import run_metrics
from mmsim.simulator import run_session
from mmsim.strategies import build_strategy, strategy_label

__all__ = ["Task", "default_workers", "make_executor", "run_task", "run_tasks"]


@dataclass(frozen=True, slots=True)
class Task:
    flow: FlowConfig
    params: StrategyParams
    seed: int
    labels: tuple[tuple[str, object], ...] = ()


def run_task(task: Task, maker: MakerConfig, analysis: AnalysisConfig) -> dict[str, object]:
    """Simulate one session and return its labels and metrics as one record."""
    result = run_session(task.flow, build_strategy(task.params, task.flow), task.seed)
    record: dict[str, object] = {"strategy": strategy_label(task.params), "seed": task.seed}
    record.update(task.labels)
    record.update(run_metrics(result, maker, analysis))
    return record


def default_workers() -> int:
    """One worker per logical CPU."""
    return os.cpu_count() or 1


def make_executor(workers: int, *, full_speed: bool = True) -> Executor | None:
    """A process pool, or ``None`` when one worker is asked for (run in-process).

    With ``full_speed`` each worker opts out of Windows background power throttling
    (see :mod:`mmsim._platform`); elsewhere the flag does nothing.
    """
    if workers <= 1:
        if full_speed:
            disable_power_throttling()
        return None
    return ProcessPoolExecutor(
        max_workers=workers, initializer=disable_power_throttling if full_speed else None
    )


def run_tasks(
    tasks: Sequence[Task],
    maker: MakerConfig,
    analysis: AnalysisConfig,
    executor: Executor | None = None,
    chunksize: int | None = None,
) -> pd.DataFrame:
    """Run every task and return one row per task, in task order."""
    work = partial(run_task, maker=maker, analysis=analysis)
    records: Iterable[dict[str, object]]
    if executor is None:
        records = map(work, tasks)
    else:
        if chunksize is None:
            workers = getattr(executor, "_max_workers", 1) or 1
            # Few large chunks waste idle workers at the end; many small ones waste IPC.
            chunksize = max(1, min(32, len(tasks) // (workers * 8) or 1))
        records = executor.map(work, tasks, chunksize=chunksize)
    return pd.DataFrame(list(records))
