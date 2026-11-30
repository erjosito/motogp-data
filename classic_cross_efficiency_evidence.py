"""Evidence for Classic's Cross-Year championship concentration."""

import math
from numbers import Integral
from typing import TypedDict

import numpy as np
import pandas as pd

from archive_analytics import nominal_maximum, points_efficiency


class CrossEfficiencyEvidence(TypedDict):
    eligible: bool
    official_top3: pd.DataFrame
    rider_efficiencies: pd.DataFrame
    classification_inputs: pd.DataFrame
    champion_points: float
    champion_max: float
    champion_pct: float
    top3_avg_pct: float


def cross_efficiency_evidence(
    rows: pd.DataFrame,
    conc: pd.DataFrame,
    official: pd.DataFrame,
    *,
    season: int,
    needs_verification: bool,
) -> CrossEfficiencyEvidence:
    """Reproduce one year from complete SQL groups and ordered parent standings.

    The SQL-assigned group IDs are authoritative; rows cover only complete
    post-HAVING groups, not excluded or missing archive classifications.
    """
    group_id = "rider_season_group_id"
    required = (
        (rows, {group_id, "event_id", "session_id", "rider_id", "season_year",
                "category", "session_type", "points"}),
        (conc, {group_id, "season_year", "rider", "pts", "races", "sprints",
                "source_count", "point_count"}),
        (official, {"rider_id", "rider", "points", "is_final"}),
    )
    for frame, columns in required:
        if not isinstance(frame, pd.DataFrame):
            raise TypeError("all inputs must be DataFrames")
        if not frame.columns.is_unique or not columns.issubset(frame.columns):
            raise ValueError("input must have unique columns and all required columns")
    if not isinstance(season, Integral) or isinstance(season, bool) or season < 1993:
        raise ValueError("season must be an integer from 1993 onward")
    if not isinstance(needs_verification, bool):
        raise TypeError("needs_verification must be a boolean")
    if rows[group_id].isna().any() or conc[group_id].isna().any():
        raise ValueError("SQL group membership cannot be null")
    if conc[group_id].duplicated().any() or conc["rider"].duplicated().any():
        raise ValueError("parent SQL group IDs and returned rider labels must be unique")
    if any(not isinstance(value, str) or not value for value in conc[group_id]):
        raise ValueError("SQL group IDs must be non-empty strings")
    if any(not isinstance(value, str) and not pd.isna(value) for value in conc["rider"]):
        raise ValueError("parent rider labels must be strings or null")
    if not rows["season_year"].eq(season).fillna(False).all() or not conc["season_year"].eq(season).fillna(False).all():
        raise ValueError("inputs must match the selected season")
    if not rows["session_type"].isin(["RAC", "SPR"]).all():
        raise ValueError("source rows must contain only RAC or SPR")
    if rows[["session_id", "rider_id", "event_id", "category"]].isna().any().any():
        raise ValueError("source identities and categories cannot be null")
    if rows.duplicated(["session_id", "rider_id"]).any():
        raise ValueError("duplicate source classification membership")
    if any(not isinstance(value, str) or not value for value in rows["rider_id"]):
        raise ValueError("source rider IDs must be non-empty strings")
    if set(rows[group_id]) != set(conc[group_id]):
        raise ValueError("source and parent SQL groups do not match")
    if official["rider_id"].isna().any() or any(
        not isinstance(value, str) for value in official["rider"]
    ):
        raise ValueError("ordered standings require rider identities and labels")

    conc = conc.reset_index(drop=True).copy()
    source_points = pd.to_numeric(rows["points"], errors="raise")
    conc["pts"] = pd.to_numeric(conc["pts"], errors="raise")
    source = rows.assign(_evidence_points=source_points)
    for _, group in conc.iterrows():
        members = source[source[group_id].eq(group[group_id])]
        for field in ("source_count", "point_count", "races", "sprints"):
            value = group[field]
            if not isinstance(value, Integral) or isinstance(value, bool) or value < 0:
                raise ValueError(f"{field} must be a non-negative integer")
        if len(members) != group["source_count"] or group["source_count"] <= 0:
            raise ValueError("source membership count does not match SQL COUNT(*)")
        if members["_evidence_points"].count() != group["point_count"] or group["point_count"] != group["source_count"]:
            raise ValueError("source points do not satisfy the parent SQL HAVING clause")
        if (members["session_type"].eq("RAC").sum() != group["races"]
                or members["session_type"].eq("SPR").sum() != group["sprints"]):
            raise ValueError("source session counts do not match parent SQL counts")
        if pd.isna(group["pts"]) or not math.isclose(
            math.fsum(members["_evidence_points"]), float(group["pts"]), rel_tol=1e-12, abs_tol=1e-9
        ):
            raise ValueError("source points do not match parent SQL points")

    conc["max_pts"] = nominal_maximum(conc["season_year"], conc["races"], conc["sprints"])
    top = official.head(3).copy()
    eligible = bool(not conc.empty and not official.empty and not needs_verification
                    and official["is_final"].all())
    joined = top.rename(columns={"points": "official_pts"}).merge(
        conc, on="rider", how="left", sort=False, suffixes=("", "_conc")
    )
    joined["efficiency_pct"] = points_efficiency(joined["pts"], joined["max_pts"])
    joined["name_group_rider_ids"] = [
        sorted(set(rows.loc[rows[group_id].eq(value), "rider_id"])) if pd.notna(value) else []
        for value in joined[group_id]
    ]
    joined["efficiency_available"] = joined["efficiency_pct"].notna()
    matched_ids = joined[group_id].dropna()
    inputs = rows[rows[group_id].isin(matched_ids)].copy()
    champion_points = top.iloc[0]["points"] if eligible else np.nan
    champion_max = joined.iloc[0]["max_pts"] if eligible else np.nan
    champion_pct = joined.iloc[0]["efficiency_pct"] if eligible else np.nan
    top3_avg = (joined["efficiency_pct"].mean()
                if eligible and len(joined) == 3 and joined["efficiency_pct"].notna().all()
                else np.nan)
    return {
        "eligible": eligible,
        "official_top3": top,
        "rider_efficiencies": joined,
        "classification_inputs": inputs,
        "champion_points": champion_points,
        "champion_max": champion_max,
        "champion_pct": champion_pct,
        "top3_avg_pct": top3_avg,
    }
