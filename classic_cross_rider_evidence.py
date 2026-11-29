"""Source inputs for Classic's Cross-Year rider efficiency charts."""

import math
from numbers import Integral
from typing import TypedDict

import numpy as np
import pandas as pd

from archive_analytics import nominal_maximum, points_efficiency


class RiderEfficiencyEvidence(TypedDict):
    source_rows: pd.DataFrame
    classification_inputs: pd.DataFrame
    name_group_rider_ids: list[str]
    points: float
    missing_points: int
    races: int
    sprints: int
    max_points: float
    efficiency_pct: float
    efficiency_available: bool


def top_rider_efficiency_evidence(
    rows: pd.DataFrame, parent: pd.DataFrame,
) -> RiderEfficiencyEvidence:
    """Return evidence for one Top Riders Evolution rider-season group."""
    return _rider_efficiency_evidence(rows, parent, "total_pts", ("RAC", "SPR"))


def career_efficiency_evidence(
    rows: pd.DataFrame, parent: pd.DataFrame,
) -> RiderEfficiencyEvidence:
    """Return evidence for one Rider Career Tracker rider-season group."""
    return _rider_efficiency_evidence(rows, parent, "pts", ("RAC", "SPR", "Q"))


def _rider_efficiency_evidence(
    rows: pd.DataFrame, parent: pd.DataFrame, points_column: str, session_types: tuple[str, ...],
) -> RiderEfficiencyEvidence:
    """Validate a complete SQL-assigned group, without reinterpreting names.

    Both inputs describe exactly one group from the corresponding parent query.
    The query must assign the same opaque rider_season_group_id to each actual
    member using SQL's grouping semantics, and add source_count = COUNT(*) and
    point_count = COUNT of non-NULL RAC/SPR points to the parent aggregate.
    Career membership includes Q rows even though they do not contribute points.
    All source columns are retained; inputs must use the same category scope and
    database snapshot as the parent. The caller selects an actual displayed
    group, not a group reconstructed from a Python-normalized rider name. The
    returned rider IDs cover the full group, including any Q-only members.
    """
    group_id = "rider_season_group_id"
    required = (
        (rows, {group_id, "event_id", "session_id", "rider_id", "season_year",
                "category", "session_type", "points"}),
        (parent, {group_id, "season_year", "rider", points_column,
                  "source_count", "point_count", "races", "sprints"}),
    )
    for frame, columns in required:
        if not isinstance(frame, pd.DataFrame):
            raise TypeError("inputs must be DataFrames")
        if not frame.columns.is_unique or not columns.issubset(frame.columns):
            raise ValueError("inputs must have unique columns and all required columns")
    if len(parent) != 1:
        raise ValueError("parent must contain exactly one SQL group")
    group = parent.iloc[0]
    identity = group[group_id]
    if not isinstance(identity, str) or not identity:
        raise ValueError("SQL group ID must be a non-empty string")
    if rows[group_id].isna().any() or not rows[group_id].eq(identity).all():
        raise ValueError("source rows must belong to the parent SQL group")
    if rows[["event_id", "session_id", "rider_id", "category", "season_year"]].isna().any().any():
        raise ValueError("source identities, category and season cannot be null")
    for column in ("event_id", "session_id", "rider_id", "category"):
        if any(not isinstance(value, str) or not value for value in rows[column]):
            raise ValueError(f"{column} must contain non-empty strings")
    if rows.duplicated(["session_id", "rider_id"]).any():
        raise ValueError("duplicate source classification membership")
    if pd.isna(group["season_year"]) or not rows["season_year"].eq(group["season_year"]).all():
        raise ValueError("source and parent seasons must match")
    if not rows["session_type"].isin(session_types).all():
        raise ValueError("source session types do not match the parent query")
    for field in ("source_count", "point_count", "races", "sprints"):
        value = group[field]
        if not isinstance(value, Integral) or isinstance(value, bool) or value < 0:
            raise ValueError(f"{field} must be a non-negative integer")
    if not len(rows) or len(rows) != group["source_count"]:
        raise ValueError("source membership count does not match SQL COUNT(*)")

    inputs = rows[rows["session_type"].isin(("RAC", "SPR"))].copy()
    points = pd.to_numeric(inputs["points"], errors="raise")
    races = int(inputs["session_type"].eq("RAC").sum())
    sprints = int(inputs["session_type"].eq("SPR").sum())
    if races != group["races"] or sprints != group["sprints"]:
        raise ValueError("source session counts do not match parent SQL counts")
    if points.count() != group["point_count"]:
        raise ValueError("source point count does not match parent SQL count")
    if not np.isfinite(points.dropna().to_numpy(dtype=float)).all():
        raise ValueError("source points must be finite or NULL")
    missing = len(inputs) - int(points.count())
    parent_points = pd.to_numeric(pd.Series([group[points_column]]), errors="raise").iloc[0]
    if missing or not len(inputs):
        if not pd.isna(parent_points):
            raise ValueError("parent points must be NULL for incomplete or absent racing inputs")
    elif pd.isna(parent_points) or not math.isclose(
        math.fsum(points), float(parent_points), rel_tol=1e-12, abs_tol=1e-9,
    ):
        raise ValueError("source points do not match parent SQL points")

    maximum = float(nominal_maximum(group["season_year"], races, sprints))
    numerator = float(parent_points) if pd.notna(parent_points) else np.nan
    efficiency = float(points_efficiency(numerator, maximum))
    return {
        "source_rows": rows.copy(),
        "classification_inputs": inputs,
        "name_group_rider_ids": sorted(set(rows["rider_id"])),
        "points": numerator,
        "missing_points": missing,
        "races": races,
        "sprints": sprints,
        "max_points": maximum,
        "efficiency_pct": efficiency,
        "efficiency_available": bool(np.isfinite(efficiency)),
    }
