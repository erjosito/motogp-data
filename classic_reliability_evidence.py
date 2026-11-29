"""Contributing classification rows for Classic's reliability metrics."""

from collections.abc import Sequence
from numbers import Integral
from typing import TypedDict

import numpy as np
import pandas as pd


class ReliabilityContributors(TypedDict):
    records: pd.DataFrame
    race_count: int
    finished_count: int
    finish_pct: float
    chart_count: int
    chart_dnf_count: int
    summary_eligible: bool
    chart_eligible: bool
    name_group_rider_ids: list[str]


_STATUS_MAP = {
    "INSTND": "Finished",
    "OUTSTND": "DNF",
    "NOTFINISHFIRST": "DNF Lap 1",
    "NOTSTARTED": "DNS",
}


def reliability_contributors(
    rows: pd.DataFrame,
    *,
    seasons: Sequence[int],
    rider: str,
    outcome: str | None,
) -> ReliabilityContributors:
    """Match the current display-name group and preserve the original records."""
    required = {
        "event_id", "season_year", "category", "session_id", "session_type",
        "rider_id", "rider", "status",
    }
    if not isinstance(rows, pd.DataFrame):
        raise TypeError("rows must be a DataFrame")
    if not rows.columns.is_unique or not required.issubset(rows.columns):
        raise ValueError("rows must have unique columns and all required columns")
    if not isinstance(seasons, Sequence) or isinstance(seasons, (str, bytes)):
        raise TypeError("seasons must be a sequence of integers")
    if any(not isinstance(year, Integral) or isinstance(year, bool) for year in seasons):
        raise ValueError("seasons must contain integers")
    if not isinstance(rider, str) or not rider:
        raise ValueError("rider must be a non-empty display name")
    if outcome is not None and (not isinstance(outcome, str)
                                or outcome not in (*_STATUS_MAP.values(), "Other")):
        raise ValueError("outcome must be a supported reliability outcome or None")

    group = rows[
        rows["season_year"].isin(seasons) & rows["session_type"].eq("RAC")
        & rows["rider"].eq(rider)
    ]
    if any(not isinstance(value, str) or not value for value in group["rider_id"]):
        raise ValueError("selected name group must have non-empty string rider IDs")
    outcomes = group["status"].map(_STATUS_MAP).fillna("Other")
    race_count = len(group)
    finished_count = int(outcomes.eq("Finished").sum())
    finish_pct = (
        float((pd.Series([finished_count]) / race_count * 100).round(1).iloc[0])
        if race_count else np.nan
    )
    chart_count = int(outcomes.ne("Other").sum())
    chart_dnf_count = int(outcomes.isin(["DNF", "DNF Lap 1", "DNS"]).sum())
    return {
        "records": (group if outcome is None else group[outcomes.eq(outcome)]).copy(),
        "race_count": race_count,
        "finished_count": finished_count,
        "finish_pct": finish_pct,
        "chart_count": chart_count,
        "chart_dnf_count": chart_dnf_count,
        "summary_eligible": race_count >= 3,
        "chart_eligible": chart_count >= 3,
        "name_group_rider_ids": sorted(set(group["rider_id"])),
    }
