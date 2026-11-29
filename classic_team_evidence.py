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
