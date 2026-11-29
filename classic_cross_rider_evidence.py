"""Source inputs for Classic's rider comparisons and rankings."""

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


class PilotRankingEvidence(TypedDict):
    source_rows: pd.DataFrame
    title_rows: pd.DataFrame
    metric_inputs: dict[str, pd.DataFrame]
    rider_ids: list[str]


def pilot_ranking_evidence(
    rows: pd.DataFrame, titles: pd.DataFrame, parent: pd.DataFrame, qualifying_start: int,
) -> PilotRankingEvidence:
    """Validate one SQL name/nationality group and the ranking's stored titles.

    SQL assigns rider_group_id to the complete all-session membership and to
    the separately name-grouped title inputs. Names and nationalities are not
    regrouped here. Stored is_final/position filters explain the existing title
    count; they do not establish reviewed finality.
    """
    counts = {
        "source_count", "point_count", "race_starts", "sprint_starts",
        "race_wins", "sprint_wins", "race_podiums", "sprint_podiums",
        "qualifying_entries", "race_finishes", "dnfs", "seasons", "championships",
    }
    for frame, required in (
        (rows, {"rider_group_id", "event_id", "session_id", "rider_id", "category",
                "season_year", "session_type", "session_number", "position", "points", "status"}),
        (titles, {"rider_group_id", "season_year", "category", "rider_id", "is_final", "position"}),
        (parent, counts | {"rider_group_id", "first_year", "last_year", "poles",
                           "total_pts", "max_pts", "pts_pct", "win_pct", "podium_pct", "finish_pct"}),
    ):
        if not isinstance(frame, pd.DataFrame):
            raise TypeError("inputs must be DataFrames")
        if not frame.columns.is_unique or not required.issubset(frame.columns):
            raise ValueError("inputs must have unique columns and all required columns")
    if len(parent) != 1:
        raise ValueError("parent must contain exactly one SQL group")
    group = parent.iloc[0]
    identity = group["rider_group_id"]
    if not isinstance(identity, str) or not identity:
        raise ValueError("SQL group ID must be a non-empty string")
    if not isinstance(qualifying_start, Integral) or isinstance(qualifying_start, bool):
        raise ValueError("qualifying start must be an integer")
    for field in counts:
        if not isinstance(group[field], Integral) or isinstance(group[field], bool) or group[field] < 0:
            raise ValueError(f"{field} must be a non-negative integer")
    for frame, keys in (
        (rows, ["session_id", "rider_id"]),
        (titles, ["season_year", "category", "rider_id"]),
    ):
        if frame["rider_group_id"].isna().any() or not frame["rider_group_id"].eq(identity).all():
            raise ValueError("source rows must belong to the parent SQL group")
        if frame[keys + ["category", "season_year"]].isna().any().any():
            raise ValueError("source identities, category and season cannot be null")
        identity_fields = ("event_id", "session_id", "category", "rider_id") if frame is rows else ("category", "rider_id")
        for column in identity_fields:
            if any(not isinstance(value, str) or not value for value in frame[column]):
                raise ValueError(f"{column} must contain non-empty strings")
        if frame.duplicated(keys).any():
            raise ValueError("duplicate source membership")
    if not len(rows) or len(rows) != group["source_count"]:
        raise ValueError("source membership count does not match SQL COUNT(*)")
    if (not titles["is_final"].eq(1).all() or not titles["position"].eq(1).all()
            or len(titles) != group["championships"]):
        raise ValueError("stored title inputs do not match the parent count")

    race = rows["session_type"].eq("RAC")
    sprint = rows["session_type"].eq("SPR")
    racing = race | sprint
    q2 = (rows["session_type"].eq("Q") & rows["session_number"].eq(2)
          & rows["season_year"].ge(qualifying_start))
    masks = {
        "race_starts": race, "sprint_starts": sprint,
        "race_wins": race & rows["position"].eq(1),
        "sprint_wins": sprint & rows["position"].eq(1),
        "race_podiums": race & rows["position"].le(3),
        "sprint_podiums": sprint & rows["position"].le(3),
        "qualifying_entries": q2, "poles": q2 & rows["position"].eq(1),
        "race_finishes": race & rows["status"].eq("INSTND"),
        "dnfs": race & rows["status"].isin(["OUTSTND", "NOTFINISHFIRST"]),
    }
    for field, mask in masks.items():
        expected = int(mask.sum()) if field != "poles" or q2.any() else np.nan
        if not ((pd.isna(expected) and pd.isna(group[field])) or group[field] == expected):
            raise ValueError(f"source {field} does not match the parent")
    for field, expected in (
        ("seasons", rows["season_year"].nunique()),
        ("first_year", rows["season_year"].min()),
        ("last_year", rows["season_year"].max()),
    ):
        if group[field] != expected:
            raise ValueError(f"source {field} does not match the parent")
    points = pd.to_numeric(rows.loc[racing, "points"], errors="raise")
    if int(points.count()) != group["point_count"]:
        raise ValueError("source point count does not match the parent")
    if not np.isfinite(points.dropna().to_numpy(dtype=float)).all():
        raise ValueError("source points must be finite or NULL")
    total = math.fsum(points) if len(points) and points.notna().all() else np.nan
    maximum = float(nominal_maximum(group["first_year"], int(race.sum()), int(sprint.sum())))
    rates = (pd.Series({
        "win_pct": int(masks["race_wins"].sum()),
        "podium_pct": int(masks["race_podiums"].sum()),
        "finish_pct": int(masks["race_finishes"].sum()),
    }) / max(1, int(race.sum())) * 100).round(1)
    for field, expected in (
        ("total_pts", total), ("max_pts", maximum),
        ("pts_pct", float(points_efficiency(total, maximum))),
        *rates.items(),
    ):
        actual = pd.to_numeric(pd.Series([group[field]]), errors="raise").iloc[0]
        if not ((pd.isna(expected) and pd.isna(actual)) or (
            pd.notna(expected) and pd.notna(actual)
            and math.isclose(float(actual), expected, rel_tol=1e-12, abs_tol=1e-9)
        )):
            raise ValueError(f"source {field} does not match the parent")

    source = rows.copy()
    source["points_input"] = racing
    source["first_year_input"] = rows["season_year"].eq(group["first_year"])
    source["race_win_input"] = masks["race_wins"]
    source["race_podium_input"] = masks["race_podiums"]
    source["race_finish_input"] = masks["race_finishes"]
    source["pole_input"] = masks["poles"]
    metric_masks = {
        **masks, "poles": q2, "total_wins": masks["race_wins"] | masks["sprint_wins"],
        "total_pts": racing, "pts_pct": pd.Series(True, index=rows.index),
        "win_pct": race, "podium_pct": race, "finish_pct": race,
    }
    return {
        "source_rows": source,
        "title_rows": titles.copy(),
        "metric_inputs": {field: source.loc[mask].copy() for field, mask in metric_masks.items()},
        "rider_ids": sorted(set(rows["rider_id"]) | set(titles["rider_id"])),
    }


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
