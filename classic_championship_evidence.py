"""Complete SQL championship point groups and their exact classifications."""

import math
from numbers import Integral, Number
from typing import TypedDict

import pandas as pd


class ChampionshipContributors(TypedDict):
    records: pd.DataFrame
    rider_points: pd.DataFrame
    rider_ids: list[str]


def championship_contributors(
    rows: pd.DataFrame, parent_groups: pd.DataFrame
) -> ChampionshipContributors:
    """Validate caller-scoped complete GP groups before exposing RAC/SPR rows.

    SQL assigns membership using the parent's event/date/name/UUID grouping.
    The caller selects a GP prefix and either one exact pandas rider-name
    bucket or all named riders used in the position comparison.
    """
    group_id = "championship_input_group_id"
    raw_columns = {
        group_id, "event_id", "season_year", "category", "session_id",
        "session_type", "rider_id", "rider", "points",
    }
    parent_columns = {group_id, "short_name", "date_end", "rider", "rider_id", "race_pts", "source_count"}
    for frame, required in ((rows, raw_columns), (parent_groups, parent_columns)):
        if not isinstance(frame, pd.DataFrame):
            raise TypeError("rows and parent_groups must be DataFrames")
        if not frame.columns.is_unique or not required.issubset(frame.columns):
            raise ValueError("input must have unique columns and required fields")
        if any(not isinstance(value, str) or not value for value in frame[group_id]):
            raise ValueError("SQL point-group identities must be non-empty strings")
    if parent_groups[group_id].duplicated().any():
        raise ValueError("parent SQL point-group identities must be unique")
    if rows[["session_id", "rider_id", "event_id"]].isna().any().any():
        raise ValueError("source classification identities cannot be null")
    if rows.duplicated(["session_id", "rider_id"]).any():
        raise ValueError("duplicate source classification membership")
    if any(not isinstance(value, str) or not value for value in rows["rider_id"]):
        raise ValueError("source rider identities must be non-empty strings")
    if rows["season_year"].isna().any() or rows["season_year"].nunique() > 1:
        raise ValueError("source classifications must belong to one selected season")
    if not rows["session_type"].isin(["RAC", "SPR"]).all():
        raise ValueError("source classifications must contain only RAC or SPR")
    if set(rows[group_id]) != set(parent_groups[group_id]):
        raise ValueError("source and parent SQL point groups do not match")
    for values in (rows["points"], parent_groups["race_pts"]):
        if any(not isinstance(value, Number) or isinstance(value, bool)
               or not math.isfinite(value) for value in values):
            raise ValueError("complete point groups require finite numeric scores")
    parents = parent_groups.copy()
    parents["race_pts"] = pd.to_numeric(parents["race_pts"], errors="raise")
    points = pd.to_numeric(rows["points"], errors="raise")
    for _, group in parents.iterrows():
        count = group["source_count"]
        if not isinstance(count, Integral) or isinstance(count, bool) or count <= 0:
            raise ValueError("source_count must contain positive integers")
        members = rows[group_id].eq(group[group_id])
        if int(members.sum()) != count:
            raise ValueError("source membership count does not match SQL COUNT(*)")
        if not rows.loc[members, "rider_id"].eq(group["rider_id"]).all():
            raise ValueError("source rider identity does not match the SQL point group")
        if not math.isclose(math.fsum(points.loc[members]), float(group["race_pts"]),
                            rel_tol=1e-12, abs_tol=1e-9):
            raise ValueError("source scores do not match the parent SQL point group")
    rider_points = parents.groupby("rider")["race_pts"].sum().rename("points").reset_index()
    rider_points["rider_ids"] = [
        sorted(set(parents.loc[parents["rider"].eq(name), "rider_id"]))
        for name in rider_points["rider"]
    ]
    return {
        "records": rows.copy(),
        "rider_points": rider_points,
        "rider_ids": sorted(set(rows["rider_id"])),
    }
