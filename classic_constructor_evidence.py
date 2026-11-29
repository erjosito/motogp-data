"""Classic constructor points evidence with SQL-provided group membership."""

import math
from numbers import Integral
from typing import TypedDict

import numpy as np
import pandas as pd

from archive_analytics import complete_points


class ConstructorContributors(TypedDict):
    records: pd.DataFrame
    rider_groups: pd.DataFrame
    rider_count: int
    total_points: float
    avg_per_rider: float
    rider_ids: list[str]


def constructor_contributors(
    rows: pd.DataFrame, parent_groups: pd.DataFrame, *, constructor_group_id: str
) -> ConstructorContributors:
    """Reproduce one pandas constructor bucket from the parent's SQL group rows.

    Both inputs must cover the same complete, selected-season/class scope.
    SQL assigns group IDs using the parent query's collation and provides its
    actual labels, points, and COUNT(*) for each group.
    """
    group_id = "rider_name_group_id"
    raw_columns = {
        group_id, "event_id", "season_year", "category", "session_id",
        "session_type", "rider_id", "rider", "points",
    }
    parent_columns = {
        group_id, "constructor_group_id", "Constructor", "Rider", "Points", "source_count",
    }
    for frame, required in ((rows, raw_columns), (parent_groups, parent_columns)):
        if not isinstance(frame, pd.DataFrame):
            raise TypeError("rows and parent_groups must be DataFrames")
        if not frame.columns.is_unique or not required.issubset(frame.columns):
            raise ValueError("input must have unique columns and all required columns")
    if not isinstance(constructor_group_id, str) or not constructor_group_id:
        raise ValueError("constructor_group_id must be a non-empty string")
    parent_groups = parent_groups.reset_index(drop=True)
    if rows[group_id].isna().any() or parent_groups[group_id].isna().any():
        raise ValueError("SQL group membership cannot be null")
    if parent_groups[group_id].duplicated().any():
        raise ValueError("parent SQL group IDs must be unique")
    if any(not isinstance(value, str) or not value for value in parent_groups[group_id]):
        raise ValueError("parent SQL group IDs must be non-empty strings")
    if any(not isinstance(value, str) or not value for value in parent_groups["constructor_group_id"]):
        raise ValueError("constructor bucket IDs must be non-empty strings")
    if parent_groups["Constructor"].isna().any() or any(
        not isinstance(label, str) for label in parent_groups["Constructor"]
    ):
        raise ValueError("parent constructor labels must be strings")
    if parent_groups.duplicated(["Constructor", "Rider"]).any():
        raise ValueError("duplicate parent constructor/rider labels")
    buckets = parent_groups[["constructor_group_id", "Constructor"]].drop_duplicates()
    if buckets["constructor_group_id"].duplicated().any() or buckets["Constructor"].duplicated().any():
        raise ValueError("constructor bucket IDs must map one-to-one to exact parent labels")
    if rows[["session_id", "rider_id"]].isna().any().any():
        raise ValueError("source identities cannot be null")
    if rows.duplicated(["session_id", "rider_id"]).any():
        raise ValueError("duplicate source classification membership")
    if any(not isinstance(value, str) or not value for value in rows["rider_id"]):
        raise ValueError("source rider IDs must be non-empty strings")
    if rows["season_year"].nunique(dropna=False) > 1 or rows["season_year"].isna().any():
        raise ValueError("source rows must belong to one selected season")
    if not rows["session_type"].isin(["RAC", "SPR"]).all():
        raise ValueError("source rows must contain only RAC or SPR")
    if set(rows[group_id]) != set(parent_groups[group_id]):
        raise ValueError("source and parent SQL groups do not match")
    counts = parent_groups["source_count"]
    if any(not isinstance(value, Integral) or isinstance(value, bool) or value <= 0
           for value in counts):
        raise ValueError("source_count must contain positive integers")

    source_points = pd.to_numeric(rows["points"], errors="raise")
    parent_points = pd.to_numeric(parent_groups["Points"], errors="raise")
    source = rows.assign(_evidence_points=source_points)
    for index, group in parent_groups.iterrows():
        members = source[source[group_id].eq(group[group_id])]
        if len(members) != group["source_count"]:
            raise ValueError("source membership count does not match SQL COUNT(*)")
        actual = members["_evidence_points"]
        expected = parent_points.loc[index]
        if actual.isna().any():
            if not pd.isna(expected):
                raise ValueError("SQL group points must be null when a source point is null")
        else:
            if pd.isna(expected) or not math.isclose(
                math.fsum(actual), float(expected), rel_tol=1e-12, abs_tol=1e-9
            ):
                raise ValueError("source points do not match parent SQL group points")

    selected = parent_groups[parent_groups["constructor_group_id"].eq(constructor_group_id)].copy()
    if selected.empty:
        raise ValueError("constructor is not present in the parent result")
    selected["Points"] = pd.to_numeric(selected["Points"], errors="raise")
    records = rows[rows[group_id].isin(selected[group_id])].copy()
    selected["rider_ids"] = [
        sorted(set(records.loc[records[group_id].eq(value), "rider_id"]))
        for value in selected[group_id]
    ]
    total = complete_points(selected["Points"])
    average = (pd.Series([total / len(selected)]).round(1).iloc[0]
               if not pd.isna(total) else np.nan)
    return {
        "records": records,
        "rider_groups": selected,
        "rider_count": int(selected["Rider"].nunique()),
        "total_points": total,
        "avg_per_rider": average,
        "rider_ids": sorted(set(records["rider_id"])),
    }
