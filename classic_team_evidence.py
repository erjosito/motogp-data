"""Classic team positive rider-points evidence with SQL-assigned membership."""

import math
from numbers import Integral, Number
from typing import TypedDict

import numpy as np
import pandas as pd


class TeamContributors(TypedDict):
    records: pd.DataFrame
    rider_groups: pd.DataFrame
    rider_ids: list[str]
    team_total_points: float


class TeamProgressionContributors(TypedDict):
    records: pd.DataFrame
    source_groups: pd.DataFrame
    rider_ids: list[str]
    cumulative_points: float


def team_progression_contributors(
    rows: pd.DataFrame, groups: pd.DataFrame, point: pd.DataFrame, *, event_order: list,
) -> TeamProgressionContributors:
    """Validate complete positive-point SQL groups for one displayed GP prefix."""
    group_id = "team_progression_group_id"
    for frame, required in (
        (rows, {group_id, "event_id", "season_year", "category", "session_id",
                "session_type", "rider_id", "points"}),
        (groups, {group_id, "season_year", "short_name", "date_end", "Team", "pts", "source_count"}),
        (point, {"short_name", "Team", "cum"}),
    ):
        if not isinstance(frame, pd.DataFrame):
            raise TypeError("inputs must be DataFrames")
        if not frame.columns.is_unique or not required.issubset(frame.columns):
            raise ValueError("inputs must have unique columns and all required columns")
    if len(point) != 1 or groups.empty:
        raise ValueError("one displayed point and its complete SQL prefix are required")
    selected = point.iloc[0]
    if any(not isinstance(selected[column], str) or not selected[column] for column in ("short_name", "Team")):
        raise ValueError("point must identify a non-null GP/team group")
    order = {gp: index for index, gp in enumerate(event_order)}
    if selected["short_name"] not in order:
        raise ValueError("point GP is not in the displayed event order")
    if (not groups["Team"].eq(selected["Team"]).all()
            or not groups["short_name"].isin(order).all()
            or groups["short_name"].map(order).gt(order[selected["short_name"]]).any()):
        raise ValueError("source SQL groups do not match the selected team/GP prefix")
    for frame in (rows, groups):
        if any(not isinstance(value, str) or not value for value in frame[group_id]):
            raise ValueError("SQL group IDs must be non-empty strings")
    if groups[group_id].duplicated().any() or rows.duplicated(["session_id", "rider_id"]).any():
        raise ValueError("duplicate source membership")
    if rows[["event_id", "season_year", "category", "session_id", "rider_id"]].isna().any().any():
        raise ValueError("source physical identities cannot be null")
    for column in ("event_id", "session_id", "rider_id", "category"):
        if any(not isinstance(value, str) or not value for value in rows[column]):
            raise ValueError("source physical identities must be non-empty strings")
    if (groups["season_year"].isna().any() or groups["season_year"].nunique() != 1
            or not rows["season_year"].eq(groups["season_year"].iloc[0]).all()):
        raise ValueError("source and SQL groups must match one selected season")
    if not rows["session_type"].isin(["RAC", "SPR"]).all():
        raise ValueError("source membership must be RAC/SPR")
    if set(rows[group_id]) != set(groups[group_id]):
        raise ValueError("source and parent SQL group memberships do not match")
    for _, group in groups.iterrows():
        count = group["source_count"]
        if not isinstance(count, Integral) or isinstance(count, bool) or count <= 0:
            raise ValueError("source_count must be a positive integer")
        members = rows.loc[rows[group_id].eq(group[group_id]), "points"]
        for value in (*members, group["pts"]):
            if (not isinstance(value, Number) or isinstance(value, (bool, np.bool_))
                    or not math.isfinite(value) or value <= 0):
                raise ValueError("source points must be finite positive numbers")
        if len(members) != count:
            raise ValueError("source count does not match SQL COUNT(*)")
        if not math.isclose(math.fsum(members), float(group["pts"]), rel_tol=1e-12, abs_tol=1e-9):
            raise ValueError("source points do not match the SQL group total")
    prefix = groups.groupby(["short_name", "Team"])["pts"].sum().reset_index()
    prefix["eo"] = prefix["short_name"].map(order)
    prefix = prefix.sort_values("eo")
    prefix["cum"] = prefix.groupby("Team")["pts"].cumsum()
    last = prefix[prefix["short_name"].eq(selected["short_name"])]
    if len(last) != 1 or not math.isclose(
        float(last["cum"].iloc[0]), float(selected["cum"]), rel_tol=1e-12, abs_tol=1e-9,
    ):
        raise ValueError("complete source prefix does not match the displayed cumulative points")
    return {
        "records": rows.copy(),
        "source_groups": groups.copy(),
        "rider_ids": sorted(set(rows["rider_id"])),
        "cumulative_points": float(last["cum"].iloc[0]),
    }


def team_contributors(
    rows: pd.DataFrame, parent_groups: pd.DataFrame, *, team_bucket_id: str
) -> TeamContributors:
    """Validate the full positive-point RAC/SPR scope, then select one bucket.

    SQL owns joint team/rider equivalence, including collation and raw spelling
    variants. Bucket IDs identify exact returned Team labels, not SQL equality.
    NULL Team groups must be supplied but are excluded by the parent pandas
    aggregation. This is classified rider points, not official team scoring.
    """
    group_id = "team_rider_group_id"
    raw_columns = {
        group_id, "event_id", "season_year", "category", "session_id",
        "session_type", "rider_id", "rider", "points",
    }
    parent_columns = {
        group_id, "team_bucket_id", "Team", "Rider", "Points", "source_count",
    }
    for frame, required in ((rows, raw_columns), (parent_groups, parent_columns)):
        if not isinstance(frame, pd.DataFrame):
            raise TypeError("rows and parent_groups must be DataFrames")
        if not frame.columns.is_unique or not required.issubset(frame.columns):
            raise ValueError("input must have unique columns and all required columns")
    if not isinstance(team_bucket_id, str) or not team_bucket_id:
        raise ValueError("team_bucket_id must be a non-empty string")
    parents = parent_groups.reset_index(drop=True).copy()
    for frame in (rows, parents):
        if any(not isinstance(value, str) or not value for value in frame[group_id]):
            raise ValueError("SQL group IDs must be non-empty strings")
    if parents[group_id].duplicated().any():
        raise ValueError("parent SQL group IDs must be unique")
    for column in ("Team", "Rider"):
        if any(not pd.isna(value) and not isinstance(value, str)
               for value in parents[column]):
            raise ValueError("parent Team and Rider labels must be strings or null")
    if parents.duplicated(["Team", "Rider"]).any():
        raise ValueError("duplicate parent team/rider labels")

    null_team = parents["Team"].isna()
    if not parents.loc[null_team, "team_bucket_id"].isna().all():
        raise ValueError("NULL Team groups must have NULL team_bucket_id")
    if any(not isinstance(value, str) or not value
           for value in parents.loc[~null_team, "team_bucket_id"]):
        raise ValueError("non-null Team bucket IDs must be non-empty strings")
    buckets = parents.loc[~null_team, ["team_bucket_id", "Team"]].drop_duplicates()
    if buckets["team_bucket_id"].duplicated().any() or buckets["Team"].duplicated().any():
        raise ValueError("team bucket IDs must map one-to-one to exact parent labels")
    if rows[["session_id", "rider_id"]].isna().any().any():
        raise ValueError("source identities cannot be null")
    if rows.duplicated(["session_id", "rider_id"]).any():
        raise ValueError("duplicate source classification membership")
    if any(not isinstance(value, str) or not value for value in rows["rider_id"]):
        raise ValueError("source rider IDs must be non-empty strings")
    if rows["season_year"].isna().any() or rows["season_year"].nunique() != 1:
        raise ValueError("source rows must belong to one non-null selected season")
    if not rows["session_type"].isin(["RAC", "SPR"]).all():
        raise ValueError("source rows must contain only RAC or SPR")
    if set(rows[group_id]) != set(parents[group_id]):
        raise ValueError("source and parent SQL groups do not match")
    if any(not isinstance(value, Integral) or isinstance(value, bool) or value <= 0
           for value in parents["source_count"]):
        raise ValueError("source_count must contain positive integers")

    for values in (rows["points"], parents["Points"]):
        for value in values:
            if not isinstance(value, Number) or isinstance(value, (bool, np.bool_)):
                raise ValueError("points must be finite positive numeric values")
            try:
                valid = math.isfinite(value) and value > 0
            except (TypeError, ValueError, OverflowError):
                valid = False
            if not valid:
                raise ValueError("points must be finite positive numeric values")
    source_points = pd.to_numeric(rows["points"], errors="raise")
    parents["Points"] = pd.to_numeric(parents["Points"], errors="raise")
    for _, group in parents.iterrows():
        member_points = source_points.loc[rows[group_id].eq(group[group_id])]
        if len(member_points) != group["source_count"]:
            raise ValueError("source membership count does not match SQL COUNT(*)")
        if not math.isclose(
            math.fsum(member_points), float(group["Points"]),
            rel_tol=1e-12, abs_tol=1e-9,
        ):
            raise ValueError("source points do not match parent SQL group points")

    selected = parents.loc[~null_team & parents["team_bucket_id"].eq(team_bucket_id)].copy()
    if selected.empty:
        raise ValueError("team bucket is not present in the parent result")
    records = rows.loc[rows[group_id].isin(selected[group_id])].copy()
    selected["rider_ids"] = [
        sorted(set(records.loc[records[group_id].eq(value), "rider_id"]))
        for value in selected[group_id]
    ]
    # Match the chart's groupby sum, including its floating-point summation.
    total = selected.groupby("Team")["Points"].sum().iloc[0]
    return {
        "records": records,
        "rider_groups": selected,
        "rider_ids": sorted(set(records["rider_id"])),
        "team_total_points": float(total),
    }
