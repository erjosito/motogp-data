"""Contributing rows for Classic's qualifying-proxy grid metrics."""

from collections.abc import Sequence
from numbers import Integral
from typing import TypedDict

import numpy as np
import pandas as pd


class GridContributors(TypedDict):
    starters: pd.DataFrame
    in_top: pd.DataFrame
    total: int
    in_top_count: int
    pct: float


def grid_contributors(
    proxy_rows: pd.DataFrame,
    *,
    seasons: Sequence[int],
    race_types: Sequence[str],
    max_grid: int,
    max_finish: int,
) -> GridContributors:
    """Apply the Classic grid filters to a complete, validated qualifying proxy."""
    required = {
        "event_id", "season_year", "category", "session_id", "session_type",
        "rider_id", "status", "grid_pos", "finish_pos",
    }
    if not isinstance(proxy_rows, pd.DataFrame):
        raise TypeError("proxy_rows must be a DataFrame")
    if not proxy_rows.columns.is_unique or not required.issubset(proxy_rows.columns):
        raise ValueError("proxy_rows must have unique columns and all required columns")
    if not isinstance(seasons, Sequence) or isinstance(seasons, (str, bytes)):
        raise TypeError("seasons must be a sequence of integers")
    if any(not isinstance(year, Integral) or isinstance(year, bool) for year in seasons):
        raise ValueError("seasons must contain integers")
    if not isinstance(race_types, Sequence) or isinstance(race_types, (str, bytes)):
        raise TypeError("race_types must be a sequence of RAC or SPR")
    if any(not isinstance(race_type, str) or race_type not in ("RAC", "SPR")
           for race_type in race_types):
        raise ValueError("race_types must contain only RAC or SPR")
    for name, value in (("max_grid", max_grid), ("max_finish", max_finish)):
        if not isinstance(value, Integral) or isinstance(value, bool) or value <= 0:
            raise ValueError(f"{name} must be a positive integer")

    selected = proxy_rows[
        proxy_rows["season_year"].isin(seasons) & proxy_rows["session_type"].isin(race_types)
    ]
    starters = selected[selected["grid_pos"] <= max_grid].copy()
    in_top = starters[starters["finish_pos"] <= max_finish].copy()
    total, in_top_count = len(starters), len(in_top)
    pct = round(in_top_count / total * 100, 1) if total else np.nan
    return {
        "starters": starters, "in_top": in_top, "total": total,
        "in_top_count": in_top_count, "pct": pct,
    }
