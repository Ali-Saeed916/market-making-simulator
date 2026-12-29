"""Writing tables and run manifests to disk.

Markdown tables are rendered here directly; ``DataFrame.to_markdown`` would pull in
a dependency outside the project's allowed set.
"""

from __future__ import annotations

import dataclasses
import json
import math
import platform
import sys
from pathlib import Path
from typing import Any, Mapping, Sequence

import matplotlib
import numpy as np
import pandas as pd

import mmsim

__all__ = [
    "environment_info",
    "format_number",
    "markdown_table",
    "to_jsonable",
    "write_manifest",
    "write_summary",
    "write_table",
]


def format_number(value: Any) -> str:
    """Compact, human-readable rendering of one table cell."""
    if value is None:
        return "–"
    if isinstance(value, (bool, np.bool_)):
        return "yes" if value else "no"
    if isinstance(value, (int, np.integer)):
        return f"{int(value):,}"
    if isinstance(value, (float, np.floating)):
        x = float(value)
        if math.isnan(x):
            return "–"
        if math.isinf(x):
            return "∞" if x > 0 else "−∞"
        if x == 0:
            return "0"
        magnitude = abs(x)
        if x.is_integer() and magnitude < 1e6:
            return f"{int(x):,}"
        if magnitude >= 1000:
            return f"{x:,.0f}"
        return f"{x:.3g}"  # three significant figures
    return str(value)


def markdown_table(frame: pd.DataFrame, columns: Mapping[str, str] | None = None) -> str:
    """Render a DataFrame as a GitHub-flavoured Markdown table.

    ``columns`` selects and renames columns; by default every column is shown.
    Numeric columns are right-aligned.
    """
    if columns is None:
        columns = {c: str(c) for c in frame.columns}
    header = "| " + " | ".join(columns.values()) + " |"
    align = []
    for name in columns:
        numeric = pd.api.types.is_numeric_dtype(frame[name]) and not pd.api.types.is_bool_dtype(frame[name])
        align.append("---:" if numeric else ":---")
    lines = [header, "| " + " | ".join(align) + " |"]
    for row in frame[list(columns)].itertuples(index=False, name=None):
        lines.append("| " + " | ".join(format_number(v) for v in row) + " |")
    return "\n".join(lines)


def write_table(frame: pd.DataFrame, directory: Path, name: str) -> Path:
    """Write ``frame`` as ``<name>.csv`` at full precision. Returns the path."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{name}.csv"
    frame.to_csv(path, index=False, float_format="%.10g")
    return path


def write_summary(directory: Path, title: str, sections: Sequence[tuple[str, str]]) -> Path:
    """Write ``summary.md``: a title and ``(heading, body)`` sections."""
    directory.mkdir(parents=True, exist_ok=True)
    parts = [f"# {title}", ""]
    for heading, body in sections:
        parts += [f"## {heading}", "", body.strip(), ""]
    path = directory / "summary.md"
    path.write_text("\n".join(parts), encoding="utf-8")
    return path


def to_jsonable(value: Any) -> Any:
    """Convert configs, numpy scalars and non-finite floats to plain JSON values."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: to_jsonable(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, Mapping):
        return {str(k): to_jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set, range)):
        return [to_jsonable(v) for v in value]
    if isinstance(value, np.ndarray):
        return [to_jsonable(v) for v in value.tolist()]
    if isinstance(value, (np.bool_, bool)):
        return bool(value)
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, (float, np.floating)):
        x = float(value)
        return x if math.isfinite(x) else None
    if isinstance(value, Path):
        return value.as_posix()
    return value


def environment_info() -> dict[str, str]:
    """Versions of everything a result depends on."""
    return {
        "mmsim": mmsim.__version__,
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "matplotlib": matplotlib.__version__,
        "platform": platform.platform(),
    }


def write_manifest(directory: Path, payload: Mapping[str, Any]) -> Path:
    """Write ``manifest.json``: what was run, with which seeds and settings."""
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "manifest.json"
    path.write_text(json.dumps(to_jsonable(payload), indent=2), encoding="utf-8")
    return path
