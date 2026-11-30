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


class DNFSourceEvidence(TypedDict):
    classifications: pd.DataFrame
    sessions: pd.DataFrame
    classification_count: int
    non_finished_count: int
    retirement_count: int
    session_count: int
    non_finished_pct: float
    retirements_per_session: float


def dnf_source_evidence(
    rows: pd.DataFrame,
    sessions: pd.DataFrame,
    counts: pd.DataFrame,
    session_count: int,
    *,
    year: int,
) -> DNFSourceEvidence:
    """Keep the two different denominators in the existing Cross-Year report."""
    requirements = (
        (rows, {"season_year", "session_id", "session_type", "rider_id", "status"}),
        (sessions, {"season_year", "session_id", "session_type"}),
        (counts, {"season_year", "status", "cnt"}),
    )
    for frame, columns in requirements:
        if not isinstance(frame, pd.DataFrame):
            raise TypeError("DNF source inputs must be DataFrames")
        if not frame.columns.is_unique or not columns.issubset(frame.columns):
            raise ValueError("DNF source inputs must have unique required columns")
    if not isinstance(year, Integral) or isinstance(year, bool):
        raise ValueError("year must be an integer")
    if not isinstance(session_count, Integral) or isinstance(session_count, bool) or session_count < 0:
        raise ValueError("session_count must be a non-negative integer")
    raw = rows[rows["season_year"].eq(year) & rows["session_type"].eq("RAC")].copy()
    race_sessions = sessions[sessions["season_year"].eq(year) & sessions["session_type"].eq("RAC")].copy()
    for frame, columns in ((raw, ["session_id", "rider_id"]), (race_sessions, ["session_id"])):
        if any(not isinstance(value, str) or not value for column in columns for value in frame[column]):
            raise ValueError("DNF source identities must be non-empty strings")
        if frame.duplicated(columns).any():
            raise ValueError("DNF source identities must be unique")
    if len(race_sessions) != session_count or not set(raw["session_id"]).issubset(race_sessions["session_id"]):
        raise ValueError("DNF race-session denominator does not match its source inputs")
    parent = counts[counts["season_year"].eq(year)].copy()
    if any(not isinstance(value, Integral) or isinstance(value, bool) or value < 0 for value in parent["cnt"]):
        raise ValueError("DNF parent counts must be non-negative integers")
    expected = parent.groupby("status", dropna=False)["cnt"].sum()
    actual = raw.groupby("status", dropna=False).size()
    index = expected.index.union(actual.index)
    if not expected.reindex(index, fill_value=0).eq(actual.reindex(index, fill_value=0)).all():
        raise ValueError("DNF classification counts do not match their source inputs")
    raw["outcome"] = raw["status"].map(_STATUS_MAP).fillna("Other")
    raw["non_finished_input"] = raw["outcome"].ne("Finished")
    raw["retirement_input"] = raw["outcome"].isin(["DNF", "DNF Lap 1"])
    race_sessions["has_classification_input"] = race_sessions["session_id"].isin(raw["session_id"])
    total = len(raw)
    non_finished = int(raw["non_finished_input"].sum())
    retirements = int(raw["retirement_input"].sum())
    return {
        "classifications": raw, "sessions": race_sessions,
        "classification_count": total, "non_finished_count": non_finished,
        "retirement_count": retirements, "session_count": int(session_count),
        "non_finished_pct": float(pd.Series([non_finished / total * 100]).round(1).iloc[0]) if total else np.nan,
        "retirements_per_session": float(pd.Series([retirements / session_count]).round(2).iloc[0]) if session_count else np.nan,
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
