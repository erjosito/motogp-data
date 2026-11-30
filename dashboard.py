#!/usr/bin/env python3
"""
MotoGP Data Dashboard — Streamlit app

Run locally:  streamlit run dashboard.py
"""

import hashlib
import json
import logging
import math
import warnings
from copy import deepcopy
from pathlib import Path
from urllib.parse import urlencode

import numpy as np
import plotly.express as px
import plotly.graph_objects as go
import pyodbc
import pandas as pd
from pandas.io.formats.style import Styler
import streamlit as st
from azure.core.exceptions import ClientAuthenticationError

from sql_connection import connect_to_sql
from category_scope import (
    CATEGORY_FAMILIES, canonical_category, category_sql, normalize_category, official_points_inconsistent,
    recorded_q2_poles,
)
from circuit_catalog import circuit_details, circuit_key, projected_outline
from classic_navigation import parse_link, resolve_link
from classic_table_links import SAME_TAB_LINKS_HTML, table_links, unique_labels
from classic_grid_evidence import grid_contributors
from classic_reliability_evidence import dnf_source_evidence, reliability_contributors
from classic_coverage_evidence import coverage_source_sql
from classic_constructor_evidence import constructor_contributors
from classic_team_evidence import team_contributors, team_progression_contributors
from classic_championship_evidence import championship_contributors
from classic_cross_efficiency_evidence import cross_efficiency_evidence
from classic_cross_rider_evidence import (
    top_rider_efficiency_evidence, career_efficiency_evidence, pilot_ranking_evidence,
)
from rider_profiles import read_enrichment
from rider_media import read_portrait
from rider_numbers import list_numbers, read_identity_number
from standings_corrections import corrected_standings
from season_lifecycle import event_completion_status, season_activity_status
from archive_analytics import (
    CATEGORY_ORDER, archive_availability, career_seasons, constructor_eras,
    complete_points, nominal_maximum, points_efficiency, qualifying_proxy,
)

warnings.filterwarnings("ignore", message=".*pandas only supports SQLAlchemy.*")

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

_conn = None


def get_conn():
    global _conn
    try:
        if _conn is None:
            _conn = connect_to_sql()
            return _conn
        try:
            _conn.execute("SELECT 1")
            return _conn
        except Exception:
            try:
                _conn.close()
            except Exception:
                pass
            _conn = connect_to_sql()
            return _conn
    except ClientAuthenticationError:
        st.error(
            "Cannot authenticate to Azure SQL. In Azure, enable the app's managed "
            "identity and grant it database access. Locally, run az login with an "
            "authorized Microsoft Entra account."
        )
        st.stop()
    except ValueError as e:
        st.error(f"Invalid Azure SQL configuration: {e}")
        st.stop()
    except pyodbc.OperationalError as e:
        err = str(e)
        if "not allowed to access the server" in err:
            st.error(
                "⛔ **Database connection blocked** — your IP address is not allowed. "
                "Please ask an administrator to update the Azure SQL firewall rule."
            )
        elif "Login timeout" in err or "Unable to complete login" in err:
            st.error(
                "⏳ **Database is waking up** — the serverless database is resuming from auto-pause. "
                "Please wait 15-30 seconds and refresh the page."
            )
        else:
            st.error(f"❌ **Cannot connect to database**: {err[:200]}")
        st.stop()


def q(sql, params=None):
    try:
        return pd.read_sql(sql, get_conn(), params=params)
    except pyodbc.OperationalError as e:
        err = str(e)
        if "not allowed to access the server" in err:
            st.error(
                "⛔ **Database connection blocked** — your IP address is not allowed. "
                "Please ask an administrator to update the Azure SQL firewall rule."
            )
        elif "Login timeout" in err or "Unable to complete login" in err:
            st.error(
                "⏳ **Database is waking up** — the serverless database is resuming from auto-pause. "
                "Please wait 15-30 seconds and refresh the page."
            )
        elif "Communication link failure" in err:
            st.error(
                "🔌 **Database connection lost** — the connection was interrupted "
                "(possibly due to network change or sleep). Please refresh the page."
            )
        else:
            st.error(f"❌ **Database error**: {err[:200]}")
        st.stop()
    except pyodbc.ProgrammingError as e:
        st.error(f"❌ **Query error**: {str(e)[:200]}")
        st.stop()
    except Exception as e:
        st.error(f"❌ **Unexpected error**: {str(e)[:200]}")
        st.stop()


@st.cache_data(ttl=3600)
def table_rider_identities():
    return unique_labels(q("SELECT rider_id, full_name FROM riders"), "full_name", "rider_id")


@st.cache_data(ttl=3600)
def table_circuit_identities():
    records = q("SELECT DISTINCT circuit_name, circuit_place FROM events "
                "WHERE circuit_name IS NOT NULL AND circuit_place IS NOT NULL")
    records["circuit_key"] = [circuit_key(row.circuit_name, row.circuit_place)
                              for row in records.itertuples()]
    return unique_labels(records, "circuit_name", "circuit_key")


def render_dataframe(data, *, source=None, **kwargs):
    styled = isinstance(data, Styler)
    rows = data.data if styled else data
    if not isinstance(rows, pd.DataFrame) or rows.empty:
        return st.dataframe(data, **kwargs)
    labels = {key: t(key) for key in
              ("year", "season", "category", "rider", "circuit", "grand_prix_label")}
    rider_columns = {"rider", "Rider", "Winner", "full_name", labels["rider"]}
    circuit_columns = {"circuit_name", "Circuit", labels["circuit"]}
    identities = rows if source is None else source
    riders = table_rider_identities() if rider_columns.intersection(rows.columns) and "rider_id" not in identities else {}
    circuits = table_circuit_identities() if circuit_columns.intersection(rows.columns) and not {
        "circuit_key", "circuit_place"
    }.intersection(identities.columns) else {}
    display, linked = table_links(
        rows, language=lang, family=st.session_state.get("selected_category", "premier"),
        labels=labels, riders=riders, circuits=circuits, source=source,
    )
    config = dict(kwargs.pop("column_config", {}) or {})
    for column in linked:
        if column in config and config[column] is None:
            continue
        existing = config.get(column)
        label = existing if isinstance(existing, str) else column
        if isinstance(existing, dict):
            label = existing.get("label", column)
        config[column] = st.column_config.LinkColumn(label, display_text=r"#classic-report:(.*)$")
    if styled:
        styled_copy = deepcopy(data)
        styled_copy.data = display
        display = styled_copy
    return st.dataframe(display, column_config=config, **kwargs)


PREMIER_CATEGORY = category_sql()
QUALIFYING_START = {"premier": 2013, "intermediate": 2019, "lightweight": 2019}


def scope_predicate(families, column="category"):
    if isinstance(families, str):
        families = (families,)
    if not families:
        raise ValueError("Select at least one category")
    return " OR ".join(f"({category_sql(family, column)})" for family in families)


def premier_q(sql, params=None, family=None):
    """Bind all session/result references, including subqueries, to one lineage.

    The legacy name is retained for dashboard callers. Cached loaders must pass
    their family explicitly so a category change cannot reuse another class's data.
    """
    if family is None:
        family = st.session_state.get("selected_category", "premier")
    actual_filter = ""
    if (st.session_state.get("selected_nav_group") == "nav_history"
            and st.session_state.get("selected_view_nav_history") == "viz_circuits"
            and st.session_state.get("_circuit_class")):
        actual = canonical_category(st.session_state["_circuit_class"])
        actual_filter = f" AND REPLACE(LTRIM(RTRIM(category)), N'™', N'')=N'{actual}'"
    return q(
        f"WITH sessions AS (SELECT * FROM dbo.sessions WHERE ({scope_predicate(family)}){actual_filter}),\n"
        "classifications AS (SELECT c.* FROM dbo.vw_effective_classifications c "
        "WHERE EXISTS (SELECT 1 FROM sessions s WHERE s.session_id=c.session_id))\n"
        f"{sql}",
        params,
    )


DEPENDENT_WIDGETS = (
    "lap_r", "rhythm_n", "dist_chart_type",
    "pos_r", "dist_r", "dist_sector", "tyre_r", "spd_r", "rel_yrs",
    "grid_yrs", "grid_race_type", "grid_finish_top", "grid_start_top",
    "grid_source_threshold", "grid_source_metric", "grid_source_destination",
    "rel_source_group", "rel_source_outcome", "rel_source_destination",
    "grid_source_destination_page", "rel_source_destination_page",
    "grid_extra_source_metric", "grid_extra_source_grid", "grid_extra_source_finish", "grid_extra_source_year",
    "grid_extra_source_destination", "grid_extra_source_destination_page",
    "rel_year_source_group", "rel_year_source_year", "rel_year_source_mode",
    "rel_year_source_destination", "rel_year_source_destination_page",
    "circuit_pace_source_group", "circuit_pace_source_lap", "circuit_pace_source_lap_page",
    "circuit_speed_source_year", "circuit_speed_source_lap", "circuit_speed_source_lap_page",
    "home_championship_source_rider", "home_championship_source_gp", "home_championship_source_metric",
    "home_championship_source_destination", "home_championship_source_destination_page",
    "archive_source_class", "archive_source_year", "archive_source_destination",
    "archive_source_destination_page", "archive_source_lap", "archive_source_lap_page",
    "dnf_source_year", "dnf_source_outcome", "dnf_source_destination", "dnf_source_destination_page",
    "dnf_source_session", "dnf_source_session_page",
    "bump_source_rider", "bump_source_gp", "bump_source_metric",
    "bump_source_destination", "bump_source_destination_page",
    "champion_source_class", "champion_source_year",
    "champion_source_destination", "champion_source_destination_page",
    "competitiveness_source_year", "competitiveness_source_metric",
    "competitiveness_source_destination", "competitiveness_source_destination_page",
    "gain_source_group", "gain_source_destination", "gain_source_destination_page",
    "pole_source_group", "pole_source_destination", "pole_source_destination_page",
    "cross_pace_source_group", "cross_pace_source_destination", "cross_pace_source_destination_page",
    "cross_pace_source_lap", "cross_pace_source_lap_page",
    "team_evolution_source_group", "team_evolution_source_destination", "team_evolution_source_destination_page",
    "constructor_evolution_source_group", "constructor_evolution_source_destination", "constructor_evolution_source_destination_page",
    "nationality_source_group", "nationality_source_destination", "nationality_source_destination_page",
    "constructor_era_source_group", "constructor_era_source_destination", "constructor_era_source_destination_page",
    "bar_race_source_frame", "bar_race_source_item",
    "bar_race_source_destination", "bar_race_source_destination_page",
    "dominance_source_year", "dominance_source_mode",
    "dominance_source_destination", "dominance_source_destination_page",
    "dominance_source_standing_destination", "dominance_source_standing_page",
    "home_coverage_source_group", "home_coverage_source_page",
    "home_coverage_source_destination", "home_coverage_source_event", "home_coverage_source_event_class",
    "home_coverage_source_lap",
    "comparison_coverage_source_group", "comparison_coverage_source_page",
    "comparison_coverage_source_destination",
    "circuit_aggregate_source_group", "circuit_aggregate_source_destination",
    "circuit_aggregate_source_destination_page",
    "circuit_evidence_destination_page", "profile_evidence_destination_page",
    "profile_race_destination_page",
    "profile_season_source_destination_page", "profile_season_source_destination",
    "profile_season_source_metric",
    "tc_tab", "constructor_source_group", "constructor_source_rider",
    "team_source_group", "team_source_rider", "team_source_destination", "team_source_destination_page",
    "team_progression_source_point", "team_progression_source_destination", "team_progression_source_destination_page",
    "team_progression_group_source_page",
    "championship_top_n", "championship_source_rider", "championship_source_gp",
    "championship_source_metric", "championship_source_destination", "championship_source_destination_page",
    "lap_source_destination", "lap_source_destination_page",
    "rhythm_source_group", "rhythm_source_metric",
    "rhythm_source_destination", "rhythm_source_destination_page",
    "dist_lap_source_destination", "dist_lap_source_destination_page",
    "dist_sector_source_destination", "dist_sector_source_destination_page",
    "degradation_source_destination", "degradation_source_destination_page",
    "gap_source_prefix", "gap_source_destination", "gap_source_destination_page",
    "position_source_prefix", "position_source_destination", "position_source_destination_page",
    "position_eligibility_page",
    "top_source_group", "top_source_metric", "top_source_destination", "top_source_destination_page",
    "career_source_group", "career_source_mode", "career_source_records",
    "career_source_destination", "career_source_destination_page",
    "sector_min_source_rider", "sector_min_source_metric",
    "sector_min_source_destination", "sector_min_source_destination_page",
    "speed_max_source_rider", "speed_max_source_destination", "speed_max_source_destination_page",
    "speed_sample_source_destination", "speed_sample_source_destination_page",
    "tyre_score_source_rider", "tyre_score_source_gp", "tyre_score_group_source_page",
    "tyre_score_lap_source_destination", "tyre_score_lap_source_destination_page",
    "pilot_ranking", "pilot_source_group", "pilot_source_records",
    "pilot_source_destination", "pilot_source_destination_page",
    "pilot_title_source_destination_page", "pilot_title_source_destination",
    "constructor_source_destination", "constructor_source_destination_page",
    "eff_source_year", "eff_source_metric", "eff_source_destination", "eff_source_destination_page",
    "eff_source_standing_destination", "eff_source_standing_destination_page",
    "pp_yr", "profile_career_view", "bump_yr", "bump_n", "career_riders",
    "career_metric", "cum_m", "pc",
)


def reset_category_selection(state, family):
    """Discard selections that belong to a different category, not navigation."""
    if state.get("_category_scope") != family:
        for key in (*DEPENDENT_WIDGETS, "sel_year", "sel_event_id", "sel_session_label",
                    "sb_year", "sb_gp", "sb_sess", "_event_scope", "_session_scope", "_analysis_scope",
                    "_circuit_class", "_championship_class", "_requested_session_id", "_requested_event_id",
                    "_requested_rider_ids", "_requested_highlight", "_linked_session_scope"):
            state.pop(key, None)
        state["_category_scope"] = family


def reset_analysis_selection(state, scope):
    if state.get("_analysis_scope") != scope:
        for key in DEPENDENT_WIDGETS:
            state.pop(key, None)
        state["_analysis_scope"] = scope


def initialize_timing_riders(key, options, default):
    initial = options if "_requested_rider_ids" in st.session_state else default
    st.session_state.setdefault(key, list(initial))


def season_category(family, year):
    labels = CATEGORY_FAMILIES[family]
    transition = {"premier": 2002, "intermediate": 2010, "lightweight": 2012}
    return labels[-1] if year < transition.get(family, 0) else labels[0]


def with_season_category(rows, year_column, family):
    rows = rows.copy()
    rows.insert(rows.columns.get_loc(year_column) + 1, t("category"),
                rows[year_column].map(lambda year: season_category(family, int(year))))
    return rows


def render_circuit_outline(name, *, key, height=320):
    details = circuit_details(name)
    if details is None or not details.get("outline"):
        return
    st.caption(t("circuit_layout_help"))
    x, y = projected_outline(details["outline"])
    diagram = go.Figure(go.Scatter(
        x=x, y=y, mode="lines", line=dict(color="#E76F51", width=6),
        hoverinfo="skip", showlegend=False,
    ))
    diagram.update_layout(
        title=t("circuit_diagram"), height=height, dragmode=False,
        margin=dict(l=15, r=15, t=50, b=15),
        xaxis=dict(visible=False, fixedrange=True),
        yaxis=dict(visible=False, scaleanchor="x", scaleratio=1, fixedrange=True),
    )
    st.plotly_chart(diagram, key=key, width="stretch", config={"displayModeBar": False})
    st.caption(f"[{t('circuit_outline_source')}]({details['outline_source']}) · "
               "[OpenStreetMap contributors](https://www.openstreetmap.org/copyright) · "
               f"[{details['outline_license']}]({details['outline_license_url']})")


def remember_category():
    st.session_state["selected_category"] = st.session_state["sb_category"]


VIEW_FILTER_KEYS = (
    *DEPENDENT_WIDGETS, "selected_category", "sel_year", "sel_event_id",
    "sel_session_label", "sb_category", "sb_year", "sb_gp", "sb_sess",
    "_category_scope", "_event_scope", "_session_scope", "_analysis_scope",
    "scope_categories", "selected_scope_categories", "profile_rider", "profile_categories",
    "profile_rival", "_profile_rider", "circuit_selection",
    "_circuit_year", "_circuit_class",
    "_requested_circuit_key",
    "_grid_evidence_scope", "_grid_source_chart",
    "_rel_evidence_scope", "_rel_source_chart",
    "_grid_source_destination_page_scope", "_rel_source_destination_page_scope",
    "_grid_extra_source_scope", "_grid_extra_source_chart",
    "_grid_extra_source_destination_page_scope", "_grid_extra_source_destination_page_chart",
    "_grid_extra_source_destination_chart",
    "_rel_year_source_scope", "_rel_year_source_destination_page_scope",
    "_rel_year_source_destination_page_chart", "_rel_year_source_destination_chart",
    "_circuit_pace_source_scope", "_circuit_pace_source_chart",
    "_circuit_pace_source_lap_page_scope", "_circuit_pace_source_lap_page_chart", "_circuit_pace_source_lap_chart",
    "_circuit_speed_source_scope", "_circuit_speed_source_chart",
    "_circuit_speed_source_lap_page_scope", "_circuit_speed_source_lap_page_chart", "_circuit_speed_source_lap_chart",
    "_home_championship_source_scope", "_home_championship_source_chart",
    "_home_championship_source_destination_page_scope", "_home_championship_source_destination_page_chart",
    "_home_championship_source_destination_chart",
    "_archive_source_destination_page_scope", "_archive_source_destination_page_chart",
    "_archive_source_destination_chart", "_archive_source_lap_page_scope",
    "_archive_source_lap_page_chart", "_archive_source_lap_chart",
    "_dnf_source_scope", "_dnf_source_chart", "_dnf_source_destination_page_scope",
    "_dnf_source_destination_page_chart", "_dnf_source_destination_chart",
    "_dnf_source_session_page_scope", "_dnf_source_session_page_chart",
    "_bump_source_scope", "_bump_source_chart", "_bump_source_destination_page_scope",
    "_bump_source_destination_page_chart", "_bump_source_destination_chart",
    "_champion_source_destination_page_scope", "_champion_source_destination_page_chart",
    "_competitiveness_source_scope", "_competitiveness_source_chart",
    "_competitiveness_source_destination_page_scope", "_competitiveness_source_destination_page_chart",
    "_competitiveness_source_destination_chart",
    "_gain_source_scope", "_gain_source_chart", "_gain_source_destination_page_scope",
    "_gain_source_destination_page_chart", "_gain_source_destination_chart",
    "_pole_source_scope", "_pole_source_chart", "_pole_source_destination_page_scope",
    "_pole_source_destination_page_chart", "_pole_source_destination_chart",
    "_cross_pace_source_scope", "_cross_pace_source_chart",
    "_cross_pace_source_destination_page_scope", "_cross_pace_source_destination_page_chart",
    "_cross_pace_source_destination_chart", "_cross_pace_source_lap_page_scope",
    "_cross_pace_source_lap_page_chart", "_cross_pace_source_lap_chart",
    "_team_evolution_source_scope", "_team_evolution_source_chart", "_team_evolution_source_destination_page_scope",
    "_team_evolution_source_destination_page_chart", "_team_evolution_source_destination_chart",
    "_constructor_evolution_source_scope", "_constructor_evolution_source_chart", "_constructor_evolution_source_destination_page_scope",
    "_constructor_evolution_source_destination_page_chart", "_constructor_evolution_source_destination_chart",
    "_nationality_source_scope", "_nationality_source_chart", "_nationality_source_destination_page_scope",
    "_nationality_source_destination_page_chart", "_nationality_source_destination_chart",
    "_constructor_era_source_scope", "_constructor_era_source_chart",
    "_constructor_era_source_destination_page_scope", "_constructor_era_source_destination_page_chart",
    "_constructor_era_source_destination_chart",
    "bar_race_metric", "bar_race_step", "_bar_race_source_scope",
    "_bar_race_source_destination_page_scope", "_bar_race_source_destination_page_chart",
    "_bar_race_source_destination_chart",
    "_dominance_source_scope", "_dominance_source_chart",
    "_dominance_source_destination_page_scope", "_dominance_source_destination_page_chart",
    "_dominance_source_destination_chart", "_dominance_source_standing_page_scope",
    "_dominance_source_standing_page_chart",
    "_home_coverage_source_scope", "_home_coverage_source_chart",
    "_home_coverage_source_page_scope", "_comparison_coverage_source_scope",
    "_comparison_coverage_source_chart", "_comparison_coverage_source_page_scope",
    "_circuit_aggregate_source_scope", "_circuit_aggregate_source_chart",
    "_circuit_aggregate_source_destination_page_scope", "_circuit_aggregate_source_destination_page_chart",
    "_circuit_aggregate_source_destination_chart",
    "_circuit_evidence_destination_page_scope", "_profile_evidence_destination_page_scope",
    "_profile_race_destination_page_scope", "_profile_race_destination_page_chart",
    "_profile_race_destination_chart",
    "_constructor_evidence_scope", "_constructor_source_chart",
    "_constructor_source_destination_page_scope",
    "cross_analysis", "_efficiency_evidence_scope", "_eff_source_chart",
    "_eff_source_destination_page_scope",
    "_eff_source_standing_destination_page_scope",
    "circuit_evidence_metric", "circuit_evidence_rider", "circuit_evidence_destination",
    "profile_detail_year", "champion_era", "champion_year_rows", "constructor_era_top",
    "archive_availability_metric",
    "profile_season_destination", "_championship_class",
    "_profile_season_chart", "_profile_season_source_scope", "_profile_season_actions_expanded",
    "_profile_season_source_destination_page_scope",
    "_team_source_scope", "_team_source_chart", "_team_source_destination_page_scope",
    "_team_progression_source_scope", "_team_progression_source_chart",
    "_team_progression_source_destination_page_scope", "_team_progression_source_destination_page_chart",
    "_team_progression_source_destination_chart", "_team_progression_group_source_page_scope",
    "_championship_source_scope", "_championship_source_chart",
    "_championship_source_destination_page_scope",
    "_lap_source_destination_page_scope", "_lap_source_destination_page_chart",
    "_lap_source_destination_chart",
    "_rhythm_source_scope", "_rhythm_source_chart",
    "_rhythm_source_destination_page_scope", "_rhythm_source_destination_page_chart",
    "_rhythm_source_destination_chart",
    "_dist_lap_source_destination_page_scope", "_dist_lap_source_destination_page_chart",
    "_dist_lap_source_destination_chart",
    "_dist_sector_source_destination_page_scope", "_dist_sector_source_destination_page_chart",
    "_dist_sector_source_destination_chart",
    "_degradation_source_destination_page_scope", "_degradation_source_destination_page_chart",
    "_degradation_source_destination_chart",
    "_gap_source_prefix_scope", "_gap_source_prefix_chart",
    "_gap_source_destination_page_scope", "_gap_source_destination_page_chart", "_gap_source_destination_chart",
    "_position_source_prefix_scope", "_position_source_prefix_chart",
    "_position_source_destination_page_scope", "_position_source_destination_page_chart",
    "_position_source_destination_chart", "_position_eligibility_scope",
    "_top_source_scope", "_top_source_chart", "_top_source_destination_page_scope",
    "_top_source_destination_page_chart", "_top_source_destination_chart",
    "_career_source_scope", "_career_source_chart", "_career_source_destination_page_scope",
    "_career_source_destination_page_chart", "_career_source_destination_chart",
    "_sector_min_source_destination_page_scope", "_sector_min_source_destination_page_chart",
    "_sector_min_source_destination_chart",
    "_speed_max_source_chart", "_speed_max_source_destination_page_scope",
    "_speed_max_source_destination_page_chart", "_speed_max_source_destination_chart",
    "_speed_sample_source_destination_page_scope", "_speed_sample_source_destination_page_chart",
    "_speed_sample_source_destination_chart",
    "_tyre_score_source_chart", "_tyre_score_source_scope", "_tyre_score_group_source_page_scope",
    "_tyre_score_group_source_page_chart", "_tyre_score_lap_source_destination_page_scope",
    "_tyre_score_lap_source_destination_page_chart", "_tyre_score_lap_source_destination_chart",
    "_pilot_source_scope", "_pilot_source_chart", "_pilot_source_destination_page_scope",
    "_pilot_source_destination_page_chart", "_pilot_source_destination_chart",
    "_pilot_title_source_destination_page_scope", "_pilot_title_source_destination_page_chart",
    "_pilot_title_source_destination_chart",
    "profile_race_destination",
    "profile_evidence_metric", "profile_evidence_destination",
    "_requested_session_id", "_requested_event_id", "_requested_rider_ids", "_requested_highlight",
    "_linked_session_scope",
)
RACE_VIEWS = (
    "viz_classification", "viz_rhythm", "viz_laptimes", "viz_position",
    "viz_distribution", "viz_sectors", "viz_tyredeg", "viz_speed",
)


def activate_view_scope(state, view):
    """Keep task filters outside widget cleanup when navigation hides them."""
    previous = state.get("_filter_view")
    if previous == view:
        return
    saved = dict(state.get("_view_filters", {}))
    if previous is not None:
        saved[previous] = {key: state[key] for key in VIEW_FILTER_KEYS if key in state}
    if view not in saved and previous in RACE_VIEWS and view in RACE_VIEWS:
        shared = ("selected_category", "sel_year", "sel_event_id", "sel_session_label",
                  "_event_scope", "_session_scope")
        saved[view] = {key: state[key] for key in shared if key in state}
    for key in VIEW_FILTER_KEYS:
        state.pop(key, None)
    state.update(saved.get(view, {}))
    state["_view_filters"] = saved
    state["_filter_view"] = view


def navigate_report(state, group, view, filters):
    if group not in NAV_GROUPS or view not in NAV_GROUPS[group]:
        raise ValueError("Unsupported report destination")
    source = state.get("_filter_view")
    current = {key: state[key] for key in VIEW_FILTER_KEYS if key in state}
    bookmark = {
        "group": state.get("nav_group", state.get("selected_nav_group", "nav_overview")),
        "view": "viz_home" if source in ("home_championship", "home_coverage") else source,
        "scope": source, "filters": current,
        "home_view": state.get("home_view", state.get("selected_home_view", "home_championship")),
    }
    history = list(state.get("_report_history", []))
    history.append(bookmark)
    state["_report_history"] = history[-20:]
    saved = dict(state.get("_view_filters", {}))
    if source:
        saved[source] = current
    saved[view] = dict(filters)
    state["_view_filters"] = saved
    state["selected_nav_group"] = group
    state[f"selected_view_{group}"] = view
    # Force activation even when linking to another entity in the same report.
    state["_filter_view"] = None
    state["_report_pending_controls"] = {key: value for key, value in filters.items()
                                         if key in DEPENDENT_WIDGETS}


def return_to_report(state):
    history = list(state.get("_report_history", []))
    if not history:
        return
    bookmark = history.pop()
    state["_report_history"] = history
    saved = dict(state.get("_view_filters", {}))
    saved[bookmark["scope"]] = bookmark["filters"]
    state["_view_filters"] = saved
    state["selected_nav_group"] = bookmark["group"]
    state[f"selected_view_{bookmark['group']}"] = bookmark["view"]
    state["selected_home_view"] = bookmark["home_view"]
    state["_filter_view"] = None
    state["_report_pending_controls"] = {key: value for key, value in bookmark["filters"].items()
                                         if key in DEPENDENT_WIDGETS}


def open_rider_report(rider_id, year, category):
    navigate_report(st.session_state, "nav_riders", "viz_profile", {
        "profile_rider": rider_id, "_profile_rider": rider_id,
        "profile_categories": [canonical_category(category)], "pp_yr": int(year),
    })


def open_circuit_report(name, place, family, year=None, actual_class=None):
    navigate_report(st.session_state, "nav_history", "viz_circuits", {
        "circuit_selection": circuit_key(name, place), "selected_category": family,
        "selected_scope_categories": [family], "scope_categories": [family],
        "_category_scope": family,
        "_circuit_year": year, "_circuit_class": actual_class,
        "_requested_circuit_key": circuit_key(name, place),
    })


def open_season_report(year, category):
    actual = canonical_category(category)
    family = next(family for family, labels in CATEGORY_FAMILIES.items() if actual in labels)
    if st.session_state.get("_filter_view") == "viz_profile":
        st.session_state["_profile_season_actions_expanded"] = True
    navigate_report(st.session_state, "nav_season", "viz_championship", {
        "sel_year": int(year), "selected_category": family, "_category_scope": family,
        "_championship_class": actual,
    })


def open_session_report(record):
    family = next(family for family, classes in CATEGORY_FAMILIES.items()
                  if canonical_category(record["category"]) in classes)
    navigate_report(st.session_state, "nav_race", "viz_classification", {
        "sel_year": int(record["season_year"]), "selected_category": family,
        "_category_scope": family, "sel_event_id": str(record["event_id"]),
        "_requested_event_id": str(record["event_id"]),
        "_requested_session_id": str(record["session_id"]),
        "_linked_session_scope": str(record["session_id"]),
        "_requested_highlight": str(record["rider_id"]) if pd.notna(record.get("rider_id")) else None,
    })


def selected_race_record(points, records):
    if len(points) != 1:
        return None
    identity = points[0].get("customdata", [])
    if len(identity) < 2:
        raise ValueError("Chart selection has no exact source identity")
    matches = records[
        records["session_id"].astype(str).eq(str(identity[0]))
        & records["rider_id"].astype(str).eq(str(identity[1]))
    ]
    if len(matches) != 1:
        raise ValueError("Chart selection does not identify one scoped source record")
    return matches.iloc[0]


def selected_chart_group(points, groups, *, identity_index=0):
    if len(points) != 1:
        return None
    values = points[0].get("customdata", [])
    if not values or len(values) <= identity_index or values[identity_index] not in groups:
        raise ValueError("Chart selection does not identify one scoped source group")
    return values[identity_index]


def apply_profile_season_selection(selection, choices, channel, *, identity_index=0):
    try:
        selected = selected_chart_group(
            selection["selection"]["points"], choices, identity_index=identity_index,
        )
    except ValueError as error:
        st.error(t("navigation_error", reason=str(error)))
        st.stop()
    chart_state = st.session_state.setdefault("_profile_season_chart", {})
    if selected is None:
        chart_state.pop(channel, None)
    elif chart_state.get(channel) != selected:
        st.session_state["profile_season_destination"] = choices[selected]
        st.session_state["profile_season_source_metric"] = "points" if channel == "points" else "races"
        st.session_state["_profile_season_actions_expanded"] = True
        chart_state[channel] = selected


def page_source_records(records, key, chart_record=None, *, scope,
                        identity_columns=("session_id", "rider_id")):
    if records.duplicated(list(identity_columns)).any():
        identity_label = "/".join(column.removesuffix("_id").removesuffix("_number")
                                  for column in identity_columns)
        st.error(t("navigation_error", reason=f"Source records have duplicate {identity_label} identities"))
        st.stop()
    if records[list(identity_columns)].isna().any().any():
        st.error(t("navigation_error", reason="Source records have missing physical identities"))
        st.stop()
    records = records.sort_values(["season_year", *identity_columns]).reset_index(drop=True)
    records["source_row"] = range(1, len(records) + 1)
    records = records[["source_row", *[column for column in records if column != "source_row"]]]
    page_key = f"{key}_page"
    pages = max(1, (len(records) + 49) // 50)
    if st.session_state.get(f"_{key}_page_scope") != scope:
        st.session_state[page_key] = 1
        st.session_state[key] = None
        st.session_state[f"_{key}_page_scope"] = scope
        st.session_state.pop(f"_{key}_page_chart", None)
        st.session_state.pop(f"_{key}_chart", None)
    if chart_record is None:
        st.session_state.pop(f"_{key}_page_chart", None)
        st.session_state.pop(f"_{key}_chart", None)
    if chart_record is not None:
        mask = pd.Series(True, index=records.index)
        for column in identity_columns:
            mask &= records[column].astype(str).eq(str(chart_record[column]))
        matches = records.index[mask].tolist()
        if len(matches) != 1:
            st.error(t("navigation_error", reason="Chart selection has no exact source page"))
            st.stop()
        signature = (*[str(chart_record[column]) for column in identity_columns], matches[0], len(records))
        if st.session_state.get(f"_{key}_page_chart") != signature:
            st.session_state[page_key] = matches[0] // 50 + 1
            st.session_state[f"_{key}_page_chart"] = signature
    if st.session_state.get(page_key) not in range(1, pages + 1):
        st.session_state[page_key] = 1
    page = st.number_input(t("source_page"), min_value=1, max_value=pages,
                           step=1, key=page_key, disabled=pages == 1)
    st.caption(t("source_page_count", page=page, pages=pages, total=len(records)))
    return records.iloc[(page - 1) * 50:page * 50]


def render_source_row_lookup(choices, key):
    row_choices = {
        int(row.source_row): identity for identity, row in choices.items()
        if hasattr(row, "source_row")
    }
    if not row_choices:
        return
    if len(row_choices) != len(choices):
        st.error(t("navigation_error", reason="Source row numbers do not identify every scoped record"))
        st.stop()
    scope = (st.session_state.get(f"_{key}_page_scope"), tuple(choices))
    token = hashlib.sha256(repr(scope).encode("utf-8")).hexdigest()[:16]
    st.caption(t("source_row_lookup_help"))
    columns = st.columns([2, 1], vertical_alignment="bottom")
    with columns[0]:
        number = st.number_input(
            t("source_row_lookup_number"), min_value=min(row_choices), max_value=max(row_choices),
            value=None, step=1, key=f"{key}_row_lookup_{token}",
            placeholder=f"{min(row_choices)} - {max(row_choices)}",
        )
    with columns[1]:
        if st.button(t("source_row_lookup_open"), key=f"{key}_row_lookup_open_{token}",
                     disabled=number is None):
            if number not in row_choices:
                st.error(t("navigation_error", reason="Requested source row is not in this scoped page"))
                st.stop()
            st.session_state[key] = row_choices[number]


def selected_lap_record(points, records):
    if len(points) != 1:
        return None
    identity = points[0].get("customdata", [])
    if len(identity) < 3:
        raise ValueError("Chart selection has no exact session/rider/lap identity")
    matches = records[
        records["session_id"].astype(str).eq(str(identity[0]))
        & records["rider_id"].astype(str).eq(str(identity[1]))
        & records["lap_number"].eq(identity[2])
    ]
    if len(matches) != 1:
        raise ValueError("Chart selection does not identify one scoped lap")
    return matches.iloc[0]


def lap_selection_record(selection, records):
    try:
        return selected_lap_record(selection["selection"]["points"], records)
    except ValueError as error:
        st.error(t("navigation_error", reason=str(error)))
        st.stop()


def timing_prefix_key(rider, lap):
    return json.dumps([rider, int(lap)])


def select_timing_prefix(selection, values, key, *, scope):
    groups = {
        timing_prefix_key(row.rider, row.lap_number): row
        for row in values.itertuples(index=False) if pd.notna(row.value)
    }
    if st.session_state.get(f"_{key}_scope") != scope:
        st.session_state[key] = None
        st.session_state[f"_{key}_scope"] = scope
        st.session_state.pop(f"_{key}_chart", None)
    try:
        selected = selected_chart_group(selection["selection"]["points"], list(groups))
    except ValueError as error:
        st.error(t("navigation_error", reason=str(error)))
        st.stop()
    if selected is None:
        st.session_state.pop(f"_{key}_chart", None)
    elif st.session_state.get(f"_{key}_chart") != selected:
        st.session_state[key] = selected
        st.session_state[f"_{key}_chart"] = selected
    if st.session_state.get(key) not in groups:
        st.session_state[key] = None
    chosen = st.selectbox(
        t("timing_source_point"), list(groups), index=None, key=key,
        format_func=lambda value: f"{groups[value].rider} · {t('lap')} {groups[value].lap_number} · {groups[value].value:g}",
    )
    return groups[chosen] if chosen is not None else None


def render_lap_details(records, key, chart_record=None):
    choices = {
        (str(row.session_id), str(row.rider_id), int(row.lap_number)): row
        for row in records.itertuples(index=False)
    }
    if chart_record is not None:
        identity = (str(chart_record["session_id"]), str(chart_record["rider_id"]),
                    int(chart_record["lap_number"]))
        if st.session_state.get(f"_{key}_chart") != identity:
            st.session_state[key] = identity
            st.session_state[f"_{key}_chart"] = identity
    if st.session_state.get(key) not in choices:
        st.session_state[key] = None
    render_source_row_lookup(choices, key)
    identity = st.selectbox(
        t("select_source_lap"), list(choices), index=None, key=key,
        format_func=lambda value: f"{choices[value].rider} · {t('lap')} {value[2]} · {value[0]} · {value[1]}",
    )
    if identity is not None:
        selected = records[
            records["session_id"].astype(str).eq(identity[0])
            & records["rider_id"].astype(str).eq(identity[1])
            & records["lap_number"].eq(identity[2])
        ]
        render_dataframe(selected, hide_index=True, width="stretch")
        record = selected.iloc[0]
        aliases = {"gp": "short_name", "session": "session_label"}
        record = record.rename({source: target for source, target in aliases.items()
                                if target not in record.index})
        render_session_record(record, f"{key}_record")


def render_lap_sources(records, key, *, scope, caption, chart_record=None, expanded=False):
    with st.expander(
        t("contributing_records"), expanded=expanded or chart_record is not None
        or st.session_state.get(key) is not None,
    ):
        st.caption(caption)
        st.caption(t("contributing_record_count", count=len(records)))
        page = page_source_records(
            records, key, chart_record, scope=scope,
            identity_columns=("session_id", "rider_id", "lap_number"),
        )
        render_dataframe(page, hide_index=True, width="stretch")
        render_lap_details(page, key, chart_record)


def render_session_actions(records, key, chart_record=None):
    choices = {
        (str(row["session_id"]), str(row["rider_id"])): row
        for _, row in records.iterrows()
    }
    if len(choices) != len(records):
        st.error(t("navigation_error", reason="Source records have duplicate session/rider identities"))
        st.stop()
    if chart_record is not None:
        identity = (str(chart_record["session_id"]), str(chart_record["rider_id"]))
        if st.session_state.get(f"_{key}_chart") != identity:
            st.session_state[key] = identity
            st.session_state[f"_{key}_chart"] = identity
    if st.session_state.get(key) not in choices:
        st.session_state[key] = None
    render_source_row_lookup(choices, key)
    identity = st.selectbox(
        t("select_source_race"), list(choices), index=None, key=key,
        format_func=lambda value: (
            f"{choices[value]['season_year']} · {choices[value]['category']} · "
            f"{choices[value]['short_name']} · {choices[value]['session_label']} · {value[0]} · {value[1]}"
        ),
    )
    if identity is None:
        return
    record = choices[identity]
    render_dataframe(record.to_frame().T, hide_index=True, width="stretch")
    render_session_record(record, key)


def render_session_record(record, key):
    navigable = record.get("session_status") == "FINISHED"
    st.button(t("open_race_report"), key=f"{key}_open",
              on_click=open_session_report, args=(record.to_dict(),), disabled=not navigable)
    if not navigable:
        st.caption(t("source_session_not_navigable"))
    actual_class = canonical_category(record["category"])
    family = next(family for family, classes in CATEGORY_FAMILIES.items() if actual_class in classes)
    if (pd.notna(record.get("circuit_name")) and pd.notna(record.get("circuit_place"))):
        st.button(t("open_circuit_report"), key=f"{key}_circuit",
                  on_click=open_circuit_report,
                  args=(record["circuit_name"], record["circuit_place"], family,
                        int(record["season_year"]), actual_class))
    params = {
        "view": "results", "season": int(record["season_year"]), "category": family,
        "class": actual_class, "event": str(record["event_id"]), "session": str(record["session_id"]),
        "lang": lang,
    }
    if pd.notna(record.get("rider_id")):
        params["highlight"] = str(record["rider_id"])
    query = urlencode(params)
    st.link_button(t("open_race_paddock"), f"https://motogp-data.com/paddock/?{query}", disabled=not navigable)


def render_standing_actions(records, key):
    choices = {
        (int(row.season_year), row.category, row.rider_id): row
        for row in records.itertuples()
    }
    picker = f"{key}_destination"
    if st.session_state.get(picker) not in choices:
        st.session_state[picker] = None
    render_source_row_lookup(choices, picker)
    chosen = st.selectbox(
        t("archive_select_standing"), list(choices), index=None, key=picker,
        format_func=lambda value: f"{choices[value].rider} · {value[0]} · {value[1]} · {value[2]}",
    )
    if chosen is not None:
        row = choices[chosen]
        st.button(t("explore_season_report"), key=f"{key}_open_season",
                  on_click=open_season_report, args=chosen[:2])
        st.button(t("open_rider_report"), key=f"{key}_open_rider",
                  on_click=open_rider_report,
                  args=(row.rider_id, row.season_year, canonical_category(row.category)))
        if pd.notna(row.source_url) and str(row.source_url).strip():
            st.link_button(t("standings_source"), str(row.source_url))


def championship_parent_groups(champ):
    groups = champ.copy()
    groups["rider_id"] = groups["rider_id"].astype(str)
    groups["championship_input_group_id"] = [
        json.dumps([
            None if pd.isna(row.short_name) else row.short_name,
            None if pd.isna(row.date_end) else str(row.date_end),
            None if pd.isna(row.rider) else row.rider, row.rider_id,
        ]) for row in groups.itertuples()
    ]
    return groups


def render_championship_source_inputs(parent_groups, cum, events_order, *, year, family,
                                     actual_class, scope, key="championship_source", ranks=True):
    gp_choices = {
        json.dumps(None if pd.isna(event) else event): (index, event)
        for index, event in enumerate(events_order)
    }
    with st.expander(t("contributing_records"), expanded=st.session_state.get(f"{key}_rider") is not None):
        st.caption(t("classic_championship_evidence_method"))
        if st.session_state.get(f"{key}_rider") not in cum.index:
            st.session_state[f"{key}_rider"] = None
        source_rider = st.selectbox(t("rider"), cum.index.tolist(), index=None, key=f"{key}_rider")
        source_gp = st.selectbox(
            t("grand_prix_label"), list(gp_choices), key=f"{key}_gp",
            format_func=lambda value: str(gp_choices[value][1]),
        )
        metrics = {"rider_points": t("cumulative_points")}
        if ranks:
            metrics["rank_comparison"] = t("championship_position_label")
        source_metric = st.selectbox(t("metric"), list(metrics), key=f"{key}_metric", format_func=metrics.get)
        if source_rider is None:
            return
        gp_index, event = gp_choices[source_gp]
        scope_names = [source_rider] if source_metric == "rider_points" else cum.index.tolist()
        selected_parents = parent_groups[
            parent_groups["short_name"].isin(events_order[:gp_index + 1])
            & parent_groups["rider"].isin(scope_names)
        ]
        rows = load_championship_source_rows(selected_parents, year, family, actual_class)
        try:
            evidence = championship_contributors(rows, selected_parents)
        except (TypeError, ValueError) as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
        observed = evidence["rider_points"].set_index("rider")["points"].reindex(scope_names, fill_value=0)
        expected = cum[event].reindex(scope_names)
        if any(not math.isclose(float(observed.loc[name]), float(expected.loc[name]),
                                rel_tol=1e-12, abs_tol=1e-9) for name in scope_names):
            st.error(t("championship_evidence_mismatch"))
            st.stop()
        if selected_parents.empty:
            st.info(t("championship_source_no_complete_groups"))
        render_dataframe(evidence["rider_points"], hide_index=True, width="stretch")
        st.caption(t("source_group_identity_count", count=len(evidence["rider_ids"])))
        st.caption(", ".join(evidence["rider_ids"]))
        records = evidence["records"].copy()
        records["category"] = records["category"].map(canonical_category)
        st.caption(t("contributing_record_count", count=len(records)))
        records = page_source_records(records, f"{key}_destination", scope=(scope, source_rider, source_gp, source_metric))
        render_dataframe(records, hide_index=True, width="stretch")
        if not records.empty:
            render_session_actions(records, f"{key}_destination")


def profile_contributors(career, metric):
    masks = {
        "classic_gp_appearances": career["session_type"].eq("RAC"),
        "classic_gp_wins": career["session_type"].eq("RAC") & career["position"].eq(1),
        "classic_gp_podiums": career["session_type"].eq("RAC") & career["position"].isin([1, 2, 3]),
        "classic_sprint_appearances": career["session_type"].eq("SPR"),
        "classic_sprint_wins": career["session_type"].eq("SPR") & career["position"].eq(1),
    }
    if metric not in masks:
        raise ValueError("Unsupported Classic profile contributor metric")
    return career[masks[metric]].copy()


def load_constructor_source_rows(parent_groups, year, family):
    bindings = []
    for _, group in parent_groups.iterrows():
        bindings.extend([
            group["rider_name_group_id"], group["Constructor"],
            None if pd.isna(group["Rider"]) else group["Rider"],
        ])
    values = ", ".join(
        ["(CAST(? AS nvarchar(max)), CAST(? AS nvarchar(max)), CAST(? AS nvarchar(max)))"]
        * len(parent_groups)
    )
    return premier_q(f"""
        SELECT g.rider_name_group_id, e.event_id, e.season_year, s.category,
            s.session_id, s.session_type, c.rider_id, r.full_name AS rider,
            c.points, c.position, c.status, c.source_kind, s.status AS session_status,
            s.session_label, e.short_name, e.circuit_name, e.circuit_place,
            c.constructor_name, t.constructor AS team_constructor
        FROM classifications c
        JOIN sessions s ON c.session_id = s.session_id
        JOIN events e ON s.event_id = e.event_id
        JOIN riders r ON c.rider_id = r.rider_id
        LEFT JOIN teams t ON c.team_id = t.team_id AND t.season_year = e.season_year
        LEFT JOIN (VALUES {values}) g(rider_name_group_id, Constructor, Rider)
            ON COALESCE(c.constructor_name, t.constructor) = g.Constructor
            AND (r.full_name = g.Rider OR (r.full_name IS NULL AND g.Rider IS NULL))
        WHERE e.season_year = ? AND s.session_type IN ('RAC', 'SPR')
            AND COALESCE(c.constructor_name, t.constructor) IS NOT NULL
    """, [*bindings, year], family=family)


def load_team_source_rows(parent_groups, year, family):
    bindings = []
    for _, group in parent_groups.iterrows():
        bindings.extend([
            group["team_rider_group_id"],
            None if pd.isna(group["Team"]) else group["Team"],
            None if pd.isna(group["Rider"]) else group["Rider"],
        ])
    values = ", ".join(
        ["(CAST(? AS nvarchar(max)), CAST(? AS nvarchar(max)), CAST(? AS nvarchar(max)))"]
        * len(parent_groups)
    )
    return premier_q(f"""
        SELECT g.team_rider_group_id, e.event_id, e.season_year, s.category,
            s.session_id, s.session_type, c.rider_id, r.full_name AS rider,
            c.points, c.position, c.status, c.source_kind, s.status AS session_status,
            s.session_label, e.short_name, e.circuit_name, e.circuit_place,
            c.team_id, t.team_name
        FROM classifications c
        JOIN sessions s ON c.session_id = s.session_id
        JOIN events e ON s.event_id = e.event_id
        JOIN riders r ON c.rider_id = r.rider_id
        LEFT JOIN teams t ON c.team_id = t.team_id AND t.season_year = e.season_year
        LEFT JOIN (VALUES {values}) g(team_rider_group_id, Team, Rider)
            ON (t.team_name = g.Team OR (t.team_name IS NULL AND g.Team IS NULL))
            AND (r.full_name = g.Rider OR (r.full_name IS NULL AND g.Rider IS NULL))
        WHERE e.season_year = ? AND s.session_type IN ('RAC', 'SPR') AND c.points > 0
    """, [*bindings, year], family=family)


def load_team_progression_source_rows(groups, year, family):
    frames = []
    for offset in range(0, len(groups), 400):
        batch = groups.iloc[offset:offset + 400]
        bindings = []
        for _, group in batch.iterrows():
            bindings.extend([
                group["team_progression_group_id"], group["short_name"],
                None if pd.isna(group["date_end"]) else str(group["date_end"]), group["Team"],
            ])
        values = ", ".join(["(" + ", ".join(["CAST(? AS nvarchar(max))"] * 4) + ")"] * len(batch))
        frames.append(premier_q(f"""
            SELECT g.team_progression_group_id, g.short_name AS sql_short_name,
                g.date_end AS sql_date_end, g.Team AS sql_team,
                e.event_id, e.season_year, s.category, s.session_id, s.session_type,
                c.rider_id, r.full_name AS rider, c.points, c.position, c.status, c.source_kind,
                s.status AS session_status, s.session_label, e.short_name, e.date_end,
                e.circuit_name, e.circuit_place, c.team_id, t.team_name
            FROM classifications c
            JOIN sessions s ON c.session_id=s.session_id
            JOIN events e ON s.event_id=e.event_id
            LEFT JOIN riders r ON c.rider_id=r.rider_id
            LEFT JOIN teams t ON c.team_id=t.team_id AND t.season_year=e.season_year
            JOIN (VALUES {values}) g(team_progression_group_id, short_name, date_end, Team)
                ON (e.short_name=g.short_name OR (e.short_name IS NULL AND g.short_name IS NULL))
                AND (e.date_end=g.date_end OR (e.date_end IS NULL AND g.date_end IS NULL))
                AND (t.team_name=g.Team OR (t.team_name IS NULL AND g.Team IS NULL))
            WHERE e.season_year=? AND s.session_type IN ('RAC','SPR') AND c.points>0
        """, [*bindings, year], family=family))
    return pd.concat(frames, ignore_index=True)


def load_championship_source_rows(groups, year, family, actual_class=None):
    frames = []
    for offset in range(0, len(groups), 300):
        batch = groups.iloc[offset:offset + 300]
        bindings = []
        for _, group in batch.iterrows():
            date = group["date_end"]
            bindings.extend([
                group["championship_input_group_id"],
                None if pd.isna(group["short_name"]) else group["short_name"],
                None if pd.isna(date) else date.isoformat() if hasattr(date, "isoformat") else str(date),
                None if pd.isna(group["rider"]) else group["rider"], str(group["rider_id"]),
            ])
        values = ", ".join(["(" + ", ".join(["CAST(? AS nvarchar(max))"] * 5) + ")"] * len(batch))
        actual_filter = ""
        params = [*bindings, year]
        if actual_class is not None:
            actual = canonical_category(actual_class)
            if actual not in CATEGORY_FAMILIES[family]:
                raise ValueError("Championship class does not belong to the selected category")
            actual_filter = " AND REPLACE(LTRIM(RTRIM(s.category)), N'™', N'')=?"
            params.append(actual)
        frames.append(premier_q(f"""
            SELECT g.championship_input_group_id, e.event_id, e.season_year, s.category,
                s.session_id, s.session_type, s.session_number, c.rider_id, r.full_name AS rider,
                c.points, c.position, c.status, c.source_kind, s.status AS session_status,
                s.session_label, e.short_name, e.date_end, e.circuit_name, e.circuit_place
            FROM classifications c
            JOIN sessions s ON c.session_id=s.session_id
            JOIN events e ON s.event_id=e.event_id
            JOIN riders r ON c.rider_id=r.rider_id
            JOIN (VALUES {values}) g(championship_input_group_id, short_name, date_end, Rider, rider_id)
                ON (e.short_name=g.short_name OR (e.short_name IS NULL AND g.short_name IS NULL))
                AND (e.date_end=g.date_end OR (e.date_end IS NULL AND g.date_end IS NULL))
                AND (r.full_name=g.Rider OR (r.full_name IS NULL AND g.Rider IS NULL))
                AND c.rider_id=g.rider_id
            WHERE e.season_year=? AND s.session_type IN ('RAC', 'SPR'){actual_filter}
        """, params, family=family))
    if frames:
        return pd.concat(frames, ignore_index=True)
    return pd.DataFrame(columns=[
        "championship_input_group_id", "event_id", "season_year", "category",
        "session_id", "session_type", "rider_id", "rider", "points",
    ])


def load_efficiency_source_rows(groups, year, family, *, include_qualifying=False, race_only=False):
    bindings = []
    for _, group in groups.iterrows():
        bindings.extend([group["rider_season_group_id"], None if pd.isna(group["rider"]) else group["rider"]])
    values = ", ".join(["(CAST(? AS nvarchar(max)), CAST(? AS nvarchar(max)))"] * len(groups))
    session_types = "'RAC'" if race_only else "'RAC','SPR','Q'" if include_qualifying else "'RAC','SPR'"
    return premier_q(f"""
        SELECT g.rider_season_group_id, e.event_id, e.season_year, s.category,
            s.session_id, s.session_type, s.session_number, c.rider_id, r.full_name AS rider, c.points,
            c.position, c.status, c.source_kind, s.status AS session_status, s.session_label,
            e.short_name, e.circuit_name, e.circuit_place
        FROM classifications c
        JOIN sessions s ON c.session_id=s.session_id
        JOIN events e ON s.event_id=e.event_id
        JOIN riders r ON c.rider_id=r.rider_id
        JOIN (VALUES {values}) g(rider_season_group_id, Rider)
            ON r.full_name=g.Rider OR (r.full_name IS NULL AND g.Rider IS NULL)
        WHERE e.season_year=? AND s.session_type IN ({session_types})
    """, [*bindings, year], family=family)


def load_pilot_source_rows(parent, family):
    group = parent.iloc[0]
    bindings = [
        group["rider_group_id"],
        None if pd.isna(group["rider"]) else group["rider"],
        None if pd.isna(group["nationality"]) else group["nationality"],
    ]
    rows = premier_q("""
        SELECT g.rider_group_id, e.event_id, e.season_year, s.category, s.session_id,
            s.session_type, s.session_number, c.rider_id, r.full_name AS rider, r.nationality,
            c.position, c.points, c.status, c.source_kind, s.status AS session_status,
            s.session_label, e.short_name, e.circuit_name, e.circuit_place
        FROM classifications c
        JOIN sessions s ON c.session_id=s.session_id
        JOIN events e ON s.event_id=e.event_id
        JOIN riders r ON c.rider_id=r.rider_id
        JOIN (VALUES (CAST(? AS nvarchar(max)), CAST(? AS nvarchar(max)), CAST(? AS nvarchar(max))))
            g(rider_group_id, Rider, nationality)
            ON (r.full_name=g.Rider OR (r.full_name IS NULL AND g.Rider IS NULL))
            AND (r.nationality=g.nationality OR (r.nationality IS NULL AND g.nationality IS NULL))
    """, bindings, family=family)
    titles = premier_q(f"""
        SELECT g.rider_group_id, cs.season_year, cs.category, cs.rider_id,
            r.full_name AS rider, r.nationality, cs.position, cs.points,
            cs.constructor_name AS constructor, cs.is_final, cs.source_url
        FROM championship_standings cs
        JOIN riders r ON cs.rider_id=r.rider_id
        JOIN (VALUES (CAST(? AS nvarchar(max)), CAST(? AS nvarchar(max)))) g(rider_group_id, Rider)
            ON r.full_name=g.Rider OR (r.full_name IS NULL AND g.Rider IS NULL)
        WHERE cs.is_final=1 AND cs.position=1 AND {category_sql(family, 'cs.category')}
    """, bindings[:2], family=family)
    return rows, titles


def category_label(family):
    return " / ".join(CATEGORY_FAMILIES[family])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def lap_to_sec(t) -> float | None:
    if not t or not isinstance(t, str):
        return None
    t = t.strip().replace("'", ":")
    try:
        if ":" in t:
            p = t.split(":")
            return float(p[0]) * 60 + float(p[1])
        return float(t)
    except (ValueError, IndexError):
        return None


def fmt(secs) -> str:
    if secs is None or (isinstance(secs, float) and np.isnan(secs)):
        return ""
    m = int(secs // 60)
    s = secs - m * 60
    return f"{m}:{s:06.3f}" if m > 0 else f"{s:.3f}"


def green_red_style(val, vmin, vmax):
    if pd.isna(val):
        return ""
    try:
        v = float(val)
    except (TypeError, ValueError):
        return ""
    if np.isnan(v):
        return ""
    ratio = (v - vmin) / (vmax - vmin) if vmax != vmin else 0.5
    ratio = max(0, min(1, ratio))
    if ratio < 0.5:
        r, g = int(255 * ratio * 2), 200
    else:
        r, g = 255, int(200 * (1 - (ratio - 0.5) * 2))
    return f"background-color: rgba({r},{g},50,0.6); color: black; font-weight: bold"


# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(page_title="MotoGP Race Desk", page_icon="🏍", layout="wide")

st.markdown("""
<style>
    [data-testid="stMainBlockContainer"] {
        max-width: 1600px;
        padding-top: 4rem;
        padding-bottom: 3rem;
    }
    h1 { letter-spacing: -0.045em; }
    h2, h3 { letter-spacing: -0.025em; }
    [data-testid="stSidebar"] {
        border-right: 1px solid color-mix(in srgb, currentColor 15%, transparent);
    }
    [data-testid="stMetric"] {
        background: color-mix(in srgb, currentColor 5%, transparent);
        border: 1px solid color-mix(in srgb, currentColor 15%, transparent);
        border-radius: 12px;
        padding: 1rem;
    }
    [data-testid="stMetricValue"] { font-variant-numeric: tabular-nums; }
    [data-testid="stPlotlyChart"] {
        background: transparent;
        border: 1px solid color-mix(in srgb, currentColor 15%, transparent);
        border-radius: 12px;
        overflow: hidden;
    }
    @media (max-width: 768px) {
        [data-testid="stMainBlockContainer"] {
            padding: 4rem 1rem 2rem;
        }
    }
    @media (max-width: 768px) and (hover: none) and (pointer: coarse) {
        /* Keep touch toolbars inside their own dataframe containers. */
        [data-testid="stElementContainer"]:has(
            > [data-testid="stFullScreenFrame"] > [data-testid="stDataFrame"]
        ) {
            padding-top: 2.75rem;
        }
    }
</style>
""", unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# Language selector + translation
# ---------------------------------------------------------------------------
from translations import get_translator

LANG_OPTIONS = {"🇬🇧 English": "en", "🇪🇸 Español": "es", "🇮🇹 Italiano": "it"}
query_values = {key: st.query_params.get_all(key) for key in st.query_params}
query_signature = tuple(sorted((key, tuple(values)) for key, values in query_values.items()))
requested_language = st.query_params.get_all("lang")
if (query_values and st.session_state.get("_navigation_query") != query_signature
        and len(requested_language) == 1 and requested_language[0] in LANG_OPTIONS.values()):
    st.session_state["language"] = next(label for label, code in LANG_OPTIONS.items() if code == requested_language[0])
st.sidebar.markdown("## MotoGP")
lang_sel = st.sidebar.selectbox(
    "Language / Idioma / Lingua", list(LANG_OPTIONS.keys()), key="language"
)
lang = LANG_OPTIONS[lang_sel]
t = get_translator(lang)
st.sidebar.caption(t("appearance_help"))
st.sidebar.link_button(
    t("paddock_link"), "https://motogp-data.com/paddock/",
    icon=":material/open_in_new:", help=t("paddock_link_help"), width="stretch",
)

st.title(t("app_title"))
st.caption(t("app_tagline"))
st.html(SAME_TAB_LINKS_HTML, unsafe_allow_javascript=True)

# ---------------------------------------------------------------------------
# Sidebar — visualization picker
# ---------------------------------------------------------------------------

NAV_GROUPS = {
    "nav_overview": ["viz_home"],
    "nav_race": ["viz_classification", "viz_rhythm", "viz_laptimes", "viz_position",
                 "viz_distribution", "viz_sectors", "viz_tyredeg", "viz_speed"],
    "nav_riders": ["viz_profile", "viz_rankings", "viz_tyrewhisp"],
    "nav_season": ["viz_championship", "viz_teams", "viz_grid", "viz_reliability"],
    "nav_history": ["viz_circuits", "viz_crossyear"],
}

if st.query_params:
    query_values = {key: st.query_params.get_all(key) for key in st.query_params}
    signature = tuple(sorted((key, tuple(values)) for key, values in query_values.items()))
    if st.session_state.get("_navigation_query") != signature:
        try:
            if any(len(values) != 1 for values in query_values.values()):
                raise ValueError("Navigation parameters must not be repeated")
            link = parse_link({key: values[0] for key, values in query_values.items()})
            group, target, filters = resolve_link(link, lambda sql, params: q(sql, params).to_dict("records"))
            saved = dict(st.session_state.get("_view_filters", {}))
            saved[target] = filters
            st.session_state["_view_filters"] = saved
            st.session_state["selected_nav_group"] = group
            st.session_state[f"selected_view_{group}"] = target
            st.session_state["_filter_view"] = None
            st.session_state["_report_pending_controls"] = {
                key: value for key, value in filters.items() if key in DEPENDENT_WIDGETS
            }
            st.session_state["_navigation_query"] = signature
            st.session_state["_navigation_native_theme"] = "clawpilotTheme" in link
        except ValueError as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
if st.session_state.get("_navigation_native_theme"):
    st.caption(t("navigation_native_theme"))


def remember_selection(widget_key, state_key):
    # A queued change can arrive after navigation removes its widget.
    if widget_key not in st.session_state:
        logging.getLogger(__name__).debug("Ignoring callback for removed widget %s", widget_key)
        return
    st.session_state[state_key] = st.session_state[widget_key]


# Keep semantic selections separate from widgets, whose identities change
# when labels are translated or a workspace temporarily hides a control.
st.session_state["nav_group"] = st.session_state.get("selected_nav_group", "nav_overview")
nav_group = st.sidebar.selectbox(
    t("nav_workspace"), list(NAV_GROUPS), format_func=t, key="nav_group",
    on_change=remember_selection, args=("nav_group", "selected_nav_group"),
)
view_keys = NAV_GROUPS[nav_group]
if len(view_keys) == 1:
    view_key = view_keys[0]
else:
    st.session_state[f"view_{nav_group}"] = st.session_state.get(
        f"selected_view_{nav_group}", view_keys[0]
    )
    view_key = st.sidebar.radio(
        t("nav_analysis"), view_keys, format_func=t, key=f"view_{nav_group}",
        on_change=remember_selection, args=(f"view_{nav_group}", f"selected_view_{nav_group}"),
    )
viz = get_translator("en")(view_key)
st.sidebar.divider()

home_view = None
if view_key == "viz_home":
    st.session_state["home_view"] = st.session_state.get("selected_home_view", "home_championship")
    home_view = st.radio(
        t("home_view"), ["home_championship", "home_coverage"], format_func=t,
        horizontal=True, label_visibility="collapsed", key="home_view",
        on_change=remember_selection, args=("home_view", "selected_home_view"),
    )
activate_view_scope(st.session_state, home_view or view_key)
if st.session_state.get("_report_history"):
    st.button(t("return_to_report"), key="return_to_report",
              on_click=return_to_report, args=(st.session_state,))


def open_championship(year):
    """Set navigation and filter state before the next Streamlit rerun."""
    navigate_report(st.session_state, "nav_season", "viz_championship", {
        "sel_year": year, "selected_category": st.session_state.get("selected_category", "premier"),
    })

# ---------------------------------------------------------------------------
# Sidebar — task filters
# ---------------------------------------------------------------------------

needs_session = viz not in ["🏠 Home", "👤 Pilot Profile", "📈 Cross-Year", "🌍 Championship", "🔧 Reliability", "🏢 Teams & Constructors", "🧙 Tyre Whisperers", "🏁 Grid Advantage", "🏟 Circuits", "🏅 Pilot Rankings"]
selected_category = st.session_state.get("selected_category", "premier")
comparison_categories = None
if not needs_session and view_key != "viz_profile":
    if home_view == "home_coverage" or view_key in ("viz_circuits", "viz_crossyear"):
        st.session_state["scope_categories"] = st.session_state.get(
            "selected_scope_categories", ["premier"]
        )
        comparison_categories = st.sidebar.multiselect(
            t("categories"), list(CATEGORY_FAMILIES), format_func=category_label,
            key="scope_categories", on_change=remember_selection,
            args=("scope_categories", "selected_scope_categories"),
        )
        if not comparison_categories:
            st.info(t("select_category")); st.stop()
        category_options = comparison_categories
    else:
        category_options = list(CATEGORY_FAMILIES)
    st.session_state["sb_category"] = (
        selected_category if selected_category in category_options else category_options[0]
    )
    selected_category = st.sidebar.selectbox(
        t("category_detail") if comparison_categories else t("category"),
        category_options, format_func=category_label, key="sb_category",
        on_change=remember_category,
    )
    st.session_state["selected_category"] = selected_category
    reset_category_selection(st.session_state, selected_category)
    st.sidebar.caption(t("category_scope", category=category_label(selected_category)))

selector_families = tuple(CATEGORY_FAMILIES) if needs_session or view_key == "viz_profile" else selected_category
years_df = premier_q(
    "SELECT DISTINCT season_year FROM ("
    "SELECT season_year FROM events WHERE EXISTS "
    "(SELECT 1 FROM sessions s WHERE s.event_id = events.event_id) "
    "UNION SELECT cs.season_year FROM championship_standings cs "
    f"WHERE {scope_predicate(selector_families, 'cs.category')}"
    ") available_years ORDER BY season_year DESC", family=selector_families,
)
if years_df.empty:
    st.warning(t("no_data_load"))
    st.stop()
year_list = years_df["season_year"].tolist()

# Vizs that support "All" aggregation across events/sessions
supports_all = viz == "⚡ Speed Trap"
if viz in ["🎯 Pilot Rhythm", "⏱ Sector Heatmap"]:
    st.sidebar.caption(t("pace_single_session"))

# Vizs that only show Race/Sprint in session filter
race_only_session = viz in ["📍 Position Battle", "🛞 Tyre Degradation"]

no_year_filter = viz in ["🏟 Circuits", "🏅 Pilot Rankings", "🔧 Reliability", "📈 Cross-Year", "👤 Pilot Profile"] or home_view == "home_coverage"

# Initialize session state for persistent filters
if "sel_year" not in st.session_state:
    st.session_state.sel_year = year_list[0]
if "sel_event_id" not in st.session_state:
    st.session_state.sel_event_id = None
if "sel_session_label" not in st.session_state:
    st.session_state.sel_session_label = None

if not no_year_filter:
    year_options = ["All"] + year_list if supports_all else year_list
    st.session_state["sb_year"] = (
        st.session_state.sel_year if st.session_state.sel_year in year_options else year_options[0]
    )
    selected_year_raw = st.sidebar.selectbox(
        t("season"), year_options, key="sb_year",
        on_change=remember_selection, args=("sb_year", "sel_year"),
    )
    st.session_state.sel_year = selected_year_raw
    all_years = selected_year_raw == "All"
    selected_year = year_list[0] if all_years else selected_year_raw
else:
    selected_year = year_list[0]
    all_years = False

event_scope = (selected_year, all_years) if needs_session else (selected_category, selected_year, all_years)
if st.session_state.get("_event_scope") != event_scope:
    for key in ("sb_gp", "sb_sess", "sel_event_id", "sel_session_label"):
        st.session_state.pop(key, None)
    st.session_state["sel_event_id"] = None
    st.session_state["sel_session_label"] = None
    st.session_state["_event_scope"] = event_scope
if "_requested_event_id" in st.session_state:
    st.session_state["sel_event_id"] = st.session_state.pop("_requested_event_id")

if all_years:
    events_df = premier_q(
        "SELECT event_id, short_name, event_name, sponsored_name, circuit_name, "
        "circuit_place, country_name, date_end, season_year "
        "FROM events WHERE EXISTS (SELECT 1 FROM sessions s WHERE s.event_id = events.event_id) "
        "ORDER BY date_end", family=selector_families)
else:
    events_df = premier_q(
        "SELECT event_id, short_name, event_name, sponsored_name, circuit_name, "
        "circuit_place, country_name, date_end, season_year "
        "FROM events WHERE season_year = ? AND EXISTS "
        "(SELECT 1 FROM sessions s WHERE s.event_id = events.event_id) ORDER BY date_end",
        [selected_year], family=selector_families)

sel_session = None
event = None
all_events = False
all_sessions = False

if needs_session:
    if events_df.empty:
        st.info(t("no_events_for_year", year=selected_year)); st.stop()

    evt_labels = [f"{r.short_name} — {r.sponsored_name or r.event_name}" for _, r in events_df.iterrows()]
    event_ids = events_df["event_id"].tolist()
    persisted_event = st.session_state.sel_event_id

    if supports_all and not all_years:
        st.session_state["sb_gp"] = persisted_event if persisted_event in event_ids else None
        gp_sel = st.sidebar.selectbox(
            t("grand_prix"), [None] + event_ids, key="sb_gp",
            format_func=lambda eid: t("all_gp") if eid is None else evt_labels[event_ids.index(eid)],
            on_change=remember_selection, args=("sb_gp", "sel_event_id"),
        )
        all_events = gp_sel is None
        if not all_events:
            event = events_df.iloc[event_ids.index(gp_sel)]
        st.session_state.sel_event_id = event.event_id if event is not None else None
    elif supports_all and all_years:
        all_events = True
    else:
        st.session_state["sb_gp"] = persisted_event if persisted_event in event_ids else event_ids[-1]
        event_id = st.sidebar.selectbox(
            t("grand_prix"), event_ids, key="sb_gp",
            format_func=lambda eid: evt_labels[event_ids.index(eid)],
            on_change=remember_selection, args=("sb_gp", "sel_event_id"),
        )
        event = events_df.iloc[event_ids.index(event_id)]
        st.session_state.sel_event_id = event.event_id

    category_sources = premier_q(
        "SELECT DISTINCT category FROM sessions WHERE "
        + ("event_id = ?" if event is not None else "event_id IN "
           "(SELECT event_id FROM events WHERE season_year = ?)" if not all_years else "1=1")
        + (" AND session_type IN ('RAC', 'SPR')" if race_only_session else ""),
        [event.event_id] if event is not None else [selected_year] if not all_years else None,
        family=tuple(CATEGORY_FAMILIES),
    )
    recorded = {normalize_category(value) for value in category_sources["category"]}
    category_options = [
        family for family, labels in CATEGORY_FAMILIES.items()
        if any(normalize_category(label) in recorded for label in labels)
    ]
    if not category_options:
        st.warning(t("no_sessions")); st.stop()
    st.session_state["sb_category"] = (
        selected_category if selected_category in category_options else category_options[0]
    )
    selected_category = st.sidebar.selectbox(
        t("category"), category_options, format_func=category_label, key="sb_category",
        on_change=remember_category,
    )
    st.session_state["selected_category"] = selected_category
    st.sidebar.caption(t("category_scope", category=category_label(selected_category)))

    if not all_events and event is not None:
        parent_scope = (event_scope, event.event_id, selected_category)
        if st.session_state.get("_session_scope") != parent_scope:
            st.session_state.pop("sb_sess", None)
            st.session_state["sel_session_label"] = None
            st.session_state["_session_scope"] = parent_scope
        sessions_df = premier_q(
            "SELECT session_id, session_type, session_number, session_label, "
            "session_date, weather, air_temp, ground_temp "
            "FROM sessions WHERE event_id = ? ORDER BY session_date",
            [event.event_id])
        if sessions_df.empty:
            st.warning(t("no_sessions")); st.stop()
        missing_labels = sessions_df["session_label"].isna() | sessions_df["session_label"].astype(str).str.strip().eq("")
        sessions_df.loc[missing_labels, "session_label"] = sessions_df.loc[missing_labels, "session_id"].astype(str)
        duplicates = sessions_df["session_label"].duplicated(keep=False)
        sessions_df.loc[duplicates, "session_label"] = (
            sessions_df.loc[duplicates, "session_label"] + " · "
            + sessions_df.loc[duplicates, "session_id"].astype(str)
        )
        requested_session = st.session_state.pop("_requested_session_id", None)
        if requested_session:
            match = sessions_df[sessions_df["session_id"].astype(str).eq(requested_session)]
            if len(match) != 1:
                st.error(t("navigation_error", reason="Requested session is no longer available"))
                st.stop()
            st.session_state["sel_session_label"] = match.iloc[0]["session_label"]

        if supports_all:
            sess_options = ["All"] + sessions_df["session_label"].tolist()
            st.session_state["sb_sess"] = (
                st.session_state.sel_session_label
                if st.session_state.sel_session_label in sess_options else sess_options[0]
            )
            sel_label = st.sidebar.selectbox(
                t("session"), sess_options, key="sb_sess",
                on_change=remember_selection, args=("sb_sess", "sel_session_label"),
            )
            st.session_state.sel_session_label = sel_label
            all_sessions = sel_label == "All"
            if not all_sessions:
                sel_session = sessions_df[sessions_df["session_label"] == sel_label].iloc[0]
        else:
            if race_only_session:
                avail_sessions = sessions_df[sessions_df["session_type"].isin(["RAC", "SPR"])]
                if avail_sessions.empty:
                    st.warning(t("no_race_sprint_sessions")); st.stop()
            else:
                avail_sessions = sessions_df

            sess_labels = avail_sessions["session_label"].tolist()
            st.session_state["sb_sess"] = (
                st.session_state.sel_session_label
                if st.session_state.sel_session_label in sess_labels else sess_labels[-1]
            )
            sel_label = st.sidebar.selectbox(
                t("session"), sess_labels, key="sb_sess",
                on_change=remember_selection, args=("sb_sess", "sel_session_label"),
            )
            st.session_state.sel_session_label = sel_label
            sel_session = avail_sessions[avail_sessions["session_label"] == sel_label].iloc[0]

        if not all_sessions:
            st.header(f"🏁 {event.sponsored_name or event.event_name}")
            st.caption(
                f"📍 {event.circuit_name}, {event.circuit_place}, {event.country_name} — "
                f"{event.date_end} · {sel_session.weather or ''} · "
                f"{t('air_label')} {sel_session.air_temp or '?'} · {t('track_label')} {sel_session.ground_temp or '?'}")
        else:
            st.header(f"🏁 {event.sponsored_name or event.event_name} — {t('all_sessions_label')}")
        if event_completion_status(int(event.season_year), event.event_id) == "operator_declared_complete":
            st.caption(t("event_operator_complete"))
        render_circuit_outline(event.circuit_name, key="race_circuit_outline", height=240)
        st.button(t("open_circuit_report"), key="race_open_circuit",
                  on_click=open_circuit_report,
                  args=(event.circuit_name, event.circuit_place, selected_category))
    elif all_events:
        scope = t("all_seasons_label") if all_years else str(selected_year)
        st.header(t("all_gp_scope", scope=scope))


# ---------------------------------------------------------------------------
# Cached data loaders
# ---------------------------------------------------------------------------

reset_analysis_selection(st.session_state, (
    selected_category, selected_year, event.event_id if event is not None else None,
    sel_session.session_id if sel_session is not None else None, all_years, all_events, all_sessions,
))
st.session_state.update(st.session_state.pop("_report_pending_controls", {}))

_LAPS_COLS = ("r.full_name AS rider, COALESCE(c.rider_number, r.number) AS num, l.session_id, l.rider_id, "
              "l.lap_number, l.lap_time, l.t1, l.t2, l.t3, l.t4, "
              "l.speed_kmh, l.is_pit, l.run_number, l.front_tyre, l.rear_tyre")

_LAPS_CTX = ("e.event_id, e.season_year AS season, e.season_year, e.short_name AS gp, "
             "s.session_label AS session, s.session_type, s.track_condition, s.category, "
             "s.status AS session_status, e.circuit_name, e.circuit_place")


@st.cache_data(ttl=300)
def load_laps(sid, family="premier"):
    df = premier_q(f"SELECT {_LAPS_COLS}, {_LAPS_CTX} "
           "FROM laps l JOIN riders r ON l.rider_id = r.rider_id "
           "JOIN sessions s ON l.session_id = s.session_id "
           "JOIN events e ON s.event_id=e.event_id "
           "LEFT JOIN classifications c ON c.session_id=l.session_id AND c.rider_id=l.rider_id "
           "WHERE l.session_id = ? ORDER BY r.full_name, l.lap_number", [sid], family=family)
    if not df.empty:
        df["lap_sec"] = df["lap_time"].apply(lap_to_sec)
        for c in ["t1", "t2", "t3", "t4"]:
            df[c + "_sec"] = df[c].apply(lap_to_sec)
    return df


@st.cache_data(ttl=300)
def load_laps_multi(event_id=None, year=None, family="premier"):
    """Load laps across multiple sessions with context columns."""
    if event_id:
        df = premier_q(f"SELECT {_LAPS_COLS}, {_LAPS_CTX} "
               "FROM laps l JOIN riders r ON l.rider_id = r.rider_id "
               "JOIN sessions s ON l.session_id = s.session_id "
               "LEFT JOIN classifications c ON c.session_id=l.session_id AND c.rider_id=l.rider_id "
               "JOIN events e ON s.event_id = e.event_id "
               "WHERE s.event_id = ? "
               "ORDER BY r.full_name, s.session_date, l.lap_number", [event_id], family=family)
    elif year and year != "All":
        df = premier_q(f"SELECT {_LAPS_COLS}, {_LAPS_CTX} "
               "FROM laps l JOIN riders r ON l.rider_id = r.rider_id "
               "JOIN sessions s ON l.session_id = s.session_id "
               "LEFT JOIN classifications c ON c.session_id=l.session_id AND c.rider_id=l.rider_id "
               "JOIN events e ON s.event_id = e.event_id "
               "WHERE e.season_year = ? "
               "ORDER BY r.full_name, e.date_end, s.session_date, l.lap_number", [year], family=family)
    else:
        df = premier_q(f"SELECT {_LAPS_COLS}, {_LAPS_CTX} "
               "FROM laps l JOIN riders r ON l.rider_id = r.rider_id "
               "JOIN sessions s ON l.session_id = s.session_id "
               "LEFT JOIN classifications c ON c.session_id=l.session_id AND c.rider_id=l.rider_id "
               "JOIN events e ON s.event_id = e.event_id "
               "ORDER BY r.full_name, e.date_end, s.session_date, l.lap_number", family=family)
    if not df.empty:
        df["lap_sec"] = df["lap_time"].apply(lap_to_sec)
        for c in ["t1", "t2", "t3", "t4"]:
            df[c + "_sec"] = df[c].apply(lap_to_sec)
    return df


@st.cache_data(ttl=300)
def load_class(sid, yr, family="premier"):
    return premier_q("SELECT c.position, r.full_name AS rider, COALESCE(c.rider_number, r.number) AS num, c.rider_id, s.category, "
             "t.team_name, COALESCE(c.constructor_name, t.constructor) AS constructor, "
             "c.total_laps, c.time_text, c.gap_first, "
             "c.best_lap_time, c.top_speed, c.points, c.status, c.source_kind "
             "FROM classifications c JOIN riders r ON c.rider_id = r.rider_id "
             "JOIN sessions s ON c.session_id = s.session_id "
             "LEFT JOIN teams t ON c.team_id = t.team_id AND t.season_year = ? "
             "WHERE c.session_id = ? ORDER BY CASE WHEN c.position IS NULL THEN 1 ELSE 0 END, c.position",
             [yr, sid], family=family)


@st.cache_data(ttl=300)
def load_championship(year, family="premier", actual_class=None):
    if year < 1990:
        return pd.DataFrame()
    actual_filter = ""
    params = [year]
    if actual_class is not None:
        actual = canonical_category(actual_class)
        if actual not in CATEGORY_FAMILIES[family]:
            raise ValueError("Championship class does not belong to the selected category")
        actual_filter = " AND REPLACE(LTRIM(RTRIM(s.category)), N'™', N'')=?"
        params.append(actual)
    return premier_q(f"""
        SELECT e.short_name, e.date_end, r.full_name AS rider, cl.rider_id,
            SUM(cl.points) AS race_pts, COUNT(*) AS source_count
        FROM classifications cl
        JOIN sessions s ON cl.session_id = s.session_id
        JOIN events e ON s.event_id = e.event_id
        JOIN riders r ON cl.rider_id = r.rider_id
        WHERE e.season_year = ? AND s.session_type IN ('RAC', 'SPR'){actual_filter}
        GROUP BY e.short_name, e.date_end, r.full_name, cl.rider_id
        HAVING COUNT(cl.points) = COUNT(*)
        ORDER BY e.date_end
    """, params, family=family)


def championship_points(champ):
    events_order = champ.drop_duplicates("short_name").sort_values("date_end")["short_name"].tolist()
    points = champ.pivot_table(
        index="rider", columns="short_name", values="race_pts", aggfunc="sum", fill_value=0,
    )
    cumulative = points.reindex(columns=events_order).cumsum(axis=1)
    totals = cumulative.iloc[:, -1].sort_values(ascending=False)
    return events_order, cumulative, totals


@st.cache_data(ttl=300)
def load_official_standings(year, family="premier", actual_class=None):
    actual_filter = ""
    params = [year]
    if actual_class is not None:
        actual = canonical_category(actual_class)
        if actual not in CATEGORY_FAMILIES[family]:
            raise ValueError("Championship class does not belong to the selected category")
        actual_filter = " AND REPLACE(LTRIM(RTRIM(cs.category)), N'™', N'')=?"
        params.append(actual)
    standings = q(f"""
        SELECT cs.position, cs.rider_id, r.full_name AS rider, cs.points, cs.constructor_name AS constructor,
            cs.category, cs.constructor_id, cs.constructor_name, cs.source_json,
            cs.is_final, cs.source_url
        FROM championship_standings cs JOIN riders r ON r.rider_id=cs.rider_id
        WHERE cs.season_year=? AND {category_sql(family, 'cs.category')}{actual_filter}
        ORDER BY cs.is_final DESC, cs.position
    """, params)
    if not standings.empty and standings["is_final"].any():
        standings = standings[standings["is_final"].eq(True)]
    return standings


@st.cache_data(ttl=300)
def load_archive_finals(families, rider_id=None):
    rows = q(f"""
        SELECT cs.season_year, cs.category, cs.rider_id, r.full_name AS rider,
            cs.position, cs.points, cs.constructor_name AS constructor, cs.is_final, cs.source_url
        FROM championship_standings cs JOIN riders r ON r.rider_id=cs.rider_id
        WHERE cs.is_final=1 AND ({scope_predicate(families, 'cs.category')})
            {"AND cs.rider_id=?" if rider_id is not None else ""}
        ORDER BY cs.season_year, cs.category, cs.position
    """, [rider_id] if rider_id is not None else None)
    if not rows.empty:
        rows = rows[rows["is_final"].eq(True)].copy()
        rows["stored_category"] = rows["category"]
        rows["category"] = rows["category"].map(canonical_category)
    return rows


_title_artwork = {}
_number_artwork_credits = {}


def register_number_artwork_credit(rider_id, name, asset):
    key = (str(rider_id), asset["season"], asset["category"], asset["number"], asset["source_url"])
    _number_artwork_credits.setdefault(key, (name, asset))


def render_number_artwork_credits():
    if not _number_artwork_credits:
        return
    with st.container(key="number_artwork_credits"):
        st.divider()
        st.subheader(t("rider_number_credits"))
        for name, asset in _number_artwork_credits.values():
            st.caption(
                f'**{name}** · {t("rider_number_reference")}: {asset["season"]} · '
                f'{asset["category"]} · #{asset["number"]} · '
                f'[{t("rider_number_source")}]({asset["source_url"]})'
            )


def unique_rider_id(rows):
    if rows.empty or "rider_id" not in rows or rows["rider_id"].isna().any():
        return None
    identities = rows["rider_id"].astype(str).unique()
    return identities[0] if len(identities) == 1 and identities[0] else None


def title_number_artwork(rider_id):
    if rider_id is None:
        return None
    identity = str(rider_id)
    if identity not in _title_artwork:
        try:
            _title_artwork[identity] = read_identity_number(identity)
        except (OSError, ValueError, KeyError, TypeError) as error:
            st.error(t("rider_context_error", reason=str(error)))
            st.stop()
    return _title_artwork[identity]


def render_rider_heading(label, *rider_ids):
    artwork = [(identity, title_number_artwork(identity)) for identity in dict.fromkeys(rider_ids)]
    artwork = [(identity, result) for identity, result in artwork if result is not None]
    if not artwork:
        st.subheader(label)
        return
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        for _, (_, image) in artwork:
            st.image(image, width=72)
        with st.container():
            st.subheader(label)
    for identity, (asset, _) in artwork:
        register_number_artwork_credit(identity, label, asset)


def render_rider_chart(figure, *rider_ids, **chart_options):
    if figure.layout.title.text and any(title_number_artwork(identity) for identity in rider_ids):
        render_rider_heading(figure.layout.title.text, *rider_ids)
        figure.update_layout(title=None, margin=dict(t=30))
    return st.plotly_chart(figure, width="stretch", **chart_options)


def render_rider_identity(rider_id, name, year, categories):
    try:
        profile = read_enrichment(rider_id)["profile"]
        if profile and (
            profile["identity"]["method"] != "official_results_explicit_profile_uuid"
            or profile["identity"]["rider_id"] != rider_id
        ):
            raise ValueError("Rider enrichment has no verified results-ID link.")
        portrait = read_portrait(rider_id, year, categories)
        numbers = list_numbers(rider_id, year, categories)
    except (OSError, ValueError, KeyError, TypeError) as error:
        st.error(t("rider_context_error", reason=str(error)))
        st.stop()
    with st.container(border=True):
        image_column, facts_column = st.columns([1, 4], vertical_alignment="center")
        with image_column:
            if portrait:
                variant = max(portrait["display_derivatives"], key=lambda item: item["width_px"])
                st.image(str(Path(__file__).parent / variant["path"]), width=160)
            else:
                initials = "".join(part[0] for part in name.split()[:2]).upper()
                st.subheader(initials)
        with facts_column:
            render_rider_heading(name, rider_id)
            st.caption(t(
                "rider_identity_scope", season=year if year is not None else t("rider_all_seasons"),
                categories=", ".join(categories),
            ))
            if profile:
                biography = profile["biography"]
                if biography["birth_date"]:
                    st.write(f'**{t("rider_birth_date")}:** {biography["birth_date"]}')
                birthplace = ", ".join(filter(None, [biography["birth_city"], biography["birth_country"]]))
                if birthplace:
                    st.write(f'**{t("rider_birthplace")}:** {birthplace}')
                retrieved = profile["source"]["retrieved_at"][:10]
                if biography["height_cm"] is not None:
                    st.write(t("rider_reported_height", height=biography["height_cm"], date=retrieved))
                st.caption(
                    f'[{t("rider_biography_source")}]({profile["source"]["source_url"]}) · {retrieved}'
                )
        if portrait:
            st.caption(f'{portrait["season"]} · {portrait["category"]} · {portrait["team_name"]}')
            st.caption(t(
                "rider_portrait_credit", creator=portrait["rights"]["creator"],
                source=portrait["source_page"], license=portrait["rights"]["license_url"],
            ))
        if numbers:
            with st.expander(t("rider_number_artwork")):
                for asset, image in numbers:
                    st.image(image, width=120)
                    st.caption(f'{asset["season"]} · {asset["category"]} · #{asset["number"]}')
                    register_number_artwork_credit(rider_id, name, asset)


@st.cache_data(ttl=300)
def load_archive_availability(families):
    session_scope = scope_predicate(families, "s.category")
    return q(f"""
        SELECT cs.season_year, cs.category, COUNT(*) AS standings,
            0 AS classifications, 0 AS laps, 0 AS sectors
        FROM championship_standings cs
        WHERE {scope_predicate(families, 'cs.category')}
        GROUP BY cs.season_year, cs.category
        UNION ALL
        SELECT e.season_year, s.category, 0, COUNT(*), 0, 0
        FROM dbo.vw_effective_classifications c JOIN sessions s ON s.session_id=c.session_id
        JOIN events e ON e.event_id=s.event_id
        WHERE s.session_type='RAC' AND s.status='FINISHED' AND ({session_scope})
        GROUP BY e.season_year, s.category
        UNION ALL
        SELECT e.season_year, s.category, 0, 0, COUNT(*),
            COUNT(CASE WHEN l.t1 IS NOT NULL AND l.t2 IS NOT NULL
                AND l.t3 IS NOT NULL AND l.t4 IS NOT NULL THEN 1 END)
        FROM laps l JOIN sessions s ON s.session_id=l.session_id
        JOIN events e ON e.event_id=s.event_id
        WHERE s.status='FINISHED' AND ({session_scope})
        GROUP BY e.season_year, s.category
        UNION ALL
        SELECT e.season_year, s.category, 0, 0, 0, 0
        FROM sessions s JOIN events e ON e.event_id=s.event_id
        WHERE s.status='FINISHED' AND ({session_scope})
        GROUP BY e.season_year, s.category
    """)


def final_points_need_verification(standings):
    if standings.empty:
        return False
    finals = standings.loc[standings["is_final"].eq(True), ["position", "points"]].dropna()
    return official_points_inconsistent(finals.itertuples(index=False, name=None))


def official_standings_lifecycle(standings, year):
    fields = ["rider_id", "position", "points", "constructor_id", "constructor_name",
              "source_url", "source_json"]
    if standings.empty or not set([*fields, "category"]).issubset(standings.columns):
        return "unknown"
    required = ["rider_id", "position", "points", "source_url", "source_json"]
    if standings[required].isna().any().any():
        return "unknown"
    categories = standings["category"]
    if categories.isna().any() or categories.nunique() != 1:
        return "unknown"
    category = categories.iloc[0]
    if not isinstance(category, str) or not category.strip():
        return "unknown"
    try:
        from season_lifecycle import read_season_status, standings_digest

        result = read_season_status(get_conn(), int(year), category)
        status = result["status"]
        if status not in ("official_final", "unknown"):
            raise ValueError(f"Unsupported lifecycle status: {status}")
        if status == "official_final":
            raw = standings[fields].astype(object)
            rows = raw.where(pd.notna(raw), None).itertuples(index=False, name=None)
            if standings_digest(list(rows)) == result["evidence"]["standings_sha256"]:
                return "official_final"
        return "unknown"
    except (ImportError, pyodbc.Error, ValueError, KeyError, TypeError) as error:
        st.error(t("season_status_error", reason=str(error)))
        st.stop()


def show_official_standings(standings, year, correction=None, *, lifecycle_status=None):
    if lifecycle_status is None:
        lifecycle_status = official_standings_lifecycle(standings, year)
    if lifecycle_status not in ("official_final", "unknown"):
        st.error(t("season_status_error", reason=f"Unsupported lifecycle status: {lifecycle_status}"))
        st.stop()
    needs_verification = final_points_need_verification(standings)
    confirmed_final = lifecycle_status == "official_final"
    if season_activity_status(int(year)) == "ended":
        st.caption(t("season_ended"))
    st.subheader(t("official_final_standings" if confirmed_final else "official_unconfirmed_standings"))
    st.caption(t("season_finality_confirmed" if confirmed_final else "season_finality_unknown"))
    if not needs_verification and not correction:
        st.caption(t("official_standings_method"))
    if correction:
        st.caption(t("historical_points_1970_350"))
        st.caption(f'{t("alternative_standings_sources")}: {correction["source_url"]} · {correction["corroborating_url"]}')
    display = standings[["position", "rider", "points", "constructor"]].rename(columns={
        "position": t("position"), "rider": t("rider"),
        "points": t("points"),
        "constructor": t("constructor"),
    })
    if comparison_categories:
        display.insert(1, t("category"), standings["category"].map(canonical_category)
                       if "category" in standings else season_category(selected_category, int(year)))
    render_dataframe(display, source=standings.assign(season_year=int(year)), width="stretch", hide_index=True)
    for url in standings["source_url"].dropna().unique():
        st.caption(f"{t('standings_source')}: {url}")


def show_historical_standings(year, family="premier", actual_class=None):
    standings = load_official_standings(year, family, actual_class)
    if standings.empty or not standings["is_final"].all():
        if season_activity_status(int(year)) == "ended":
            st.caption(t("season_ended"))
        st.caption(t("historical_standings_method"))
        st.info(t("historical_standings_missing"))
        return
    if "rider_id" in standings.columns:
        rows, correction = corrected_standings(standings.to_dict("records"), year, family)
        if correction:
            lifecycle_status = official_standings_lifecycle(standings, year)
            standings = pd.DataFrame(rows)
            st.caption(t("historical_corrected_standings_method"))
            show_official_standings(standings, year, correction, lifecycle_status=lifecycle_status)
            return
    st.caption(t("historical_standings_method"))
    show_official_standings(standings, year)


def load_reliability_source_rows(years, family):
    placeholders = ",".join("?" * len(years))
    return premier_q(f"""
        SELECT e.season_year, r.full_name AS rider, cl.status,
            e.event_id, s.session_id, s.session_type, s.category, cl.rider_id,
            s.session_label, s.status AS session_status, cl.points, cl.source_kind,
            e.short_name, e.circuit_name, e.circuit_place
        FROM classifications cl
        JOIN sessions s ON cl.session_id = s.session_id
        JOIN events e ON s.event_id = e.event_id
        JOIN riders r ON cl.rider_id = r.rider_id
        WHERE e.season_year IN ({placeholders}) AND s.session_type = 'RAC'
    """, years, family=family)


def load_archive_source_rows(year, category, metric):
    if metric == "standings":
        return q("""
            SELECT cs.season_year, cs.category, cs.rider_id, r.full_name AS rider,
                cs.position, cs.points, cs.is_final, cs.source_url, cs.source_json,
                cs.constructor_id, cs.constructor_name
            FROM championship_standings cs
            LEFT JOIN riders r ON r.rider_id = cs.rider_id
            WHERE cs.season_year = ? AND REPLACE(LTRIM(RTRIM(cs.category)), N'™', N'') = ?
            ORDER BY cs.category, cs.rider_id
        """, [year, category])
    predicate = "e.season_year = ? AND REPLACE(LTRIM(RTRIM(s.category)), N'™', N'') = ? AND s.status = 'FINISHED'"
    if metric == "classifications":
        return q(f"""
            SELECT e.event_id, e.season_year, s.category, s.session_id, s.session_type,
                s.session_label, s.status AS session_status, c.rider_id, r.full_name AS rider,
                c.position, c.points, c.status, c.source_kind, e.short_name, e.circuit_name, e.circuit_place
            FROM dbo.vw_effective_classifications c
            JOIN sessions s ON s.session_id = c.session_id
            JOIN events e ON e.event_id = s.event_id
            LEFT JOIN riders r ON r.rider_id = c.rider_id
            WHERE {predicate} AND s.session_type = 'RAC'
            ORDER BY s.session_id, c.rider_id
        """, [year, category])
    if metric not in ("laps", "sectors"):
        raise ValueError("Unsupported archive source metric")
    sectors = (" AND l.t1 IS NOT NULL AND l.t2 IS NOT NULL AND l.t3 IS NOT NULL AND l.t4 IS NOT NULL"
               if metric == "sectors" else "")
    return q(f"""
        SELECT {_LAPS_COLS}, {_LAPS_CTX}, c.source_kind
        FROM laps l JOIN sessions s ON s.session_id = l.session_id
        JOIN events e ON e.event_id = s.event_id
        LEFT JOIN riders r ON r.rider_id = l.rider_id
        LEFT JOIN dbo.vw_effective_classifications c ON c.session_id = l.session_id AND c.rider_id = l.rider_id
        WHERE {predicate}{sectors}
        ORDER BY l.session_id, l.rider_id, l.lap_number
    """, [year, category])


def render_circuit_aggregate_sources(records, channels, scope):
    winners = records[records["position"].eq(1)].copy()
    first = winners.dropna(subset=["rider"]).groupby("season_year", sort=False).head(1).index
    winners["first_year_winner_input"] = winners.index.isin(first)
    known = winners[winners["constructor"].notna()]
    podiums = records[records["position"].isin([1, 2, 3])]
    choices = {"points": records, "winners": winners, "constructors": known, "podiums": podiums}
    labels = {
        "points": t("circuit_source_all_points"), "winners": t("circuit_source_all_winners"),
        "constructors": t("circuit_source_known_constructors"), "podiums": t("circuit_source_all_podiums"),
    }
    for constructor in known["constructor"].unique():
        group = json.dumps(["constructor", constructor])
        choices[group] = known.assign(segment_input=known["constructor"].eq(constructor))
        labels[group] = f"{t('constructor')} · {constructor}"
    for rider in podiums["rider"].dropna().unique():
        for position in (1, 2, 3):
            group = json.dumps(["podium", rider, position])
            choices[group] = podiums[podiums["rider"].eq(rider) & podiums["position"].eq(position)]
            labels[group] = f"{rider} · P{position}"
    for rider in records["rider"].dropna().unique():
        group = json.dumps(["points", rider])
        choices[group] = records[records["rider"].eq(rider)]
        labels[group] = f"{rider} · {t('points')}"
    if st.session_state.get("_circuit_aggregate_source_scope") != scope:
        st.session_state["circuit_aggregate_source_group"] = None
        st.session_state["_circuit_aggregate_source_scope"] = scope
        st.session_state["_circuit_aggregate_source_chart"] = {}
    chart_state = st.session_state.setdefault("_circuit_aggregate_source_chart", {})
    for channel, selection in channels:
        try:
            chosen = selected_chart_group(selection["selection"]["points"], choices)
        except ValueError as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
        if chosen is None:
            chart_state.pop(channel, None)
        elif chart_state.get(channel) != chosen:
            st.session_state["circuit_aggregate_source_group"] = chosen
            chart_state[channel] = chosen
    with st.expander(t("contributing_records"), expanded=True):
        st.caption(t("circuit_aggregate_source_method"))
        if st.session_state.get("circuit_aggregate_source_group") not in choices:
            st.session_state["circuit_aggregate_source_group"] = None
        chosen = st.selectbox(t("metric"), list(choices), index=None, key="circuit_aggregate_source_group",
                              format_func=labels.get)
        if chosen is not None:
            inputs = choices[chosen].copy()
            inputs["point_input"] = inputs["points"].notna()
            inputs["winner_input"] = inputs["position"].eq(1)
            inputs["podium_input"] = inputs["position"].isin([1, 2, 3])
            st.caption(t("contributing_record_count", count=len(inputs)))
            inputs = page_source_records(inputs, "circuit_aggregate_source_destination", scope=(scope, chosen))
            render_dataframe(inputs, hide_index=True, width="stretch")
            if not inputs.empty:
                render_session_actions(inputs, "circuit_aggregate_source_destination")


def coverage_source_choice(choices, metric, *, family, years=(), filter_label=False, label=None,
                           count=None, title):
    group = json.dumps([family, metric, list(years), filter_label, label])
    choices[group] = dict(metric=metric, family=family, years=tuple(years), filter_label=filter_label,
                          label=label, count=count, title=title)
    return group


def render_coverage_sources(choices, channels, key):
    scope = tuple(choices)
    if st.session_state.get(f"_{key}_scope") != scope:
        st.session_state[f"{key}_group"] = None
        st.session_state[f"_{key}_scope"] = scope
        st.session_state[f"_{key}_chart"] = {}
    chart_state = st.session_state.setdefault(f"_{key}_chart", {})
    for channel, selection in channels:
        try:
            chosen = selected_chart_group(selection["selection"]["points"], choices)
        except ValueError as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
        if chosen is None:
            chart_state.pop(channel, None)
        elif chart_state.get(channel) != chosen:
            st.session_state[f"{key}_group"] = chosen
            chart_state[channel] = chosen
    with st.expander(t("contributing_records"), expanded=True):
        st.caption(t("coverage_source_method"))
        if st.session_state.get(f"{key}_group") not in choices:
            st.session_state[f"{key}_group"] = None
        chosen = st.selectbox(t("metric"), list(choices), index=None, key=f"{key}_group",
                              format_func=lambda value: choices[value]["title"])
        if chosen is None:
            return
        source = choices[chosen]
        filters = {name: source[name] for name in ("years", "filter_label", "label")}
        sql, params, identity = coverage_source_sql(source["metric"], **filters)
        total = int(premier_q(sql, params, family=source["family"]).iloc[0]["source_total"])
        if source["count"] is not None and total != int(source["count"]):
            st.error(t("navigation_error", reason="Source count does not match the displayed coverage population"))
            st.stop()
        page_scope = (chosen, total)
        if st.session_state.get(f"_{key}_page_scope") != page_scope:
            st.session_state[f"{key}_page"] = 1
            st.session_state[f"_{key}_page_scope"] = page_scope
            for suffix in ("destination", "event", "event_class", "lap"):
                st.session_state.pop(f"{key}_{suffix}", None)
        pages = max(1, math.ceil(total / 50))
        if st.session_state.get(f"{key}_page") not in range(1, pages + 1):
            st.session_state[f"{key}_page"] = 1
        page = st.number_input(t("source_page"), min_value=1, max_value=pages,
                               key=f"{key}_page", step=1, disabled=pages == 1)
        st.caption(t("source_page_count", page=page, pages=pages, total=total))
        if not total:
            return
        sql, params, identity = coverage_source_sql(source["metric"], **filters, offset=(page - 1) * 50)
        records = premier_q(sql, params, family=source["family"])
        if (len(records) != min(50, total - (page - 1) * 50)
                or not records["source_total"].eq(total).all()
                or records[list(identity)].isna().any().any()
                or records.duplicated(list(identity)).any()):
            st.error(t("navigation_error", reason="Coverage source page has changed or has invalid physical identities"))
            st.stop()
        records = records.drop(columns="source_total")
        records.insert(0, "source_row", range((page - 1) * 50 + 1, (page - 1) * 50 + len(records) + 1))
        render_dataframe(records, hide_index=True, width="stretch")
        if "lap_number" in records:
            st.session_state[f"_{key}_lap_page_scope"] = (page_scope, page)
            render_lap_details(records, f"{key}_lap")
        elif "session_id" in records:
            if "rider_id" not in records:
                records = records.assign(rider_id=None)
            st.session_state[f"_{key}_destination_page_scope"] = (page_scope, page)
            render_session_actions(records, f"{key}_destination")
        elif "event_id" in records:
            events = {row.event_id: row for row in records.itertuples()}
            if st.session_state.get(f"{key}_event") not in events:
                st.session_state[f"{key}_event"] = None
            st.session_state[f"_{key}_event_page_scope"] = (page_scope, page)
            render_source_row_lookup(events, f"{key}_event")
            event = st.selectbox(t("grand_prix_label"), list(events), index=None, key=f"{key}_event",
                                 format_func=lambda value: f"{events[value].season_year} · {events[value].short_name} · {value}")
            if event is not None:
                record = events[event]
                classes = premier_q("SELECT DISTINCT category FROM sessions WHERE event_id=? ORDER BY category",
                                    [event], family=source["family"])["category"].tolist()
                class_key = f"{key}_event_class"
                if st.session_state.get(class_key) not in classes:
                    st.session_state[class_key] = None
                actual = st.selectbox(t("category"), classes, index=None, key=class_key)
                if actual is None:
                    return
                st.button(t("explore_season_report"), key=f"{key}_open_season", on_click=open_season_report,
                          args=(record.season_year, actual))
                st.button(t("open_circuit_report"), key=f"{key}_circuit", on_click=open_circuit_report,
                          args=(record.circuit_name, record.circuit_place, source["family"],
                                record.season_year, canonical_category(actual)))


def render_dominance_sources(champ, sources, family, channels):
    scope = (family, tuple((int(year), source["champion"]) for year, source in sources.items()))
    choices = {json.dumps([int(year), mode]): (int(year), mode)
               for year in sources for mode in ("standings", "rates", "all")}
    if st.session_state.get("_dominance_source_scope") != scope:
        st.session_state["dominance_source_year"] = None
        st.session_state["dominance_source_mode"] = "standings"
        st.session_state["_dominance_source_scope"] = scope
        st.session_state["_dominance_source_chart"] = {}
    chart_state = st.session_state.setdefault("_dominance_source_chart", {})
    for channel, selection in channels:
        try:
            chosen = selected_chart_group(selection["selection"]["points"], choices)
        except ValueError as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
        if chosen is None:
            chart_state.pop(channel, None)
        elif chart_state.get(channel) != chosen:
            st.session_state["dominance_source_year"], st.session_state["dominance_source_mode"] = choices[chosen]
            chart_state[channel] = chosen
    with st.expander(t("contributing_records"), expanded=True):
        st.caption(t("dominance_source_method"))
        if st.session_state.get("dominance_source_year") not in sources:
            st.session_state["dominance_source_year"] = None
        year = st.selectbox(t("season"), list(sources), index=None, key="dominance_source_year")
        modes = {"standings": t("dominance_source_standings"), "rates": t("champion_rates_title"),
                 "all": t("dominance_source_all")}
        mode = st.selectbox(t("metric"), list(modes), key="dominance_source_mode", format_func=modes.get)
        if year is None:
            return
        if mode == "standings":
            records = sources[year]["standings"]
            records = page_source_records(records, "dominance_source_standing",
                                          scope=(scope, year, mode),
                                          identity_columns=("season_year", "category", "rider_id"))
            render_dataframe(records, hide_index=True, width="stretch")
            if not records.empty:
                render_standing_actions(records, "dominance_source_standing")
            return
        parents = champ[champ["season_year"].eq(year)].copy()
        if mode == "rates":
            parents = parents[parents["rider"].eq(sources[year]["champion"])]
        st.caption(t("contributing_record_count", count=int(parents["races"].sum())))
        if parents.empty:
            return
        parents["rider_season_group_id"] = [
            json.dumps([int(row.season_year), None if pd.isna(row.rider) else row.rider])
            for row in parents.itertuples()
        ]
        records = load_efficiency_source_rows(parents, year, family, race_only=True)
        counts = records.groupby("rider_season_group_id").size()
        expected = parents.set_index("rider_season_group_id")["races"]
        if set(counts.index) != set(expected.index) or not counts.reindex(expected.index).eq(expected).all():
            st.error(t("navigation_error", reason="Source rows do not match original dominance SQL race counts"))
            st.stop()
        for row in parents.itertuples():
            members = records[records["rider_season_group_id"].eq(row.rider_season_group_id)]
            points = pd.to_numeric(members["points"])
            if (points.isna().any() or
                not math.isclose(float(points.sum()), float(row.pts), rel_tol=1e-12, abs_tol=1e-9) or
                members["position"].eq(1).sum() != row.wins or
                members["position"].le(3).sum() != row.podiums):
                st.error(t("navigation_error", reason="Source totals do not match original dominance SQL groups"))
                st.stop()
        records["win_input"] = records["position"].eq(1)
        records["podium_input"] = records["position"].le(3)
        champion_groups = parents.loc[parents["rider"].eq(sources[year]["champion"]), "rider_season_group_id"]
        records["champion_input"] = records["rider_season_group_id"].isin(champion_groups)
        records = page_source_records(records, "dominance_source_destination", scope=(scope, year, mode))
        render_dataframe(records, hide_index=True, width="stretch")
        if not records.empty:
            render_session_actions(records, "dominance_source_destination")


def load_bar_race_source_rows(groups, constructor, family):
    expression = "COALESCE(c.constructor_name,t.constructor)" if constructor else "r.full_name"
    rider_join = "LEFT JOIN" if constructor else "JOIN"
    team_join = "LEFT JOIN teams t ON c.team_id=t.team_id AND t.season_year=e.season_year" if constructor else ""
    frames = []
    for offset in range(0, len(groups), 300):
        batch = groups.iloc[offset:offset + 300]
        bindings = []
        for row in batch.itertuples():
            bindings.extend([row.source_group_id, int(row.season_year),
                             None if pd.isna(row.short_name) else row.short_name,
                             None if pd.isna(row.date_end) else str(row.date_end),
                             None if pd.isna(row.Item) else row.Item])
        values = ", ".join(["(" + ", ".join(["CAST(? AS nvarchar(max))"] * 5) + ")"] * len(batch))
        frames.append(premier_q(f"""
            SELECT g.source_group_id, e.season_year, e.event_id, s.category, s.session_id,
                c.rider_id, r.full_name AS rider, {expression} AS source_item,
                c.position, c.points, c.status, c.source_kind, s.session_type,
                s.session_label, s.status AS session_status, e.short_name, e.date_end,
                e.circuit_name, e.circuit_place
            FROM classifications c JOIN sessions s ON c.session_id=s.session_id
            JOIN events e ON s.event_id=e.event_id
            {rider_join} riders r ON c.rider_id=r.rider_id {team_join}
            JOIN (VALUES {values}) g(source_group_id,season_year,short_name,date_end,Item)
                ON e.season_year=g.season_year
                AND (e.short_name=g.short_name OR (e.short_name IS NULL AND g.short_name IS NULL))
                AND (e.date_end=g.date_end OR (e.date_end IS NULL AND g.date_end IS NULL))
                AND ({expression}=g.Item OR ({expression} IS NULL AND g.Item IS NULL))
            WHERE s.session_type IN ('RAC','SPR')
        """, bindings, family=family))
    return pd.concat(frames, ignore_index=True)


def render_bar_race_sources(cdata, sampled_gps, gp_to_idx, constructor, is_wins, family):
    scope = (family, constructor, is_wins, tuple(cdata["source_group_id"]), tuple(sampled_gps))
    frames = ["ranking", "start", *sampled_gps]
    items = ["all", *cdata["Item"].unique()]
    if st.session_state.get("_bar_race_source_scope") != scope:
        st.session_state["bar_race_source_frame"] = None
        st.session_state["bar_race_source_item"] = None
        st.session_state["_bar_race_source_scope"] = scope
    with st.expander(t("contributing_records"), expanded=True):
        st.caption(t("bar_race_source_method"))
        frame = st.selectbox(t("grand_prix_label"), frames, index=None, key="bar_race_source_frame",
                             format_func=lambda value: t("bar_race_source_all") if value == "ranking"
                             else t("bar_race_source_start") if value == "start" else value)
        item = st.selectbox(t("constructor") if constructor else t("rider"), items, index=None,
                            key="bar_race_source_item",
                            format_func=lambda value: t("bar_race_source_all_items") if value == "all" else value)
        if frame is not None and item is not None:
            selected = cdata.copy()
            if frame == "start":
                selected = selected.iloc[:0]
            elif frame != "ranking":
                selected = selected[selected["_gp_idx"].le(gp_to_idx[frame])]
            if item != "all":
                selected = selected[selected["Item"].eq(item)]
            st.caption(t("contributing_record_count", count=int(selected["source_count"].sum())))
            if selected.empty:
                return
            records = load_bar_race_source_rows(selected, constructor, family)
            counts = records.groupby("source_group_id").size()
            expected = selected.set_index("source_group_id")["source_count"]
            if set(counts.index) != set(expected.index) or not counts.reindex(expected.index).eq(expected).all():
                st.error(t("navigation_error", reason="Source rows do not match original animation SQL group counts"))
                st.stop()
            group_ids = records["source_group_id"]
            wins_by_group = (
                records["session_type"].eq("RAC") & records["position"].eq(1)
            ).groupby(group_ids, sort=False).sum()
            points_by_group = pd.to_numeric(records["points"]).groupby(
                group_ids, sort=False,
            ).sum(min_count=1)
            for row in selected.itertuples():
                wins = wins_by_group.loc[row.source_group_id]
                points = points_by_group.loc[row.source_group_id]
                if wins != row.wins or not (
                    (pd.isna(points) and pd.isna(row.pts)) or
                    (pd.notna(points) and pd.notna(row.pts)
                     and math.isclose(float(points), float(row.pts), rel_tol=1e-12, abs_tol=1e-9))
                ):
                    st.error(t("navigation_error", reason="Source totals do not match original animation SQL groups"))
                    st.stop()
            records["metric_input"] = (
                records["session_type"].eq("RAC") & records["position"].eq(1)
                if is_wins else records["points"].notna()
            )
            records = page_source_records(records, "bar_race_source_destination", scope=(scope, frame, item))
            render_dataframe(records, hide_index=True, width="stretch")
            if not records.empty:
                render_session_actions(records, "bar_race_source_destination")


def load_constructor_era_source_rows(groups, family):
    batches = []
    for offset in range(0, len(groups), 400):
        batch = groups.iloc[offset:offset + 400]
        bindings = []
        for row in batch.itertuples():
            bindings.extend([row.source_group_id, int(row.season_year), row.stored_category,
                             None if pd.isna(row.raw_constructor) else row.raw_constructor])
        values = ", ".join([
            "(CAST(? AS nvarchar(max)), CAST(? AS int), CAST(? AS nvarchar(max)), CAST(? AS nvarchar(max)))"
        ] * len(batch))
        batches.append(premier_q(f"""
            SELECT g.source_group_id, e.season_year, e.event_id, s.category,
                COALESCE(c.constructor_name,t.constructor) AS raw_constructor,
                s.session_id, c.rider_id, r.full_name AS rider, c.position, c.points,
                c.status, c.source_kind, s.session_type, s.session_label,
                s.status AS session_status, e.short_name, e.circuit_name, e.circuit_place
            FROM classifications c JOIN sessions s ON s.session_id=c.session_id
            JOIN events e ON e.event_id=s.event_id
            LEFT JOIN teams t ON t.team_id=c.team_id AND t.season_year=e.season_year
            LEFT JOIN riders r ON r.rider_id=c.rider_id
            JOIN (VALUES {values}) g(source_group_id,season_year,category,constructor)
                ON e.season_year=g.season_year AND s.category=g.category
                AND (COALESCE(c.constructor_name,t.constructor)=g.constructor OR
                     (COALESCE(c.constructor_name,t.constructor) IS NULL AND g.constructor IS NULL))
            WHERE s.session_type='RAC' AND s.status='FINISHED' AND c.position=1
        """, bindings, family=family))
    return pd.concat(batches, ignore_index=True)


def render_constructor_era_sources(victories, eras, top_n, family, selection):
    from archive_analytics import constructor_era_inputs

    parents = victories.assign(stored_category=victories["category"],
                               raw_constructor=victories["constructor"])
    parents["source_group_id"] = [
        json.dumps([int(row.season_year), row.category,
                    None if pd.isna(row.constructor) else row.constructor])
        for row in parents.itertuples()
    ]
    mapped = constructor_era_inputs(parents, top_n, t("constructor_unknown"), t("constructor_other"))
    choices = {"all": mapped}
    labels = {"all": t("constructor_era_source_all")}
    segments = {}
    for row in eras.itertuples():
        group = json.dumps([row.category, int(row.decade), row.constructor])
        segments[group] = row.constructor
        choices[group] = mapped[
            mapped["category"].eq(row.category) & mapped["decade"].eq(int(row.decade))
        ]
        labels[group] = f"{row.category} · {row.decade} · {row.constructor}"
    scope = (family, top_n, tuple(parents["source_group_id"]))
    if st.session_state.get("_constructor_era_source_scope") != scope:
        st.session_state["constructor_era_source_group"] = None
        st.session_state["_constructor_era_source_scope"] = scope
        st.session_state.pop("_constructor_era_source_chart", None)
    try:
        chosen = selected_chart_group(selection["selection"]["points"], choices, identity_index=1)
    except ValueError as error:
        st.error(t("navigation_error", reason=str(error)))
        st.stop()
    if chosen is None:
        st.session_state.pop("_constructor_era_source_chart", None)
    elif st.session_state.get("_constructor_era_source_chart") != chosen:
        st.session_state["constructor_era_source_group"] = chosen
        st.session_state["_constructor_era_source_chart"] = chosen
    with st.expander(t("contributing_records"), expanded=True):
        st.caption(t("constructor_era_source_method"))
        if st.session_state.get("constructor_era_source_group") not in choices:
            st.session_state["constructor_era_source_group"] = None
        chosen = st.selectbox(t("metric"), list(choices), index=None,
                              key="constructor_era_source_group", format_func=labels.get)
        if chosen is not None:
            selected = choices[chosen]
            records = load_constructor_era_source_rows(selected, family)
            counts = records.groupby("source_group_id").size()
            expected = selected.set_index("source_group_id")["wins"]
            if set(counts.index) != set(expected.index) or not counts.reindex(expected.index).eq(expected).all():
                st.error(t("navigation_error", reason="Source rows do not match the original SQL winner counts"))
                st.stop()
            records = records.merge(selected[["source_group_id", "constructor", "decade"]],
                                    on="source_group_id", validate="many_to_one")
            records["segment_input"] = True if chosen == "all" else records["constructor"].eq(segments[chosen])
            st.caption(t("contributing_record_count", count=len(records)))
            records = page_source_records(records, "constructor_era_source_destination", scope=(scope, chosen))
            render_dataframe(records, hide_index=True, width="stretch")
            if not records.empty:
                render_session_actions(records, "constructor_era_source_destination")


def year_group_source_ids(groups, kind, label):
    return [
        json.dumps([kind, int(row["season_year"]), None if pd.isna(row[label]) else row[label]])
        for _, row in groups.iterrows()
    ]


def load_year_group_source_rows(groups, kind, family):
    expression = {
        "team": "COALESCE(ta.canonical_name,t.team_name)",
        "constructor": "COALESCE(c.constructor_name,t.constructor)",
        "nationality": "r.nationality",
    }[kind]
    team_join = "" if kind == "nationality" else (
        "LEFT JOIN teams t ON c.team_id=t.team_id AND t.season_year=e.season_year"
    )
    alias_join = "LEFT JOIN team_aliases ta ON t.team_name=ta.team_name" if kind == "team" else ""
    predicate = "t.team_name IS NOT NULL" if kind == "team" else f"{expression} IS NOT NULL"
    session_types = "'RAC'" if kind == "nationality" else "'RAC','SPR'"
    batches = []
    for offset in range(0, len(groups), 400):
        batch = groups.iloc[offset:offset + 400]
        bindings = []
        for row in batch.itertuples():
            bindings.extend([row.source_group_id, int(row.season_year), row.source_label])
        values = ", ".join([
            "(CAST(? AS nvarchar(max)), CAST(? AS int), CAST(? AS nvarchar(max)))"
        ] * len(batch))
        batches.append(premier_q(f"""
            SELECT g.source_group_id, {expression} AS source_label, e.season_year, e.event_id,
                s.session_id, s.session_type, s.category, c.rider_id, r.full_name AS rider,
                c.position, c.points, c.status, c.source_kind, s.session_label,
                s.status AS session_status, e.short_name, e.circuit_name, e.circuit_place
            FROM classifications c JOIN sessions s ON c.session_id=s.session_id
            JOIN events e ON s.event_id=e.event_id JOIN riders r ON c.rider_id=r.rider_id
            {team_join} {alias_join}
            JOIN (VALUES {values}) g(source_group_id, season_year, label)
                ON e.season_year=g.season_year AND {expression}=g.label
            WHERE s.session_type IN ({session_types}) AND {predicate}
        """, bindings, family=family))
    return pd.concat(batches, ignore_index=True)


def validate_year_group_sources(records, parents, kind):
    counts = records.groupby("source_group_id").size()
    expected = parents.set_index("source_group_id")["source_count"]
    if set(counts.index) != set(expected.index) or not counts.reindex(expected.index).eq(expected).all():
        raise ValueError("Source rows do not match the original SQL group counts")
    for row in parents.itertuples():
        members = records[records["source_group_id"].eq(row.source_group_id)]
        known_points = pd.to_numeric(members["points"])
        points = known_points.sum(min_count=1)
        if kind == "constructor" and known_points.isna().any():
            points = np.nan
        expected_points = row.pts if kind == "nationality" else row.total_pts
        if not ((pd.isna(points) and pd.isna(expected_points)) or
                (pd.notna(points) and pd.notna(expected_points)
                 and math.isclose(float(points), float(expected_points), rel_tol=1e-12, abs_tol=1e-9))):
            raise ValueError("Source points do not match the original SQL group total")
        if members["rider_id"].nunique() != row.riders:
            raise ValueError("Source rider identities do not match the original SQL distinct count")
        race = members["session_type"].eq("RAC")
        if int((race & members["position"].eq(1)).sum()) != row.wins:
            raise ValueError("Source winners do not match the original SQL group count")
        if kind == "team" and int((race & members["position"].le(3)).sum()) != row.podiums:
            raise ValueError("Source podiums do not match the original SQL group count")
        if kind == "constructor" and int(race.sum()) != row.race_entries:
            raise ValueError("Source race entries do not match the original SQL group count")


def render_year_group_sources(parents, channels, kind, family, key):
    scope = (family, tuple(parents["source_group_id"]))
    if st.session_state.get(f"_{key}_scope") != scope:
        st.session_state[f"{key}_group"] = None
        st.session_state[f"_{key}_scope"] = scope
        st.session_state[f"_{key}_chart"] = {}
    choices = {"all": parents}
    labels = {"all": t("year_group_source_all")}
    for row in parents.itertuples():
        choices[row.source_group_id] = parents[parents["source_group_id"].eq(row.source_group_id)]
        labels[row.source_group_id] = f"{row.season_year} · {row.source_label}"
    for year, rows in parents.groupby("season_year"):
        group = "year:" + str(int(year))
        choices[group] = rows
        labels[group] = str(int(year))
    chart_state = st.session_state.setdefault(f"_{key}_chart", {})
    for channel, selection in channels:
        try:
            chosen = selected_chart_group(selection["selection"]["points"], choices)
        except ValueError as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
        if chosen is None:
            chart_state.pop(channel, None)
        elif chart_state.get(channel) != chosen:
            st.session_state[f"{key}_group"] = chosen
            chart_state[channel] = chosen
    if st.session_state.get(f"{key}_group") not in choices:
        st.session_state[f"{key}_group"] = None
    with st.expander(t("contributing_records"), expanded=True):
        st.caption(t("year_group_source_method"))
        chosen = st.selectbox(t("metric"), list(choices), index=None, key=f"{key}_group", format_func=labels.get)
        if chosen is not None:
            selected = choices[chosen]
            records = load_year_group_source_rows(selected, kind, family)
            try:
                validate_year_group_sources(records, selected, kind)
            except (TypeError, ValueError) as error:
                st.error(t("navigation_error", reason=str(error)))
                st.stop()
            records["win_input"] = records["session_type"].eq("RAC") & records["position"].eq(1)
            records["point_input"] = records["points"].notna()
            if kind == "team":
                records["podium_input"] = records["session_type"].eq("RAC") & records["position"].le(3)
            if kind == "constructor":
                records["race_entry_input"] = records["session_type"].eq("RAC")
            st.caption(t("contributing_record_count", count=len(records)))
            records = page_source_records(records, f"{key}_destination", scope=(scope, chosen))
            render_dataframe(records, hide_index=True, width="stretch")
            if not records.empty:
                render_session_actions(records, f"{key}_destination")


def load_pole_source_rows(groups, family):
    batches = []
    for offset in range(0, len(groups), 400):
        batch = groups.iloc[offset:offset + 400]
        bindings = []
        for row in batch.itertuples():
            bindings.extend([
                row.pole_group_id, int(row.season_year),
                None if pd.isna(row.rider) else row.rider,
                None if pd.isna(row.constructor) else row.constructor,
            ])
        values = ", ".join([
            "(CAST(? AS nvarchar(max)), CAST(? AS int), CAST(? AS nvarchar(max)), CAST(? AS nvarchar(max)))"
        ] * len(batch))
        batches.append(premier_q(f"""
            SELECT g.pole_group_id, e.season_year, e.event_id, s.session_id, s.session_type,
                s.session_number, s.category, c.rider_id, r.full_name AS rider,
                COALESCE(c.constructor_name, t.constructor) AS constructor, c.position, c.points, c.status,
                c.source_kind, s.session_label, s.status AS session_status,
                e.short_name, e.circuit_name, e.circuit_place
            FROM classifications c JOIN sessions s ON c.session_id=s.session_id
            JOIN events e ON s.event_id=e.event_id JOIN riders r ON c.rider_id=r.rider_id
            LEFT JOIN teams t ON c.team_id=t.team_id AND t.season_year=e.season_year
            JOIN (VALUES {values}) g(pole_group_id, season_year, rider, constructor)
                ON e.season_year=g.season_year
                AND (r.full_name=g.rider OR (r.full_name IS NULL AND g.rider IS NULL))
                AND (COALESCE(c.constructor_name,t.constructor)=g.constructor
                     OR (COALESCE(c.constructor_name,t.constructor) IS NULL AND g.constructor IS NULL))
            WHERE s.session_type='Q' AND c.position=1 AND s.session_number=2
                AND e.season_year >= {QUALIFYING_START.get(family, 3001)}
        """, bindings, family=family))
    return pd.concat(batches, ignore_index=True)


def load_dnf_source_rows(year, family):
    rows = premier_q("""
        SELECT e.season_year, cl.status, e.event_id, s.session_id, s.session_type,
            s.category, cl.rider_id, r.full_name AS rider, cl.points, cl.source_kind,
            s.session_label, s.status AS session_status, e.short_name, e.circuit_name, e.circuit_place
        FROM classifications cl JOIN sessions s ON cl.session_id = s.session_id
        JOIN events e ON s.event_id = e.event_id
        LEFT JOIN riders r ON cl.rider_id = r.rider_id
        WHERE e.season_year = ? AND s.session_type = 'RAC'
    """, [year], family=family)
    sessions = premier_q("""
        SELECT e.season_year, e.event_id, s.session_id, s.session_type, s.category,
            s.session_label, s.status AS session_status, e.short_name, e.circuit_name, e.circuit_place
        FROM sessions s JOIN events e ON s.event_id = e.event_id
        WHERE e.season_year = ? AND s.session_type = 'RAC'
    """, [year], family=family)
    return rows, sessions


def load_circuit_pace_source_rows(event_ids, year, rider, best_lap, family):
    placeholders = ",".join("?" * len(event_ids))
    return premier_q(f"""
        SELECT {_LAPS_COLS}, {_LAPS_CTX}, c.source_kind,
            MIN(l.lap_time) OVER () AS source_best_lap,
            COUNT(l.lap_time) OVER () AS source_time_count,
            CASE WHEN l.lap_time = ? THEN 1 ELSE 0 END AS minimum_input
        FROM laps l
        JOIN sessions s ON l.session_id = s.session_id
        JOIN events e ON s.event_id = e.event_id
        JOIN riders r ON l.rider_id = r.rider_id
        JOIN classifications c ON c.session_id = s.session_id AND c.rider_id = l.rider_id
        WHERE s.session_type = 'RAC' AND e.season_year = ? AND r.full_name = ?
            AND e.event_id IN ({placeholders}) AND c.position = 1 AND l.is_pit = 0
        ORDER BY l.session_id, l.rider_id, l.lap_number
    """, [best_lap, year, rider, *event_ids], family=family)


def load_circuit_speed_source_rows(event_ids, year, max_speed, family):
    placeholders = ",".join("?" * len(event_ids))
    return premier_q(f"""
        SELECT {_LAPS_COLS}, {_LAPS_CTX}, c.source_kind,
            MAX(l.speed_kmh) OVER () AS source_max_speed,
            AVG(l.speed_kmh) OVER () AS source_avg_speed,
            CASE WHEN l.speed_kmh = ? THEN 1 ELSE 0 END AS maximum_input
        FROM laps l
        JOIN sessions s ON l.session_id = s.session_id
        JOIN events e ON s.event_id = e.event_id
        LEFT JOIN riders r ON l.rider_id = r.rider_id
        LEFT JOIN classifications c ON c.session_id = s.session_id AND c.rider_id = l.rider_id
        WHERE s.session_type = 'RAC' AND e.season_year = ?
            AND e.event_id IN ({placeholders}) AND l.speed_kmh IS NOT NULL AND l.speed_kmh > 0
        ORDER BY l.session_id, l.rider_id, l.lap_number
    """, [max_speed, year, *event_ids], family=family)


@st.cache_data(ttl=300)
def load_qualifying_proxy(family="premier"):
    qualifying = premier_q("""
        SELECT e.event_id, e.season_year, s.category, s.session_number,
            c.rider_id, c.position
        FROM classifications c JOIN sessions s ON c.session_id=s.session_id
        JOIN events e ON e.event_id=s.event_id
        WHERE s.session_type='Q' AND s.status='FINISHED'
            AND s.session_number IN (1,2)
    """, family=family)
    races = premier_q("""
        SELECT e.event_id, e.season_year, e.short_name, s.category, s.session_id,
            s.session_type, c.rider_id, r.full_name AS rider, c.position AS finish_pos, c.status,
            s.session_label, s.status AS session_status, c.source_kind, c.points,
            e.circuit_name, e.circuit_place
        FROM classifications c JOIN sessions s ON c.session_id=s.session_id
        JOIN events e ON e.event_id=s.event_id JOIN riders r ON r.rider_id=c.rider_id
        WHERE s.session_type IN ('RAC','SPR') AND s.status='FINISHED'
    """, family=family)
    return qualifying_proxy(qualifying, races)


def clean_laps(df):
    if df.empty:
        return df
    v = df[
        df["lap_sec"].gt(0) & df["lap_sec"].lt(np.inf) & df["is_pit"].eq(False)
    ].copy()
    if v.empty:
        return v
    median = v.groupby("session_id")["lap_sec"].transform("median")
    return v[v["lap_sec"] < median * 1.15]


def race_elapsed(df):
    """Only contiguous, valid timing from lap one establishes elapsed time."""
    race = df.sort_values(["rider", "lap_number"]).copy()
    if race.empty:
        race["elapsed"] = pd.Series(dtype=float)
        return race
    race["lap_sec"] = pd.to_numeric(race["lap_sec"])
    groups = race.groupby("rider")
    previous = groups["lap_number"].shift().fillna(0)
    valid = (
        race["lap_number"].sub(previous).eq(1)
        & race["lap_sec"].lt(np.inf) & race["lap_sec"].gt(0)
        & ~race.duplicated(["rider", "lap_number"], keep=False)
    )
    complete = valid.groupby(race["rider"]).cummin()
    race["elapsed"] = groups["lap_sec"].cumsum().where(complete)
    return race.drop_duplicates(["rider", "lap_number"])


def reconstructed_positions(laps, classification):
    race = race_elapsed(laps)
    rows = []
    for lap, timing in race.groupby("lap_number"):
        if classification.empty or classification["total_laps"].isna().any():
            continue
        expected = classification.loc[classification["total_laps"] >= lap, "rider"]
        timing = timing[timing["rider"].isin(expected)]
        if expected.empty or set(timing["rider"]) != set(expected) or timing["elapsed"].isna().any():
            continue
        timing = timing[["rider", "lap_number", "elapsed"]].copy()
        timing["pos"] = timing["elapsed"].rank(method="min").astype(int)
        rows.append(timing)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(
        columns=["rider", "lap_number", "elapsed", "pos"]
    )


if sel_session is not None:
    laps_df = load_laps(sel_session.session_id, selected_category)
    class_df = load_class(sel_session.session_id, selected_year, selected_category)
    if class_df.empty:
        st.caption(t("official_classification_gap"))
    elif class_df["source_kind"].ne("official-api").any():
        st.caption(t("external_classification_rows"))
    clean = clean_laps(laps_df)
elif all_events or all_sessions:
    # "All" mode — load laps with context columns
    if all_events:
        laps_df = load_laps_multi(event_id=None, year=None if all_years else selected_year,
                                  family=selected_category)
    else:  # all_sessions for a single event
        laps_df = load_laps_multi(event_id=event.event_id, family=selected_category)
    clean = clean_laps(laps_df)
    class_df = pd.DataFrame()
else:
    laps_df = clean = class_df = pd.DataFrame()

has_context = "gp" in laps_df.columns if not laps_df.empty else False
linked_session = st.session_state.get("_linked_session_scope")
if linked_session and (sel_session is None or str(sel_session.session_id) != linked_session):
    for key in ("_linked_session_scope", "_requested_rider_ids", "_requested_highlight"):
        st.session_state.pop(key, None)
if "_requested_rider_ids" in st.session_state and not laps_df.empty:
    requested = st.session_state["_requested_rider_ids"]
    laps_df = laps_df[laps_df["rider_id"].astype(str).isin(requested)]
    clean = clean[clean["rider_id"].astype(str).isin(requested)]
    if laps_df.groupby("rider")["rider_id"].nunique().gt(1).any():
        st.error(t("navigation_error", reason="Selected riders share a name; this timing report cannot distinguish them"))
        st.stop()
highlight = st.session_state.get("_requested_highlight")
if highlight and not class_df.empty:
    focused = class_df[class_df["rider_id"].astype(str).eq(highlight)]
    if focused.empty:
        st.error(t("navigation_error", reason="Highlighted rider has no classification in this session"))
        st.stop()
    with st.expander(t("selected_record"), expanded=True):
        render_dataframe(focused, hide_index=True, width="stretch")

if comparison_categories and len(comparison_categories) > 1:
    comparisons = []
    comparison_sources = {}
    for family in comparison_categories:
        counts = premier_q("""
            SELECT e.season_year AS Year, COUNT(DISTINCT s.session_id) AS Sessions,
                COUNT(DISTINCT CASE WHEN s.session_type = 'RAC' THEN s.session_id END) AS Races
            FROM sessions s JOIN events e ON e.event_id = s.event_id
            GROUP BY e.season_year ORDER BY e.season_year
        """, family=family)
        counts = with_season_category(counts, "Year", family)
        counts = counts.rename(columns={t("category"): "Category"})
        counts["_coverage_source"] = [
            coverage_source_choice(
                comparison_sources, "races", family=family, years=(int(row.Year),),
                count=row.Races, title=f"{row.Category} · {row.Year} · {t('imported_race_sessions')}",
            ) for row in counts.itertuples()
        ]
        for row in counts.itertuples():
            coverage_source_choice(
                comparison_sources, "sessions", family=family, years=(int(row.Year),),
                count=row.Sessions, title=f"{row.Category} · {row.Year} · {t('home_sessions_count')}",
            )
        comparisons.append(counts)
    counts = pd.concat(comparisons, ignore_index=True)
    st.subheader(t("category_comparison"))
    st.caption(t("category_comparison_help", category=category_label(selected_category)))
    if not counts.empty:
        counts["Year"] = counts["Year"].astype(str)
        comparison_selection = st.plotly_chart(
            px.bar(counts, x="Year", y="Races", color="Category", barmode="group",
                   custom_data=["_coverage_source"],
                   labels={"Races": t("imported_race_sessions"), "Category": t("category")}),
            width="stretch", key="comparison_coverage_chart", on_select="rerun", selection_mode="points",
        )
        render_dataframe(counts.drop(columns="_coverage_source").rename(columns={
            "Year": t("year"), "Category": t("category"),
            "Sessions": t("home_sessions_count"), "Races": t("imported_race_sessions"),
        }), hide_index=True, width="stretch")
        render_coverage_sources(comparison_sources, [("races", comparison_selection)], "comparison_coverage_source")


# =====================================================================
# 🏠 HOME — Championship overview and database coverage
# =====================================================================
if viz == "🏠 Home":
    if home_view == "home_championship":
        st.subheader(t("home_championship_title", year=selected_year,
                       category=season_category(selected_category, selected_year)))
        if selected_year < 1990:
            show_historical_standings(selected_year, selected_category)
            st.stop()
        official = load_official_standings(selected_year, selected_category)
        if final_points_need_verification(official):
            show_official_standings(official, selected_year)
            st.stop()
        champ = load_championship(selected_year, selected_category)
        if champ.empty:
            if not official.empty:
                show_official_standings(official, selected_year)
                st.button(t("home_explore_championship"), key="home_open_championship", type="primary", width="stretch",
                          on_click=open_championship, args=(selected_year,))
                st.stop()
            if season_activity_status(int(selected_year)) == "ended":
                st.caption(t("season_ended"))
            st.info(t("no_race_sprint_data_for_year", year=selected_year))
            st.caption(t("data_source"))
            st.stop()

        events_order, cumulative, totals = championship_points(champ)
        ranks = totals.rank(ascending=False, method="min").astype(int)
        if not official.empty:
            totals = official.set_index("rider")["points"]
            ranks = official.set_index("rider")["position"]
        last_round = champ[champ["short_name"] == events_order[-1]].iloc[0]
        through_date = pd.to_datetime(last_round.date_end).date().isoformat()
        st.caption(t("home_championship_through", gp=events_order[-1], date=through_date))
        for column, (rider, points) in zip(st.columns(3), totals.head(3).items()):
            with column:
                with st.container(border=True):
                    st.caption(f"P{ranks[rider]}")
                    identity_rows = official if not official.empty else champ
                    render_rider_heading(rider, unique_rider_id(identity_rows[identity_rows["rider"].eq(rider)]))
                    st.metric(t("points"), f"{points:g}")
                    st.caption(t("home_points_behind", points=f"{totals.iloc[0] - points:g}"))
                    rider_id = unique_rider_id(identity_rows[identity_rows["rider"].eq(rider)])
                    if rider_id:
                        st.button(t("open_rider_report"), key=f"home_rider_{rider_id}",
                                  on_click=open_rider_report,
                                  args=(rider_id, selected_year, season_category(selected_category, selected_year)))

        st.caption(t("home_rounds_imported", count=len(events_order)))
        standings = pd.DataFrame({
            t("position"): ranks,
            t("rider"): totals.index,
            t("points"): totals.values,
            t("home_gap_to_leader"): totals.iloc[0] - totals.values,
        }).reset_index(drop=True)
        table_column, chart_column = st.columns([1, 1.5])
        with table_column:
            if not official.empty:
                show_official_standings(official, selected_year)
            else:
                if season_activity_status(int(selected_year)) == "ended":
                    st.caption(t("season_ended"))
                st.subheader(t("current_standings"))
                render_dataframe(
                    standings, width="stretch", hide_index=True,
                    height=min(550, 38 + 35 * len(standings)),
                )
        with chart_column:
            st.subheader(t("home_title_race"))
            top_riders = totals.head(5).index.intersection(cumulative.index, sort=False)
            progress = cumulative.loc[top_riders].T.rename_axis("event").reset_index()
            progress = progress.melt(id_vars="event", var_name="rider", value_name="points")
            parent_groups = championship_parent_groups(champ)
            home_source_scope = (selected_year, selected_category, tuple(parent_groups["championship_input_group_id"]))
            if st.session_state.get("_home_championship_source_scope") != home_source_scope:
                for key in ("home_championship_source_rider", "home_championship_source_gp",
                            "home_championship_source_metric", "_home_championship_source_chart"):
                    st.session_state.pop(key, None)
                st.session_state["_home_championship_source_scope"] = home_source_scope
            progress["_source_group"] = [
                json.dumps([row.rider, json.dumps(None if pd.isna(row.event) else row.event)])
                for row in progress.itertuples()
            ]
            fig = px.line(
                progress, x="event", y="points", color="rider", markers=True,
                labels={"event": t("grand_prix_label"), "points": t("points"), "rider": t("rider")},
                category_orders={"event": events_order}, custom_data=["_source_group"],
            )
            fig.update_layout(height=420, hovermode="x unified")
            selection = st.plotly_chart(
                fig, width="stretch", key=f"home_championship_progress_{home_source_scope}",
                on_select="rerun", selection_mode="points",
            )
        choices = {
            row["_source_group"]: (row.rider, json.dumps(None if pd.isna(row.event) else row.event))
            for _, row in progress.iterrows()
        }
        try:
            selected = selected_chart_group(selection["selection"]["points"], choices)
        except ValueError as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
        if selected is None:
            st.session_state.pop("_home_championship_source_chart", None)
        elif st.session_state.get("_home_championship_source_chart") != selected:
            source_rider, source_gp = choices[selected]
            st.session_state["home_championship_source_rider"] = source_rider
            st.session_state["home_championship_source_gp"] = source_gp
            st.session_state["_home_championship_source_chart"] = selected
        render_championship_source_inputs(
            parent_groups, cumulative, events_order, year=selected_year, family=selected_category,
            actual_class=None, scope=home_source_scope, key="home_championship_source", ranks=False,
        )
        st.caption(t("home_championship_method"))
        st.button(
            t("home_explore_championship"), key="home_open_championship", type="primary", width="stretch",
            on_click=open_championship, args=(selected_year,),
        )
        st.divider()
        st.caption(t("home_loaded_note"))
        st.caption(t("data_source"))
        render_number_artwork_credits()
        st.stop()

    st.header(t("home_title"))

    stats = premier_q("""
        SELECT
            (SELECT COUNT(*) FROM events e WHERE EXISTS
                (SELECT 1 FROM sessions s WHERE s.event_id = e.event_id)) AS n_events,
            (SELECT COUNT(*) FROM sessions) AS n_sessions,
            (SELECT COUNT(*) FROM classifications c JOIN sessions s ON c.session_id = s.session_id) AS n_classifications,
            (SELECT COUNT(*) FROM laps l JOIN sessions s ON l.session_id = s.session_id) AS n_laps,
            (SELECT COUNT(DISTINCT rider_id) FROM (
                SELECT c.rider_id FROM classifications c JOIN sessions s ON c.session_id = s.session_id
                UNION SELECT l.rider_id FROM laps l JOIN sessions s ON l.session_id = s.session_id
            ) participants) AS n_riders,
            (SELECT COUNT(*) FROM teams t WHERE EXISTS (
                SELECT 1 FROM classifications c JOIN sessions s ON c.session_id = s.session_id
                JOIN events e ON s.event_id = e.event_id
                WHERE c.team_id = t.team_id AND e.season_year = t.season_year)) AS n_teams,
            (SELECT COUNT(DISTINCT season_year) FROM events e WHERE EXISTS
                (SELECT 1 FROM sessions s WHERE s.event_id = e.event_id)) AS n_seasons,
            (SELECT MIN(season_year) FROM events e WHERE EXISTS
                (SELECT 1 FROM sessions s WHERE s.event_id = e.event_id)) AS min_year,
            (SELECT MAX(season_year) FROM events e WHERE EXISTS
                (SELECT 1 FROM sessions s WHERE s.event_id = e.event_id)) AS max_year,
            (SELECT COUNT(DISTINCT circuit_name) FROM events e WHERE EXISTS
                (SELECT 1 FROM sessions s WHERE s.event_id = e.event_id)) AS n_circuits,
            (SELECT COUNT(DISTINCT country_name) FROM events e WHERE EXISTS
                (SELECT 1 FROM sessions s WHERE s.event_id = e.event_id)) AS n_countries
    """)
    s = stats.iloc[0]
    if not s.n_sessions:
        st.info(t("no_sessions"))
        st.caption(t("classification_sources"))
        st.stop()

    st.subheader(t("home_seasons_subheader", min_year=int(s.min_year), max_year=int(s.max_year)))

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric(t("metric_seasons"), int(s.n_seasons))
    c2.metric(t("home_gp_count"), int(s.n_events))
    c3.metric(t("home_sessions_count"), int(s.n_sessions))
    c4.metric(t("home_riders_count"), int(s.n_riders))
    c5.metric(t("home_laps_count"), f"{int(s.n_laps):,}")
    c6.metric(t("home_circuits_count"), int(s.n_circuits))
    coverage_sources = {}
    coverage_channels = []
    for metric, count, title in [
        ("events", s.n_events, t("home_gp_count")), ("sessions", s.n_sessions, t("home_sessions_count")),
        ("classifications", s.n_classifications, t("classifications")), ("laps", s.n_laps, t("home_laps_count")),
        ("participants", s.n_riders, t("home_riders_count")), ("teams", s.n_teams, t("team")),
        ("seasons", s.n_seasons, t("metric_seasons")), ("circuits", s.n_circuits, t("home_circuits_count")),
        ("countries", s.n_countries, t("countries_visited")),
    ]:
        coverage_source_choice(coverage_sources, metric, family=selected_category, count=count, title=title)

    st.divider()

    # Events per season
    col_left, col_right = st.columns(2)

    with col_left:
        st.subheader(t("races_per_season"))
        evts_yr = premier_q(
            "SELECT season_year AS Year, COUNT(*) AS Events FROM events WHERE EXISTS "
            "(SELECT 1 FROM sessions s WHERE s.event_id = events.event_id) "
            "GROUP BY season_year ORDER BY season_year"
        )
        evts_yr["Year"] = evts_yr["Year"].astype(str)
        evts_yr["_coverage_source"] = [
            coverage_source_choice(coverage_sources, "events", family=selected_category, years=(int(row.Year),),
                                   count=row.Events, title=f"{row.Year} · {t('home_gp_count')}")
            for row in evts_yr.itertuples()
        ]
        fig = px.bar(evts_yr, x="Year", y="Events", text="Events",
                     custom_data=["_coverage_source"],
                     color="Events", color_continuous_scale="Blues")
        fig.update_layout(height=350, coloraxis_showscale=False,
                          yaxis=dict(range=[0, evts_yr["Events"].max() * 1.2]))
        fig.update_traces(textposition="outside")
        coverage_channels.append(("events", st.plotly_chart(
            fig, width="stretch", key="home_coverage_events", on_select="rerun", selection_mode="points",
        )))
        st.caption(t("races_coverage_explanation"))

    with col_right:
        st.subheader(t("laps_per_season"))
        data_cov = premier_q("""
            SELECT e.season_year AS Year, COUNT(*) AS Laps,
                SUM(CASE WHEN l.t1 IS NOT NULL THEN 1 ELSE 0 END) AS With_Sectors
            FROM laps l JOIN sessions s ON l.session_id = s.session_id
            JOIN events e ON s.event_id = e.event_id
            GROUP BY e.season_year ORDER BY e.season_year
        """)
        data_cov["Year"] = data_cov["Year"].astype(str)
        data_cov["No Sectors"] = data_cov["Laps"] - data_cov["With_Sectors"]
        lap_choices = {metric: [
            coverage_source_choice(
                coverage_sources, metric, family=selected_category, years=(int(row["Year"]),),
                count=row[column], title=f"{row['Year']} · {title}",
            ) for _, row in data_cov.iterrows()
        ] for metric, column, title in [
            ("laps", "Laps", t("lap_entries")), ("sectors_t1", "With_Sectors", t("coverage_source_t1")),
            ("without_t1", "No Sectors", t("coverage_source_without_t1")),
        ]}
        fig = px.bar(data_cov, x="Year",
                     y=["With_Sectors", "No Sectors"],
                     title=t("laps_sector_per_season"),
                     labels={"value": t("lap_entries"), "variable": ""},
                     color_discrete_map={"With_Sectors": "#2ecc71", "No Sectors": "#e0e0e0"},
                     barmode="stack")
        fig.update_layout(height=350,
                          yaxis=dict(range=[0, max(1, data_cov["Laps"].max()) * 1.2]
                                     if not data_cov.empty else [0, 1]),
                          legend=dict(orientation="h", yanchor="bottom", y=1.02))
        for trace in fig.data:
            trace.customdata = [[group] for group in lap_choices[
                "sectors_t1" if trace.name == "With_Sectors" else "without_t1"
            ]]
        # Add text labels for total laps
        fig.add_trace(go.Scatter(
            x=data_cov["Year"], y=data_cov["Laps"],
            mode="text", text=data_cov["Laps"].astype(str),
            textposition="top center", textfont=dict(size=10),
            showlegend=False,
            customdata=[[group] for group in lap_choices["laps"]],
        ))
        coverage_channels.append(("laps", st.plotly_chart(
            fig, width="stretch", key="home_coverage_laps", on_select="rerun", selection_mode="points",
        )))
        st.caption(t("laps_coverage_explanation"))

    st.divider()

    col_a, col_b = st.columns(2)

    with col_a:
        st.subheader(t("top_riders_wins"))
        wins = premier_q("""
            SELECT TOP 10 r.full_name AS Rider, COUNT(*) AS Wins
            FROM classifications c
            JOIN sessions s ON c.session_id = s.session_id
            JOIN riders r ON c.rider_id = r.rider_id
            WHERE s.session_type = 'RAC' AND c.position = 1
            GROUP BY r.full_name ORDER BY Wins DESC
        """)
        if not wins.empty:
            wins["_coverage_source"] = [
                coverage_source_choice(
                    coverage_sources, "rider_wins", family=selected_category, filter_label=True,
                    label=None if pd.isna(row.Rider) else row.Rider, count=row.Wins,
                    title=f"{row.Rider} · {t('wins')}",
                ) for row in wins.itertuples()
            ]
            coverage_source_choice(coverage_sources, "rider_wins", family=selected_category,
                                   title=t("coverage_source_ranking"))
            fig = px.bar(wins, x="Rider", y="Wins", text="Wins",
                         custom_data=["_coverage_source"],
                         color="Wins", color_continuous_scale="YlOrRd")
            fig.update_layout(height=350, coloraxis_showscale=False, xaxis_tickangle=-45,
                              yaxis=dict(range=[0, wins["Wins"].max() * 1.2]))
            fig.update_traces(textposition="outside")
            coverage_channels.append(("rider_wins", st.plotly_chart(
                fig, width="stretch", key="home_coverage_rider_wins", on_select="rerun", selection_mode="points",
            )))

    with col_b:
        st.subheader(t("constructors_wins"))
        const_wins = premier_q("""
            SELECT COALESCE(c.constructor_name, t.constructor) AS Constructor, COUNT(*) AS Wins
            FROM classifications c
            JOIN sessions s ON c.session_id = s.session_id
            JOIN events e ON s.event_id = e.event_id
            LEFT JOIN teams t ON c.team_id = t.team_id AND t.season_year = e.season_year
            WHERE s.session_type = 'RAC' AND c.position = 1
                AND COALESCE(c.constructor_name, t.constructor) IS NOT NULL
            GROUP BY COALESCE(c.constructor_name, t.constructor) ORDER BY Wins DESC
        """)
        if not const_wins.empty:
            const_wins["_coverage_source"] = [
                coverage_source_choice(
                    coverage_sources, "constructor_wins", family=selected_category, filter_label=True,
                    label=row.Constructor, count=row.Wins, title=f"{row.Constructor} · {t('wins')}",
                ) for row in const_wins.itertuples()
            ]
            coverage_source_choice(coverage_sources, "constructor_wins", family=selected_category,
                                   count=const_wins["Wins"].sum(), title=t("constructors_wins"))
            fig = px.pie(const_wins, values="Wins", names="Constructor",
                         custom_data=["_coverage_source"],
                         color_discrete_sequence=px.colors.qualitative.Set2)
            fig.update_layout(height=350)
            coverage_channels.append(("constructor_wins", st.plotly_chart(
                fig, width="stretch", key="home_coverage_constructor_wins",
                on_select="rerun", selection_mode="points",
            )))

    st.divider()

    col_x, col_y = st.columns(2)

    with col_x:
        st.subheader(t("countries_visited"))
        countries = premier_q("""
            SELECT country_name AS Country, season_year AS Year, COUNT(*) AS Races
            FROM events WHERE EXISTS (SELECT 1 FROM sessions s WHERE s.event_id = events.event_id)
            GROUP BY country_name, season_year ORDER BY Races DESC
        """)
        countries = with_season_category(countries, "Year", selected_category)
        for (country, category), rows in countries.groupby(["Country", t("category")], dropna=False):
            coverage_source_choice(
                coverage_sources, "country_events", family=selected_category,
                years=tuple(sorted(int(year) for year in rows["Year"].unique())), filter_label=True,
                label=None if pd.isna(country) else country, count=rows["Races"].sum(),
                title=f"{country} · {category} · {t('home_gp_count')}",
            )
        countries = countries.groupby(["Country", t("category")], dropna=False)["Races"].sum().reset_index()
        countries = countries.sort_values("Races", ascending=False)
        render_dataframe(countries, width="stretch", hide_index=True, height=300)

    with col_y:
        st.subheader(t("sessions_by_type"))
        sess_types = premier_q("""
            SELECT session_type AS Type,
                CASE session_type
                    WHEN 'FP' THEN 'Free Practice'
                    WHEN 'P' THEN 'Practice'
                    WHEN 'PR' THEN 'Practice'
                    WHEN 'Q' THEN 'Qualifying'
                    WHEN 'SPR' THEN 'Sprint Race'
                    WHEN 'WUP' THEN 'Warm Up'
                    WHEN 'RAC' THEN 'Race'
                    ELSE session_type
                END AS Label,
                COUNT(*) AS Count
            FROM sessions GROUP BY session_type ORDER BY Count DESC
        """)
        sess_types["_coverage_source"] = [
            coverage_source_choice(
                coverage_sources, "sessions", family=selected_category, filter_label=True,
                label=None if pd.isna(row.Type) else row.Type, count=row.Count,
                title=f"{row.Type} · {t('home_sessions_count')}",
            ) for row in sess_types.itertuples()
        ]
        fig = px.bar(sess_types, x="Label", y="Count", text="Count",
                     custom_data=["_coverage_source"],
                     color="Label", color_discrete_sequence=px.colors.qualitative.Pastel)
        fig.update_layout(height=300, showlegend=False,
                          yaxis=dict(range=[0, sess_types["Count"].max() * 1.2]))
        fig.update_traces(textposition="outside")
        coverage_channels.append(("session_types", st.plotly_chart(
            fig, width="stretch", key="home_coverage_session_types", on_select="rerun", selection_mode="points",
        )))
        st.markdown(t("session_types_explainer"))

    st.divider()

    # --- Data Quality ---
    st.subheader(t("data_quality_title"))
    st.caption(t("data_quality_caption"))
    st.caption(t("classification_sources"))
    st.caption(t("timing_validity_diagnostic"))
    st.subheader(t("archive_availability_title"))
    st.caption(t("archive_availability_method"))
    availability = load_archive_availability(tuple(comparison_categories or [selected_category]))
    if availability.empty:
        st.info(t("no_data"))
    else:
        availability_metric = st.radio(
            t("metric"), ["standings", "classifications", "laps", "sectors"],
            format_func=lambda value: t("archive_metric_" + value),
            horizontal=True, key="archive_availability_metric",
        )
        matrix = archive_availability(availability, availability_metric)
        fig = go.Figure(go.Heatmap(
            x=matrix.columns.tolist(), y=matrix.index.tolist(),
            z=matrix.gt(0).astype(int).values, customdata=matrix.values,
            zmin=0, zmax=1,
            colorscale=[[0, "#e5e7eb"], [0.499, "#e5e7eb"], [0.5, "#16816a"], [1, "#16816a"]],
            colorbar=dict(tickvals=[0, 1], ticktext=[t("archive_no_rows"), t("archive_rows_stored")]),
            hovertemplate="%{y} · %{x}<br>%{customdata:,.0f}<extra></extra>",
        ))
        fig.update_layout(
            title=t("archive_metric_" + availability_metric), height=max(300, len(matrix) * 45),
            xaxis=dict(title=t("year"), tickformat="d"), yaxis=dict(title=t("category")),
        )
        st.plotly_chart(fig, width="stretch")

        with st.expander(t("archive_source_inputs"), expanded=True):
            st.caption(t("archive_source_method"))
            if st.session_state.get("archive_source_class") not in matrix.index:
                st.session_state["archive_source_class"] = None
            source_class = st.selectbox(
                t("category"), matrix.index.tolist(), index=None, key="archive_source_class",
            )
            if st.session_state.get("archive_source_year") not in matrix.columns:
                st.session_state["archive_source_year"] = None
            source_year = st.selectbox(
                t("season"), matrix.columns.astype(int).tolist(), index=None, key="archive_source_year",
            )
            if source_class is not None and source_year is not None:
                records = load_archive_source_rows(source_year, source_class, availability_metric)
                if len(records) != matrix.loc[source_class, source_year]:
                    st.error(t("navigation_error", reason="Archive source rows do not match the displayed cell count"))
                    st.stop()
                source_scope = (tuple(comparison_categories or [selected_category]),
                                availability_metric, source_class, source_year)
                if availability_metric in ("laps", "sectors"):
                    render_lap_sources(
                        records, "archive_source_lap", scope=source_scope,
                        caption=t("archive_source_method"), expanded=True,
                    )
                else:
                    st.caption(t("contributing_record_count", count=len(records)))
                    records = page_source_records(
                        records, "archive_source_destination", scope=source_scope,
                        identity_columns=("season_year", "category", "rider_id") if availability_metric == "standings"
                        else ("session_id", "rider_id"),
                    )
                    render_dataframe(records, hide_index=True, width="stretch")
                    if not records.empty and availability_metric == "classifications":
                        render_session_actions(records, "archive_source_destination")
                    elif not records.empty:
                        render_standing_actions(records, "archive_source")

    excluded_categories = q(
        "SELECT DISTINCT category FROM sessions WHERE category IS NULL OR NOT ("
        + " OR ".join(f"({category_sql(family)})" for family in CATEGORY_FAMILIES) + ")"
    )
    if not excluded_categories.empty:
        st.warning(t("excluded_categories", categories=", ".join(
            excluded_categories["category"].fillna("?").astype(str)
        )))
    official_scores = q(f"""
        SELECT cs.season_year, cs.category, cs.position, cs.points, cs.is_final,
            r.full_name AS rider, cs.source_url
        FROM championship_standings cs JOIN riders r ON r.rider_id = cs.rider_id
        WHERE cs.is_final = 1 AND {scope_predicate(comparison_categories or selected_category, 'cs.category')}
        ORDER BY cs.season_year, cs.category, cs.position
    """)
    if not official_scores.empty:
        official_scores["_category"] = official_scores["category"].map(normalize_category)
        flagged = [
            rows for _, rows in official_scores.groupby(["season_year", "_category"])
            if final_points_need_verification(rows)
        ]
        if flagged:
            st.warning(t("official_points_verification_warning"))
            render_dataframe(pd.concat(flagged)[[
                "season_year", "category", "position", "rider", "points", "source_url"
            ]].rename(columns={
                "season_year": t("season"), "category": t("category"), "position": t("position"),
                "rider": t("rider"), "points": t("source_points_verification"),
                "source_url": t("standings_source"),
            }), width="stretch", hide_index=True)

    dq = premier_q("""
        SELECT e.season_year AS Year,
            COUNT(DISTINCT e.event_id) AS Events,
            COUNT(DISTINCT s.session_id) AS Sessions,
            (SELECT COUNT(*) FROM classifications c2
             JOIN sessions s2 ON c2.session_id = s2.session_id
             JOIN events e2 ON s2.event_id = e2.event_id
             WHERE e2.season_year = e.season_year) AS Classifications,
            (SELECT COUNT(*) FROM laps l2
             JOIN sessions s2 ON l2.session_id = s2.session_id
             JOIN events e2 ON s2.event_id = e2.event_id
             WHERE e2.season_year = e.season_year) AS Laps,
            (SELECT COUNT(*) FROM laps l3
             JOIN sessions s3 ON l3.session_id = s3.session_id
             JOIN events e3 ON s3.event_id = e3.event_id
             WHERE e3.season_year = e.season_year AND l3.t1 IS NOT NULL) AS Sectors
        FROM events e
        JOIN sessions s ON s.event_id = e.event_id
        GROUP BY e.season_year ORDER BY e.season_year
    """)
    if not dq.empty:
        dq["Year"] = dq["Year"].astype(str)
        dq["Lap Coverage %"] = (dq["Laps"] / dq["Laps"].max() * 100).fillna(0).round(0).astype(int)
        dq["Sector Coverage %"] = np.where(dq["Laps"] > 0,
            (dq["Sectors"] / dq["Laps"] * 100).fillna(0).round(0), 0).astype(int)
        dq["Has PDF Data"] = dq["Laps"].apply(lambda x: "✅" if x > 1000 else ("⚠️" if x > 0 else "❌"))

        fig = go.Figure()
        quality_choices = {metric: [
            coverage_source_choice(
                coverage_sources, metric, family=selected_category, years=(int(row["Year"]),),
                count=row[column], title=f"{row['Year']} · {label}",
            ) for _, row in dq.iterrows()
        ] for metric, column, label in [
            ("classifications", "Classifications", t("classifications")),
            ("laps", "Laps", t("lap_entries")),
            ("sectors_t1", "Sectors", t("coverage_source_t1")),
            ("events", "Events", t("home_gp_count")),
            ("sessions", "Sessions", t("home_sessions_count")),
        ]}
        fig.add_trace(go.Bar(x=dq["Year"], y=dq["Classifications"], name=t("classifications"),
                             customdata=[[group] for group in quality_choices["classifications"]],
                             marker_color="#3498db"))
        fig.add_trace(go.Bar(x=dq["Year"], y=dq["Laps"], name=t("lap_entries"),
                             customdata=[[group] for group in quality_choices["laps"]],
                             marker_color="#2ecc71"))
        fig.add_trace(go.Bar(x=dq["Year"], y=dq["Sectors"], name=t("sector_entries"),
                             customdata=[[group] for group in quality_choices["sectors_t1"]],
                             marker_color="#f39c12"))
        fig.update_layout(height=400, barmode="group",
                          title=t("data_coverage_by_year"),
                          yaxis_title=t("records"),
                          hovermode="x unified")
        coverage_channels.append(("quality", st.plotly_chart(
            fig, width="stretch", key="home_coverage_quality", on_select="rerun", selection_mode="points",
        )))

        # Summary table
        display = dq[["Year", "Events", "Sessions", "Classifications", "Laps", "Sectors",
                       "Sector Coverage %", "Has PDF Data"]].copy()
        display = with_season_category(display, "Year", selected_category)
        render_dataframe(display, width="stretch", hide_index=True)

    render_coverage_sources(coverage_sources, coverage_channels, "home_coverage_source")
    st.divider()
    st.caption(t("data_source")) #.pulselive.com + resources.motogp.com (official timing PDFs)")


# =====================================================================
# 🎯 PILOT RHYTHM
# =====================================================================
elif viz == "🎯 Pilot Rhythm":
    st.subheader(t("rhythm_title"))
    st.caption(t("rhythm_caption"))
    if clean.empty:
        st.info(t("no_lap_data")); st.stop()

    st.session_state.setdefault("rhythm_n", 5)
    n = st.slider(t("best_n_laps"), 1, 20, key="rhythm_n")
    riders_sorted = clean.groupby("rider")["lap_sec"].min().sort_values().index.tolist()
    data = {}
    rhythm_inputs = {}
    for rider in riders_sorted:
        rhythm_inputs[rider] = clean[clean["rider"] == rider].nsmallest(n, "lap_sec")
        data[rider] = list(rhythm_inputs[rider]["lap_sec"].values)
    maxlen = max(len(v) for v in data.values())
    for r in data:
        data[r] += [np.nan] * (maxlen - len(data[r]))

    tdf = pd.DataFrame(data, index=[f"Lap {i+1}" for i in range(maxlen)])
    avg = tdf.mean()
    tdf.loc["AVERAGE"] = avg
    tdf = tdf[avg.sort_values().index]

    vals = tdf.values.flatten()
    vals = vals[~np.isnan(vals)]
    vmin, vmax = vals.min(), vals.max()

    styled = (tdf.style.format(fmt)
              .map(lambda v: green_red_style(v, vmin, vmax))
              .apply(lambda row: ["font-weight:bold; border-top:2px solid #333"] * len(row)
                     if row.name == "AVERAGE" else [""] * len(row), axis=1))
    render_dataframe(styled, width="stretch", height=min(650, (maxlen + 2) * 40))

    ac = avg.sort_values().reset_index()
    ac.columns = ["Rider", "Avg"]
    ac["Delta"] = ac["Avg"] - ac["Avg"].min()
    ac["Label"] = ac["Avg"].apply(fmt)
    fig = px.bar(ac, x="Rider", y="Delta", text="Label",
                 title=t("avg_best_laps", n=n),
                 color="Delta", color_continuous_scale="RdYlGn_r", custom_data=["Rider"])
    fig.update_layout(height=420, xaxis_tickangle=-45, coloraxis_showscale=False)
    fig.update_traces(textposition="outside", textfont_size=10)
    selection = st.plotly_chart(fig, width="stretch", key="rhythm_best_laps",
                                on_select="rerun", selection_mode="points")
    group_scope = (tuple(clean["session_id"].unique()), tuple(sorted(rhythm_inputs)))
    if st.session_state.get("_rhythm_source_scope") != group_scope:
        st.session_state["rhythm_source_group"] = None
        st.session_state["_rhythm_source_scope"] = group_scope
        st.session_state.pop("_rhythm_source_chart", None)
    try:
        selected_group = selected_chart_group(selection["selection"]["points"], ac["Rider"].tolist())
    except ValueError as error:
        st.error(t("navigation_error", reason=str(error)))
        st.stop()
    if selected_group is None:
        st.session_state.pop("_rhythm_source_chart", None)
    elif st.session_state.get("_rhythm_source_chart") != selected_group:
        st.session_state["rhythm_source_group"] = selected_group
        st.session_state["_rhythm_source_chart"] = selected_group
    source_group = st.selectbox(t("rider"), ac["Rider"].tolist(), index=None, key="rhythm_source_group")
    if source_group is not None:
        metric = st.selectbox(
            t("metric_label"), ["rhythm_source_delta", "rhythm_source_mean"],
            format_func=t, key="rhythm_source_metric",
        )
        records = (rhythm_inputs[source_group] if metric == "rhythm_source_mean"
                   else pd.concat(list(rhythm_inputs.values())))
        st.caption(t(
            "classic_rhythm_source_value", rider=source_group, count=len(rhythm_inputs[source_group]),
            mean=fmt(avg[source_group]), baseline=fmt(avg.min()),
            delta=f"{avg[source_group] - avg.min():.3f}",
        ))
        render_lap_sources(
            records, "rhythm_source_destination",
            scope=(group_scope, n, source_group, metric), caption=t("classic_rhythm_evidence_method"),
            expanded=True,
        )


# =====================================================================
# 🏎 LAP TIMES
# =====================================================================
elif viz == "🏎 Lap Times":
    st.subheader(t("laptimes_title"))
    if clean.empty:
        st.info(t("no_lap_data")); st.stop()
    all_r = sorted(clean["rider"].unique())
    default = [r for r in class_df["rider"].tolist() if r in all_r][:5] if not class_df.empty else all_r[:5]
    initialize_timing_riders("lap_r", all_r, [r for r in default if r in all_r])
    sel = st.multiselect(t("riders"), all_r, key="lap_r")
    if sel:
        f = clean[clean["rider"].isin(sel)]
        fig = px.line(f, x="lap_number", y="lap_sec", color="rider", markers=True,
                      title=t("lap_time_per_lap"),
                      labels={"lap_number": t("lap"), "lap_sec": t("time_s")},
                      custom_data=["session_id", "rider_id", "lap_number"])
        fig.update_layout(height=500, hovermode="x unified")
        selection = st.plotly_chart(
            fig, width="stretch", key=f"lap_time_samples_{tuple(f['session_id'].unique())}_{tuple(sel)}",
            on_select="rerun", selection_mode="points",
        )
        selected_record = lap_selection_record(selection, f)
        render_lap_sources(
            f, "lap_source_destination", chart_record=selected_record,
            scope=(tuple(f["session_id"].unique()), tuple(sel)),
            caption=t("classic_lap_evidence_method"),
        )
        if len(sel) > 1 and sel_session.session_type in ("RAC", "SPR"):
            gap_inputs = laps_df[laps_df["rider"].isin(sel)]
            timing = race_elapsed(gap_inputs)
            cum = timing.pivot(index="lap_number", columns="rider", values="elapsed")
            cum = cum.where(cum.notna().all(axis=1), axis=0)
            gap = cum.sub(cum.min(axis=1), axis=0).reset_index().melt(
                id_vars="lap_number", var_name="rider", value_name="gap")
            st.caption(t("race_timing_limits"))
            gap["prefix_key"] = [
                timing_prefix_key(row.rider, row.lap_number) for row in gap.itertuples(index=False)
            ]
            fig2 = px.line(gap, x="lap_number", y="gap", color="rider",
                           title=t("cumulative_gap"),
                           labels={"lap_number": t("lap"), "gap": t("gap") + " (s)"},
                           custom_data=["prefix_key"])
            fig2.update_layout(height=400)
            fig2.update_traces(connectgaps=False)
            selection = st.plotly_chart(
                fig2, width="stretch", key=f"cumulative_gap_{sel_session.session_id}_{tuple(sel)}",
                on_select="rerun", selection_mode="points",
            )
            prefix = select_timing_prefix(
                selection, gap.rename(columns={"gap": "value"}), "gap_source_prefix",
                scope=(str(sel_session.session_id), tuple(sel)),
            )
            if prefix is not None:
                render_lap_sources(
                    gap_inputs[gap_inputs["lap_number"].le(prefix.lap_number)], "gap_source_destination",
                    scope=(str(sel_session.session_id), tuple(sel), prefix.lap_number),
                    caption=t("classic_gap_evidence_method"), expanded=True,
                )
        elif len(sel) > 1:
            st.info(t("race_timing_only"))


# =====================================================================
# 📍 POSITION BATTLE
# =====================================================================
elif viz == "📍 Position Battle":
    st.subheader(t("position_title"))
    st.caption(t("position_caption"))

    if laps_df.empty or laps_df["lap_sec"].isna().all():
        st.info(t("no_lap_data")); st.stop()

    pos_df = reconstructed_positions(laps_df, class_df)
    if pos_df.empty:
        st.info(t("no_position_data")); st.stop()
    st.caption(t("race_timing_limits"))
    last_lap = int(laps_df["lap_number"].max())
    pos_df = pos_df.set_index(["rider", "lap_number"]).reindex(
        pd.MultiIndex.from_product(
            [pos_df["rider"].unique(), range(1, last_lap + 1)], names=["rider", "lap_number"]
        )
    ).reset_index()

    all_r = sorted(pos_df["rider"].unique())
    if not class_df.empty:
        top5 = [r for r in class_df["rider"].tolist() if r in all_r][:5]
    else:
        top5 = all_r[:5]
    initialize_timing_riders("pos_r", all_r, top5)
    sel = st.multiselect(t("riders"), all_r, key="pos_r")
    if sel:
        position_points = pos_df[pos_df["rider"].isin(sel)].copy()
        position_points["prefix_key"] = [
            timing_prefix_key(row.rider, row.lap_number) for row in position_points.itertuples(index=False)
        ]
        fig = px.line(position_points, x="lap_number", y="pos",
                      color="rider", markers=True, title=t("position_per_lap"),
                      labels={"lap_number": t("lap"), "pos": t("position")},
                      custom_data=["prefix_key"])
        max_pos_val = int(pos_df[pos_df["rider"].isin(sel)]["pos"].max())
        fig.update_traces(connectgaps=False)
        fig.update_layout(height=500,
                          yaxis=dict(autorange=False, dtick=1, range=[max_pos_val + 0.5, 0.5], tick0=1),
                          xaxis=dict(dtick=1, tick0=0),
                          hovermode="x unified")
        selection = st.plotly_chart(
            fig, width="stretch", key=f"position_comparison_{sel_session.session_id}_{tuple(sel)}",
            on_select="rerun", selection_mode="points",
        )
        prefix = select_timing_prefix(
            selection, position_points.rename(columns={"pos": "value"}), "position_source_prefix",
            scope=(str(sel_session.session_id), tuple(sel)),
        )
        if prefix is not None:
            st.caption(t("classic_position_evidence_method"))
            pages = max(1, (len(class_df) + 49) // 50)
            eligibility_scope = (str(sel_session.session_id), prefix.lap_number)
            if st.session_state.get("_position_eligibility_scope") != eligibility_scope:
                st.session_state["position_eligibility_page"] = 1
                st.session_state["_position_eligibility_scope"] = eligibility_scope
            if st.session_state.get("position_eligibility_page") not in range(1, pages + 1):
                st.session_state["position_eligibility_page"] = 1
            page = st.number_input(t("position_eligibility_page"), min_value=1, max_value=pages,
                                   key="position_eligibility_page", disabled=pages == 1)
            st.caption(t("source_page_count", page=page, pages=pages, total=len(class_df)))
            render_dataframe(class_df.iloc[(page - 1) * 50:page * 50], hide_index=True, width="stretch")
            render_lap_sources(
                laps_df[laps_df["lap_number"].le(prefix.lap_number)], "position_source_destination",
                scope=(str(sel_session.session_id), prefix.lap_number),
                caption=t("classic_position_prefix_inputs"), expanded=True,
            )


# =====================================================================
# 📊 LAP DISTRIBUTION — violin/box plots for consistency analysis
# =====================================================================
elif viz == "📊 Lap Distribution":
    st.subheader(t("distribution_title"))
    st.caption(t("distribution_caption"))
    if clean.empty:
        st.info(t("no_lap_data")); st.stop()

    all_r = sorted(clean["rider"].unique())
    default = [r for r in class_df["rider"].tolist() if r in all_r][:8] if not class_df.empty else all_r[:8]
    initialize_timing_riders("dist_r", all_r, default)
    sel = st.multiselect(t("riders"), all_r, key="dist_r")

    if not sel:
        st.info(t("select_rider")); st.stop()

    f = clean[clean["rider"].isin(sel)].copy()

    # Sort riders by median lap time (fastest first)
    rider_order = f.groupby("rider")["lap_sec"].median().sort_values().index.tolist()

    st.session_state.setdefault("dist_chart_type", "violin")
    chart_type = st.radio(t("chart_type"), ["violin", "box_strip", "ridge"], horizontal=True, index=None,
                          key="dist_chart_type", format_func=lambda value: t(f"chart_{value}"))

    if chart_type == "violin":
        st.markdown(t("violin_explanation"))
        fig = px.violin(f, x="rider", y="lap_sec", color="rider", box=True, points="all",
                        title=t("violin_plot_title"),
                        labels={"lap_sec": t("lap_time_s"), "rider": ""},
                        category_orders={"rider": rider_order},
                        custom_data=["session_id", "rider_id", "lap_number"])
        fig.update_traces(meanline_visible=True, pointpos=-0.5, jitter=0.3, marker_size=4)
        fig.update_layout(height=550, showlegend=False)

    elif chart_type == "box_strip":
        st.markdown(t("box_explanation"))
        fig = px.box(f, x="rider", y="lap_sec", color="rider", points="all",
                     title=t("box_strip_title"),
                     labels={"lap_sec": t("lap_time_s"), "rider": ""},
                     category_orders={"rider": rider_order},
                     custom_data=["session_id", "rider_id", "lap_number"])
        fig.update_traces(jitter=0.4, marker_size=4)
        fig.update_layout(height=550, showlegend=False)

    else:  # Ridge / Histogram
        st.markdown(t("ridge_explanation"))
        fig = go.Figure()
        for rider in reversed(rider_order):
            rd = f[f["rider"] == rider]["lap_sec"].dropna()
            fig.add_trace(go.Violin(
                x=rd, name=rider, side="positive",
                meanline_visible=True, line_color=None,
            ))
        fig.update_traces(orientation="h", width=1.8, points=False)
        fig.update_layout(
            title=t("ridge_plot_title"),
            height=max(400, len(rider_order) * 60),
            xaxis_title=t("lap_time_s"),
            showlegend=False,
            violinmode="overlay",
        )
    distribution_scope = (tuple(f["session_id"].unique()), tuple(sel))
    if chart_type == "ridge":
        st.plotly_chart(fig, width="stretch")
        distribution_record = None
    else:
        selection = st.plotly_chart(
            fig, width="stretch", key=f"dist_lap_points_{distribution_scope}_{chart_type}",
            on_select="rerun", selection_mode="points",
        )
        distribution_record = lap_selection_record(selection, f)

    # Stats table
    st.subheader(t("consistency_stats"))
    st.markdown(t("consistency_explanation"))
    stats = f.groupby("rider").agg(
        Median=("lap_sec", "median"),
        Mean=("lap_sec", "mean"),
        Std=("lap_sec", "std"),
        Min=("lap_sec", "min"),
        Max=("lap_sec", "max"),
        Laps=("lap_sec", "count"),
    ).reset_index()
    stats = stats.sort_values("Median")
    stats["Range"] = (stats["Max"] - stats["Min"]).round(3)
    stats["Std"] = stats["Std"].round(3)
    for c in ["Median", "Mean", "Min", "Max"]:
        stats[c] = stats[c].apply(fmt)
    stats.columns = ["Rider", "Median", "Mean", "Std Dev", "Fastest", "Slowest", "Laps", "Range (s)"]
    render_dataframe(stats, width="stretch", hide_index=True)
    render_lap_sources(
        f, "dist_lap_source_destination", scope=distribution_scope,
        caption=t("classic_distribution_evidence_method"), chart_record=distribution_record,
    )

    # Sector-level beeswarm
    st.subheader(t("sector_clustering"))
    st.markdown(t("sector_clustering_explanation"))
    sector = st.selectbox(t("sector_label"), ["T1", "T2", "T3", "T4"], key="dist_sector")
    sec_col = sector.lower() + "_sec"
    f_sec = f[f[sec_col].notna()].copy()
    if not f_sec.empty:
        fig2 = px.strip(f_sec, x="rider", y=sec_col, color="rider",
                        title=t("sector_time_distribution", num=sector[-1]),
                        labels={sec_col: t("sector_time_s", sector=sector), "rider": ""},
                        category_orders={"rider": rider_order},
                        custom_data=["session_id", "rider_id", "lap_number"])
        fig2.update_traces(jitter=0.6, marker_size=5, marker_opacity=0.6)
        fig2.update_layout(height=450, showlegend=False)
        selection = st.plotly_chart(
            fig2, width="stretch", key=f"dist_sector_points_{distribution_scope}_{sector}",
            on_select="rerun", selection_mode="points",
        )
        render_lap_sources(
            f_sec, "dist_sector_source_destination", scope=(distribution_scope, sector),
            caption=t("classic_distribution_sector_evidence_method", sector=sector),
            chart_record=lap_selection_record(selection, f_sec),
        )


# =====================================================================
# ⏱ SECTOR HEATMAP
# =====================================================================
elif viz == "⏱ Sector Heatmap":
    st.subheader(t("sector_analysis_title"))
    if clean.empty:
        st.info(t("no_data")); st.stop()
    sb = clean.groupby("rider").agg(T1=("t1_sec", "min"), T2=("t2_sec", "min"),
                                     T3=("t3_sec", "min"), T4=("t4_sec", "min"),
                                     Best=("lap_sec", "min")).reset_index()
    sb["Ideal"] = sb[["T1", "T2", "T3", "T4"]].sum(axis=1, min_count=4)
    sb = sb.sort_values("Best")
    for c in ["T1", "T2", "T3", "T4"]:
        sb[c + "_d"] = sb[c] - sb[c].min()
    fig = go.Figure(data=go.Heatmap(
        z=sb[["T1_d", "T2_d", "T3_d", "T4_d"]].values,
        x=["T1", "T2", "T3", "T4"], y=sb["rider"].values,
        colorscale="RdYlGn_r",
        text=sb[["T1", "T2", "T3", "T4"]].round(3).values, texttemplate="%{text}",
        hovertemplate="Rider: %{y}<br>Sector: %{x}<br>Delta: +%{z:.3f}s<extra></extra>"))
    fig.update_layout(title=t("best_sector_times_delta"),
                      height=max(400, len(sb) * 28), yaxis=dict(autorange="reversed"))
    st.plotly_chart(fig, width="stretch")
    st.subheader(t("ideal_vs_actual"))
    cmp = sb[["rider", "Best", "Ideal"]].copy()
    cmp["Gap"] = (cmp["Best"] - cmp["Ideal"]).round(3)
    cmp["Best"] = cmp["Best"].apply(fmt)
    cmp["Ideal"] = cmp["Ideal"].apply(fmt)
    render_dataframe(cmp.head(22), width="stretch", hide_index=True)
    if st.session_state.get("sector_min_source_rider") not in sb["rider"].tolist():
        st.session_state["sector_min_source_rider"] = None
    source_rider = st.selectbox(
        t("sector_min_source_rider"), sb["rider"].tolist(), index=None, key="sector_min_source_rider",
    )
    if source_rider is not None:
        source_metric = st.selectbox(
            t("metric_label"), ["T1", "T2", "T3", "T4", "Best", "Ideal"],
            key="sector_min_source_metric",
            format_func=lambda value: t("best_lap") if value == "Best" else
                t("ideal_vs_actual") if value == "Ideal" else value,
        )
        selected = sb[sb["rider"].eq(source_rider)].iloc[0]
        if source_metric in ("T1", "T2", "T3", "T4"):
            column = f"{source_metric.lower()}_sec"
            inputs = clean[clean[column].notna()].copy()
            inputs["selected_rider_input"] = inputs["rider"].eq(source_rider)
            inputs["selected_minimum_input"] = (
                inputs["selected_rider_input"] & inputs[column].eq(selected[source_metric]))
            inputs["global_minimum_input"] = inputs[column].eq(sb[source_metric].min())
            caption = t("classic_sector_delta_evidence_method")
        else:
            inputs = clean[clean["rider"].eq(source_rider)].copy()
            inputs["Best_minimum_input"] = inputs["lap_sec"].eq(selected["Best"])
            if source_metric == "Ideal":
                for sector in ("T1", "T2", "T3", "T4"):
                    inputs[f"{sector}_minimum_input"] = inputs[f"{sector.lower()}_sec"].eq(selected[sector])
            caption = t("classic_sector_ideal_evidence_method")
        render_lap_sources(
            inputs, "sector_min_source_destination",
            scope=(tuple(clean["session_id"].unique()), tuple(sb["rider"]), source_rider, source_metric),
            caption=caption,
        )


# =====================================================================
# 🛞 TYRE DEGRADATION
# =====================================================================
elif viz == "🛞 Tyre Degradation":
    st.subheader(t("tyre_degradation_title"))
    if clean.empty:
        st.info(t("no_data")); st.stop()
    v = clean[clean["lap_number"] > 1].copy()
    all_r = sorted(v["rider"].unique())
    default = [r for r in class_df["rider"].tolist() if r in all_r][:5] if not class_df.empty else all_r[:3]
    initialize_timing_riders("tyre_r", all_r, [r for r in default if r in all_r])
    sel = st.multiselect(t("riders"), all_r, key="tyre_r")
    if sel:
        f = v[v["rider"].isin(sel)].copy()
        f["stint_lap"] = f.groupby(["rider", "run_number"]).cumcount() + 1
        f["label"] = f["rider"] + " (" + f["rear_tyre"].fillna("?") + ")"
        fig = px.scatter(f, x="stint_lap", y="lap_sec", color="label", trendline="lowess",
                         title=t("lap_time_vs_tyre"),
                         labels={"stint_lap": t("laps_on_tyre"), "lap_sec": t("time_s")},
                         custom_data=["session_id", "rider_id", "lap_number"])
        fig.update_layout(height=500)
        selection = st.plotly_chart(
            fig, width="stretch", key=f"degradation_samples_{tuple(f['session_id'].unique())}_{tuple(sel)}",
            on_select="rerun", selection_mode="points",
        )
        inputs = f[f["stint_lap"].notna()]
        render_lap_sources(
            inputs, "degradation_source_destination",
            scope=(tuple(f["session_id"].unique()), tuple(sel)),
            caption=t("classic_degradation_evidence_method"),
            chart_record=lap_selection_record(selection, inputs),
        )


# =====================================================================
# 🧙 TYRE WHISPERERS
# =====================================================================
elif viz == "🧙 Tyre Whisperers":
    st.header(t("tyre_whisperer_header", year=selected_year))
    st.caption(t("tyre_whisperer_caption"))

    # Load all race laps for the season
    race_laps = premier_q("""
        SELECT e.short_name AS gp, e.date_end, s.session_id,
            r.full_name AS rider, l.rider_id, l.lap_number, l.lap_time, l.speed_kmh,
            e.event_id, e.season_year, e.season_year AS season, e.short_name,
            s.category, s.session_label, s.session_label AS session,
            s.session_type, s.status AS session_status,
            e.circuit_name, e.circuit_place, l.is_pit,
            l.t1, l.t2, l.t3, l.t4, l.run_number, l.front_tyre, l.rear_tyre
        FROM laps l
        JOIN riders r ON l.rider_id = r.rider_id
        JOIN sessions s ON l.session_id = s.session_id
        JOIN events e ON s.event_id = e.event_id
        WHERE e.season_year = ? AND s.session_type = 'RAC'
            AND l.is_pit = 0
        ORDER BY e.date_end, r.full_name, l.lap_number, s.session_id, l.rider_id
    """, [selected_year])

    if race_laps.empty:
        st.info(t("no_race_lap_data")); st.stop()

    race_laps["lap_sec"] = race_laps["lap_time"].apply(lap_to_sec)
    source_laps = race_laps.copy()
    source_laps["median_input"] = source_laps["lap_sec"].notna()
    for column in ("eligible_rider_gp", "score_input", "first_third_input", "last_third_input"):
        source_laps[column] = False
    race_laps = race_laps.dropna(subset=["lap_sec"])
    # Remove outliers (slow laps from incidents)
    med = race_laps.groupby(["gp", "rider"])["lap_sec"].transform("median")
    source_laps.loc[med.index, "cutoff_sec"] = med * 1.10
    race_laps = race_laps[race_laps["lap_sec"] < med * 1.10]

    all_scores = []
    gp_list = race_laps.drop_duplicates("gp").sort_values("date_end")["gp"].tolist()

    for gp in gp_list:
        gp_data = race_laps[race_laps["gp"] == gp]
        riders_in_gp = gp_data["rider"].unique()

        for rider in riders_in_gp:
            rlaps = gp_data[gp_data["rider"] == rider].sort_values(
                ["lap_number", "session_id", "rider_id"], kind="stable")
            n = len(rlaps)
            if n < 6:
                continue
            third = n // 3
            first_avg = rlaps.head(third)["lap_sec"].mean()
            last_avg = rlaps.tail(third)["lap_sec"].mean()
            degradation = last_avg - first_avg  # positive = got slower
            source_laps.loc[source_laps["gp"].eq(gp) & source_laps["rider"].eq(rider),
                            "eligible_rider_gp"] = True
            source_laps.loc[rlaps.index, "score_input"] = True
            source_laps.loc[rlaps.head(third).index, "first_third_input"] = True
            source_laps.loc[rlaps.tail(third).index, "last_third_input"] = True

            all_scores.append({
                "gp": gp,
                "rider": rider,
                "first_third_avg": round(first_avg, 3),
                "last_third_avg": round(last_avg, 3),
                "degradation": round(degradation, 3),
                "laps": n,
            })

    if not all_scores:
        st.info(t("not_enough_data")); st.stop()

    scores_df = pd.DataFrame(all_scores)

    # Compute field average degradation per GP, then rider's advantage
    gp_avg_deg = scores_df.groupby("gp")["degradation"].mean().rename("field_avg_deg")
    scores_df = scores_df.merge(gp_avg_deg, on="gp")
    scores_df["advantage"] = scores_df["field_avg_deg"] - scores_df["degradation"]
    # Positive advantage = less degradation than field = better tyre management

    # Season-level Tyre Whisperer score: average advantage across races
    season_score = scores_df.groupby("rider").agg(
        avg_advantage=("advantage", "mean"),
        avg_degradation=("degradation", "mean"),
        races=("gp", "nunique"),
    ).reset_index()
    season_score = season_score[season_score["races"] >= 3]
    season_score = season_score.sort_values("avg_advantage", ascending=False)
    season_score["avg_advantage"] = season_score["avg_advantage"].round(3)
    season_score["avg_degradation"] = season_score["avg_degradation"].round(3)

    # Bar chart: Tyre Whisperer ranking
    st.subheader(t("tyre_whisperer_ranking"))
    fig = px.bar(
        season_score, x="rider", y="avg_advantage",
        color="avg_advantage",
        color_continuous_scale=["#e74c3c", "#f39c12", "#2ecc71"],
        title=t("tyre_whisperer_score_title", year=selected_year),
        labels={"rider": "", "avg_advantage": t("advantage_s_lap")},
        custom_data=["rider"],
        text=season_score["avg_advantage"].apply(lambda x: f"+{x:.3f}" if x > 0 else f"{x:.3f}"),
    )
    fig.update_layout(height=500, xaxis_tickangle=-45, coloraxis_showscale=False)
    fig.update_traces(textposition="outside", textfont_size=10)
    score_selection = st.plotly_chart(
        fig, width="stretch", key=f"tyre_whisperer_scores_{selected_category}_{selected_year}",
        on_select="rerun", selection_mode="points",
    )

    # Heatmap: per-GP advantage
    st.subheader(t("per_race_tyre_advantage"))
    st.caption(t("tyre_advantage_caption"))
    heat_data = scores_df.pivot_table(index="rider", columns="gp", values="advantage", aggfunc="first")
    # Order columns by calendar, rows by season score
    heat_data = heat_data[[g for g in gp_list if g in heat_data.columns]]
    top_riders = season_score["rider"].tolist()
    heat_data = heat_data.reindex([r for r in top_riders if r in heat_data.index])

    fig2 = go.Figure(data=go.Heatmap(
        z=heat_data.values,
        x=heat_data.columns.tolist(),
        y=heat_data.index.tolist(),
        colorscale=[[0, "#e74c3c"], [0.5, "#ffffcc"], [1.0, "#2ecc71"]],
        zmid=0,
        text=heat_data.round(2).values,
        texttemplate="%{text}",
        hovertemplate="Rider: %{y}<br>GP: %{x}<br>Advantage: %{z:.3f} s/lap<extra></extra>",
    ))
    fig2.update_layout(
        height=max(450, len(heat_data) * 28),
        yaxis=dict(autorange="reversed"),
        xaxis_tickangle=-45,
    )
    st.plotly_chart(fig2, width="stretch")

    # Detailed table
    st.subheader(t("detailed_scores"))
    display_score = season_score.copy()
    display_score.columns = [t("rider"), t("tyre_advantage_col"), t("avg_degradation_col"), t("races")]
    render_dataframe(display_score, width="stretch", hide_index=True)

    with st.expander(t("how_calculated")):
        st.markdown(t("tyre_calculation_explanation"))
    try:
        selected = selected_chart_group(score_selection["selection"]["points"], season_score["rider"].tolist())
    except ValueError as error:
        st.error(t("navigation_error", reason=str(error)))
        st.stop()
    all_gps = "__all_contributing_gps__"
    marker = (selected_year, selected)
    if selected is None:
        st.session_state.pop("_tyre_score_source_chart", None)
    elif st.session_state.get("_tyre_score_source_chart") != marker:
        st.session_state["tyre_score_source_rider"] = selected
        st.session_state["tyre_score_source_gp"] = all_gps
        st.session_state["_tyre_score_source_chart"] = marker
    if st.session_state.get("tyre_score_source_rider") not in season_score["rider"].tolist():
        st.session_state["tyre_score_source_rider"] = None
    source_rider = st.selectbox(
        t("source_display_group"), season_score["rider"].tolist(), index=None, key="tyre_score_source_rider")
    source_scope = (selected_category, selected_year, source_rider)
    previous_scope = st.session_state.get("_tyre_score_source_scope")
    if previous_scope is not None and previous_scope != source_scope:
        st.session_state["tyre_score_source_gp"] = all_gps
    st.session_state["_tyre_score_source_scope"] = source_scope
    if source_rider is not None:
        gp_options = [all_gps, *scores_df.loc[scores_df["rider"].eq(source_rider), "gp"].tolist()]
        if st.session_state.get("tyre_score_source_gp") not in gp_options:
            st.session_state["tyre_score_source_gp"] = all_gps
        gp_choice = st.selectbox(
            t("grand_prix_label"), gp_options, key="tyre_score_source_gp",
            format_func=lambda value: t("tyre_score_all_gps") if value == all_gps else value)
        source_gp = None if gp_choice == all_gps else gp_choice
        gps = gp_options[1:] if source_gp is None else [source_gp]
        scope = (selected_category, selected_year, source_rider, tuple(gps))
        with st.expander(t("contributing_records"), expanded=True):
            st.caption(t("classic_tyre_score_evidence_method"))
            groups = scores_df[scores_df["gp"].isin(gps)].copy()
            groups["season_year"] = selected_year
            groups["selected_rider_input"] = groups["rider"].eq(source_rider)
            groups = page_source_records(
                groups, "tyre_score_group_source", scope=scope, identity_columns=("gp", "rider"))
            render_dataframe(groups, hide_index=True, width="stretch")
        inputs = source_laps[source_laps["gp"].isin(gps)].copy()
        inputs["selected_rider_input"] = inputs["rider"].eq(source_rider)
        render_lap_sources(
            inputs, "tyre_score_lap_source_destination", scope=scope,
            caption=t("classic_tyre_score_lap_evidence_method"))


# =====================================================================
# ⚡ SPEED TRAP
# =====================================================================
elif viz == "⚡ Speed Trap":
    st.subheader(t("speed_trap_title"))
    if laps_df.empty:
        st.info(t("no_data")); st.stop()
    v = laps_df[laps_df["speed_kmh"].notna() & (laps_df["speed_kmh"] > 0)].copy()
    if v.empty:
        st.info(t("no_speed_data")); st.stop()

    all_r = sorted(v["rider"].unique())
    default = [r for r in class_df["rider"].tolist() if r in all_r][:8] if not class_df.empty else all_r[:8]
    initialize_timing_riders("spd_r", all_r, [r for r in default if r in all_r])
    sel = st.multiselect(t("riders_leave_empty"), all_r, key="spd_r")

    vf = v[v["rider"].isin(sel)] if sel else v

    # Max speed per rider bar chart
    if has_context:
        idx = vf.groupby("rider")["speed_kmh"].idxmax()
        ms = vf.loc[idx, ["rider", "speed_kmh", "season", "gp", "session"]].sort_values("speed_kmh", ascending=False)
        ms.columns = ["Rider", "Top Speed (km/h)", "Season", "GP", "Session"]
        fig = px.bar(ms.head(22), x="Rider", y="Top Speed (km/h)",
                     hover_data={"Season": True, "GP": True, "Session": True},
                     title=t("max_speed_per_rider"), color="Top Speed (km/h)",
                     color_continuous_scale="Turbo", custom_data=["Rider"])
    else:
        ms = vf.groupby("rider")["speed_kmh"].max().sort_values(ascending=False).reset_index()
        ms.columns = ["Rider", "Top Speed (km/h)"]
        fig = px.bar(ms.head(22), x="Rider", y="Top Speed (km/h)",
                     title=t("max_speed_per_rider"), color="Top Speed (km/h)",
                     color_continuous_scale="Turbo", custom_data=["Rider"])

    smin, smax = ms["Top Speed (km/h)"].min(), ms["Top Speed (km/h)"].max()
    margin = max(2, (smax - smin) * 0.15)
    fig.update_layout(height=450, xaxis_tickangle=-45, coloraxis_showscale=False,
                      yaxis=dict(range=[smin - margin, smax + margin]))
    maximum_selection = st.plotly_chart(
        fig, width="stretch", key=f"speed_maxima_{tuple(vf['session_id'].unique())}_{tuple(sel)}",
        on_select="rerun", selection_mode="points",
    )
    try:
        selected = selected_chart_group(maximum_selection["selection"]["points"], ms["Rider"].tolist())
    except ValueError as error:
        st.error(t("navigation_error", reason=str(error)))
        st.stop()
    if selected is None:
        st.session_state.pop("_speed_max_source_chart", None)
    elif st.session_state.get("_speed_max_source_chart") != selected:
        st.session_state["speed_max_source_rider"] = selected
        st.session_state["_speed_max_source_chart"] = selected
    if st.session_state.get("speed_max_source_rider") not in ms["Rider"].tolist():
        st.session_state["speed_max_source_rider"] = None
    source_rider = st.selectbox(
        t("speed_max_source_rider"), ms["Rider"].tolist(), index=None, key="speed_max_source_rider",
    )
    if source_rider is not None:
        inputs = vf[vf["rider"].eq(source_rider)].copy()
        inputs["maximum_input"] = inputs["speed_kmh"].eq(
            ms.loc[ms["Rider"].eq(source_rider), "Top Speed (km/h)"].iloc[0])
        if has_context:
            inputs["parent_context_input"] = inputs.index == idx.loc[source_rider]
        render_lap_sources(
            inputs, "speed_max_source_destination",
            scope=(tuple(vf["session_id"].unique()), tuple(sel), source_rider),
            caption=t("classic_speed_maximum_evidence_method"),
        )

    if sel:
        f = vf
        fmin, fmax = f["speed_kmh"].min(), f["speed_kmh"].max()
        fmargin = max(2, (fmax - fmin) * 0.15)
        spd_floor, spd_ceil = fmin - fmargin, fmax + fmargin

        if has_context:
            fig2 = px.box(f, x="rider", y="speed_kmh", color="rider",
                          hover_data=["season", "gp", "session"],
                          title=t("speed_distribution"), labels={"speed_kmh": t("kmh"), "rider": ""})
        else:
            fig2 = px.box(f, x="rider", y="speed_kmh", color="rider",
                          title=t("speed_distribution"), labels={"speed_kmh": t("kmh"), "rider": ""})
        fig2.update_layout(height=400, showlegend=False, yaxis=dict(range=[spd_floor, spd_ceil]))
        st.plotly_chart(fig2, width="stretch")

        if has_context:
            gp_order = events_df.sort_values("date_end")["short_name"].unique().tolist()
            fig3 = px.scatter(f, x="gp", y="speed_kmh", color="rider",
                              hover_data=["season", "session", "lap_number"],
                              title=t("speed_across_gp"),
                              labels={"gp": t("grand_prix_label"), "speed_kmh": t("kmh")},
                              category_orders={"gp": gp_order},
                              custom_data=["session_id", "rider_id", "lap_number"])
            fig3.update_layout(height=400, xaxis_tickangle=-45, yaxis=dict(range=[spd_floor, spd_ceil]))
        else:
            fig3 = px.line(f, x="lap_number", y="speed_kmh", color="rider", markers=True,
                           title=t("speed_per_lap"), labels={"lap_number": t("lap"), "speed_kmh": t("kmh")},
                           custom_data=["session_id", "rider_id", "lap_number"])
            fig3.update_layout(height=400, hovermode="x unified", yaxis=dict(range=[spd_floor, spd_ceil]))
        speed_selection = st.plotly_chart(
            fig3, width="stretch", key=f"speed_samples_{tuple(f['session_id'].unique())}_{tuple(sel)}",
            on_select="rerun", selection_mode="points",
        )
        render_lap_sources(
            f, "speed_sample_source_destination",
            scope=(tuple(f["session_id"].unique()), tuple(sel)),
            caption=t("classic_speed_sample_evidence_method"),
            chart_record=lap_selection_record(speed_selection, f),
        )


# =====================================================================
# 🏆 CLASSIFICATION
# =====================================================================
elif viz == "🏆 Classification":
    st.subheader(t("classification_header", session=sel_session.session_label))
    if class_df.empty:
        st.info(t("no_data")); st.stop()
    display = class_df.copy()
    display["position"] = display["position"].apply(lambda x: int(x) if pd.notna(x) else "")
    display["points"] = display["points"].apply(lambda x: x if pd.notna(x) else "")
    display = display.rename(columns={"source_kind": t("classification_source")})

    # For race/sprint sessions, the API doesn't return best_lap/top_speed — fill from laps table
    if not clean.empty and display["best_lap_time"].isna().all():
        best_per_rider = clean.groupby("rider").agg(
            best_lap_time=("lap_time", lambda x: x.loc[clean.loc[x.index, "lap_sec"].idxmin()] if not x.empty else None),
            top_speed=("speed_kmh", "max"),
        ).reset_index()
        display = display.drop(columns=["best_lap_time", "top_speed"]).merge(
            best_per_rider, on="rider", how="left")

    display["top_speed"] = display["top_speed"].apply(lambda x: x if pd.notna(x) else "")

    def hl(row):
        fills = {1: "#FFF4CC", 2: "#E8E8E8", 3: "#F5DEB3"}
        bg = fills.get(row.position, "")
        if bg:
            return [f"background-color: {bg}; color: #1a1a1a; font-weight: bold"] * len(row)
        return [""] * len(row)
    render_dataframe(
        display.style.apply(hl, axis=1),
        source=display.assign(season_year=int(selected_year)),
        width="stretch", hide_index=True, height=650, column_config={"category": None},
    )


# =====================================================================
# 🌍 CHAMPIONSHIP STANDINGS
# =====================================================================
elif viz == "🌍 Championship":
    st.header(t("championship_header", year=selected_year))
    actual_class = st.session_state.get("_championship_class")
    if actual_class is not None:
        st.caption(f'{t("category")}: {actual_class}')
    if selected_year < 1990:
        show_historical_standings(selected_year, selected_category, actual_class)
        st.stop()
    st.caption(t("championship_caption"))

    official = load_official_standings(selected_year, selected_category, actual_class)
    if final_points_need_verification(official):
        show_official_standings(official, selected_year)
        st.stop()
    champ = load_championship(selected_year, selected_category, actual_class)

    if champ.empty:
        if not official.empty:
            show_official_standings(official, selected_year)
            st.stop()
        if season_activity_status(int(selected_year)) == "ended":
            st.caption(t("season_ended"))
        st.info(t("no_race_sprint_data_for_year", year=selected_year)); st.stop()

    events_order, cum, final_pts = championship_points(champ)

    # Rank at each event (1 = leader)
    ranks = cum.rank(ascending=False, method="min").astype(int)

    # Focus on top N riders (by final standings)
    n_riders = st.slider(
        t("show_top_n"), 5, 22,
        value=None if "championship_top_n" in st.session_state else 10, key="championship_top_n",
    )
    top_riders = final_pts.head(n_riders).index.tolist()

    # --- Chart 1: Championship position evolution ---
    st.subheader(t("championship_position_per_race"))
    ranks_top = ranks.loc[top_riders]
    ranks_plot = ranks_top.T.rename_axis("event").reset_index()
    ranks_melt = ranks_plot.melt(id_vars="event", var_name="rider", value_name="position")
    parent_groups = championship_parent_groups(champ)
    source_scope = (selected_year, selected_category, actual_class,
                    tuple(parent_groups["championship_input_group_id"]))
    if st.session_state.get("_championship_source_scope") != source_scope:
        for key in ("championship_source_rider", "championship_source_gp",
                    "championship_source_metric", "championship_source_destination",
                    "championship_source_destination_page", "_championship_source_chart"):
            st.session_state.pop(key, None)
        st.session_state["_championship_source_scope"] = source_scope
    ranks_melt["_source_group"] = [
        json.dumps([row.rider, json.dumps(None if pd.isna(row.event) else row.event)])
        for row in ranks_melt.itertuples()
    ]

    max_pos = int(ranks_melt["position"].max())
    fig = px.line(ranks_melt, x="event", y="position", color="rider", markers=True,
                  title=t("championship_pos_title", year=selected_year),
                  labels={"event": t("grand_prix_label"), "position": t("championship_position_label")},
                  category_orders={"event": events_order}, custom_data=["_source_group"])
    fig.update_layout(height=550, yaxis=dict(autorange=False, dtick=1, range=[max_pos + 0.5, 0.5], tick0=1),
                      hovermode="x unified", xaxis_tickangle=-45)
    rank_selection = st.plotly_chart(
        fig, width="stretch", key=f"championship_positions_{source_scope}_{n_riders}",
        on_select="rerun", selection_mode="points",
    )

    # --- Chart 2: Cumulative points ---
    st.subheader(t("cumulative_points"))
    cum_top = cum.loc[top_riders]
    cum_plot = cum_top.T.rename_axis("event").reset_index()
    cum_melt = cum_plot.melt(id_vars="event", var_name="rider", value_name="points")
    cum_melt["_source_group"] = ranks_melt["_source_group"]

    fig2 = px.line(cum_melt, x="event", y="points", color="rider", markers=True,
                   title=t("championship_pts_title", year=selected_year),
                   labels={"event": t("grand_prix_label"), "points": t("points")},
                   category_orders={"event": events_order}, custom_data=["_source_group"])
    fig2.update_layout(height=500, hovermode="x unified", xaxis_tickangle=-45)
    points_selection = st.plotly_chart(
        fig2, width="stretch", key=f"championship_points_{source_scope}_{n_riders}",
        on_select="rerun", selection_mode="points",
    )

    # --- Table: Final standings ---
    if not official.empty:
        show_official_standings(official, selected_year)
    else:
        if season_activity_status(int(selected_year)) == "ended":
            st.caption(t("season_ended"))
        st.subheader(t("current_standings"))
    standings = final_pts.reset_index()
    standings.columns = ["Rider", "Points"]
    standings.insert(0, "Pos", standings["Points"].rank(ascending=False, method="min").astype(int))
    st.caption(t("home_championship_method"))

    def hl_champ(row):
        fills = {1: "#FFF4CC", 2: "#E8E8E8", 3: "#F5DEB3"}
        bg = fills.get(row.Pos, "")
        return [f"background-color: {bg}; color: #1a1a1a; font-weight: bold"] * len(row) if bg else [""] * len(row)

    if official.empty:
        render_dataframe(
            standings.style.apply(hl_champ, axis=1),
            source=standings.assign(
                season_year=int(selected_year),
                category=actual_class or season_category(selected_category, selected_year),
            ),
            width="stretch", hide_index=True, height=500,
        )
    chart_choices = {
        row["_source_group"]: (row.rider, json.dumps(None if pd.isna(row.event) else row.event))
        for _, row in ranks_melt.iterrows()
    }
    chart_state = st.session_state.setdefault("_championship_source_chart", {})
    for channel, selection in (("rank_comparison", rank_selection), ("rider_points", points_selection)):
        try:
            selected = selected_chart_group(selection["selection"]["points"], chart_choices)
        except ValueError as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
        if selected is None:
            chart_state.pop(channel, None)
        elif chart_state.get(channel) != selected:
            source_rider, source_gp = chart_choices[selected]
            st.session_state["championship_source_rider"] = source_rider
            st.session_state["championship_source_gp"] = source_gp
            st.session_state["championship_source_metric"] = channel
            chart_state[channel] = selected
    render_championship_source_inputs(
        parent_groups, cum, events_order, year=selected_year, family=selected_category,
        actual_class=actual_class, scope=source_scope,
    )


# =====================================================================
# 🔧 RELIABILITY — races finished vs DNF per rider
# =====================================================================
elif viz == "🔧 Reliability":
    st.header(t("reliability_title"))
    st.caption(t("reliability_caption_text"))

    STATUS_MAP = {
        "INSTND": "Finished",
        "OUTSTND": "DNF",
        "NOTFINISHFIRST": "DNF Lap 1",
        "NOTSTARTED": "DNS",
    }

    st.session_state.setdefault("rel_yrs", year_list[:3])
    sel_years = st.multiselect(t("seasons"), year_list, key="rel_yrs")
    if not sel_years:
        st.info(t("select_season")); st.stop()

    ph = ",".join("?" * len(sel_years))
    rel = premier_q(f"""
        SELECT e.season_year, r.full_name AS rider, cl.status, COUNT(*) AS cnt
        FROM classifications cl
        JOIN sessions s ON cl.session_id = s.session_id
        JOIN events e ON s.event_id = e.event_id
        JOIN riders r ON cl.rider_id = r.rider_id
        WHERE e.season_year IN ({ph}) AND s.session_type = 'RAC'
        GROUP BY e.season_year, r.full_name, cl.status
    """, sel_years)

    if rel.empty:
        st.info(t("no_race_data_selected")); st.stop()

    rel["outcome"] = rel["status"].map(STATUS_MAP).fillna("Other")

    # Aggregate across selected years
    agg = rel.groupby(["rider", "outcome"])["cnt"].sum().reset_index()
    total = agg.groupby("rider")["cnt"].sum().reset_index().rename(columns={"cnt": "races"})
    finished = agg[agg["outcome"] == "Finished"].groupby("rider")["cnt"].sum().reset_index().rename(columns={"cnt": "finished"})
    summary = total.merge(finished, on="rider", how="left")
    summary["finished"] = summary["finished"].fillna(0).astype(int)
    summary["finish_pct"] = (summary["finished"] / summary["races"] * 100).round(1)
    summary = summary[summary["races"] >= 3].sort_values("finish_pct", ascending=True)

    # Stacked horizontal bar — Finished / DNF / DNF Lap 1 / DNS
    pivot = agg.pivot_table(index="rider", columns="outcome", values="cnt",
                            aggfunc="sum", fill_value=0).reset_index()
    # Ensure all columns exist
    for col in ["Finished", "DNF", "DNF Lap 1", "DNS"]:
        if col not in pivot.columns:
            pivot[col] = 0
    pivot["Total"] = pivot[["Finished", "DNF", "DNF Lap 1", "DNS"]].sum(axis=1)
    pivot = pivot[pivot["Total"] >= 3]
    pivot["DNF_total"] = pivot["DNF"] + pivot["DNF Lap 1"] + pivot["DNS"]
    pivot = pivot.sort_values("DNF_total", ascending=True)

    fig = px.bar(
        pivot, y="rider", x=["Finished", "DNF", "DNF Lap 1", "DNS"],
        custom_data=["rider"],
        orientation="h", barmode="stack",
        title=t("race_outcomes_title", years=', '.join(str(y) for y in sorted(sel_years))),
        labels={"value": t("races"), "rider": ""},
        color_discrete_map={"Finished": "#2ecc71", "DNF": "#e74c3c",
                            "DNF Lap 1": "#e67e22", "DNS": "#95a5a6"},
    )
    fig.update_layout(height=max(450, len(pivot) * 28), legend_title=t("outcome"))
    source_scope = (selected_category, tuple(sorted(sel_years)))
    if st.session_state.get("_rel_evidence_scope") != source_scope:
        st.session_state.update(
            rel_source_group=None, rel_source_outcome=None, rel_source_destination=None,
            _rel_evidence_scope=source_scope, _rel_source_chart=None,
        )
    source_groups = {
        f"{outcome}:{rider}": (rider, outcome)
        for rider in pivot["rider"] for outcome in ["Finished", "DNF", "DNF Lap 1", "DNS"]
    }
    for trace in fig.data:
        if trace.customdata is not None:
            trace.customdata = [[f"{trace.name}:{row[0]}"] for row in trace.customdata]
    selection = st.plotly_chart(fig, width="stretch", key=f"reliability_outcomes_{source_scope}",
                                on_select="rerun", selection_mode="points")
    st.caption(t("touch_source_controls", controls=t("contributing_records")))
    try:
        selected_group = selected_chart_group(selection["selection"]["points"], list(source_groups))
    except ValueError as exc:
        st.error(t("navigation_error", reason=str(exc)))
        st.stop()
    if selected_group is not None and st.session_state.get("_rel_source_chart") != (source_scope, selected_group):
        st.session_state["rel_source_group"], st.session_state["rel_source_outcome"] = source_groups[selected_group]
        st.session_state["_rel_source_chart"] = (source_scope, selected_group)

    # Finish rate comparison per year (for riders with races in multiple years)
    if len(sel_years) > 1:
        st.subheader(t("finish_rate_by_season"))
        yearly = rel.copy()
        yearly["is_finished"] = (yearly["outcome"] == "Finished").astype(int) * yearly["cnt"]
        yr_agg = yearly.groupby(["season_year", "rider"]).agg(
            races=("cnt", "sum"), finished=("is_finished", "sum")).reset_index()
        yr_agg["finish_pct"] = (yr_agg["finished"] / yr_agg["races"] * 100).round(1)
        # Only show riders with races in at least 2 selected years
        multi_yr = yr_agg.groupby("rider")["season_year"].nunique()
        multi_yr = multi_yr[multi_yr >= 2].index.tolist()
        yr_agg = yr_agg[yr_agg["rider"].isin(multi_yr)]

        if not yr_agg.empty:
            # Heatmap: rider × year → finish %
            heat = yr_agg.pivot_table(index="rider", columns="season_year",
                                       values="finish_pct", aggfunc="first")
            avg_pct = heat.mean(axis=1).sort_values(ascending=False)
            heat = heat.loc[avg_pct.index]

            fig2 = go.Figure(data=go.Heatmap(
                z=heat.values,
                x=[str(c) for c in heat.columns],
                y=heat.index.tolist(),
                colorscale=[[0, "#e74c3c"], [0.5, "#f39c12"], [1.0, "#2ecc71"]],
                zmin=0, zmax=100,
                text=heat.map(lambda v: f"{int(v)}%" if pd.notna(v) else "").values,
                texttemplate="%{text}",
                hovertemplate="Rider: %{y}<br>Year: %{x}<br>Finish rate: %{z:.0f}%<extra></extra>",
            ))
            fig2.update_layout(
                title=t("finish_rate_heatmap_title"),
                height=max(400, len(heat) * 28),
                yaxis=dict(autorange="reversed"),
                xaxis=dict(type="category"),
            )
            st.plotly_chart(fig2, width="stretch")

            if st.session_state.get("_rel_year_source_scope") != source_scope:
                st.session_state.update(
                    rel_year_source_group=None, rel_year_source_year=None,
                    rel_year_source_mode="cell", _rel_year_source_scope=source_scope,
                )
            with st.expander(t("reliability_year_sources"), expanded=True):
                st.caption(t("classic_reliability_year_evidence_method"))
                if st.session_state.get("rel_year_source_group") not in heat.index:
                    st.session_state["rel_year_source_group"] = None
                source_name = st.selectbox(
                    t("source_display_group"), heat.index.tolist(), index=None, key="rel_year_source_group",
                )
                if st.session_state.get("rel_year_source_year") not in heat.columns:
                    st.session_state["rel_year_source_year"] = None
                source_year = st.selectbox(
                    t("season"), heat.columns.astype(int).tolist(), index=None, key="rel_year_source_year",
                )
                source_modes = {"cell": t("reliability_year_cell"), "eligibility": t("reliability_year_eligibility")}
                source_mode = st.selectbox(
                    t("metric"), list(source_modes), key="rel_year_source_mode", format_func=source_modes.get,
                )
                if source_name is not None and source_year is not None:
                    rows = load_reliability_source_rows(sel_years, selected_category)
                    try:
                        all_years = reliability_contributors(
                            rows, seasons=sel_years, rider=source_name, outcome=None,
                        )
                        annual = reliability_contributors(
                            rows, seasons=[source_year], rider=source_name, outcome=None,
                        )
                    except (TypeError, ValueError) as error:
                        st.error(t("navigation_error", reason=str(error)))
                        st.stop()
                    group = all_years["records"]
                    actual = group.assign(outcome=group["status"].map(STATUS_MAP).fillna("Other")).groupby(
                        ["season_year", "outcome"],
                    ).size()
                    expected = rel[rel["rider"].eq(source_name)].groupby(
                        ["season_year", "outcome"],
                    )["cnt"].sum()
                    index = expected.index.union(actual.index)
                    rate = heat.loc[source_name, source_year]
                    if (not actual.reindex(index, fill_value=0).eq(expected.reindex(index, fill_value=0)).all()
                            or group["season_year"].nunique() < 2
                            or not ((pd.isna(rate) and pd.isna(annual["finish_pct"]))
                                    or rate == annual["finish_pct"])):
                        st.error(t("reliability_evidence_mismatch"))
                        st.stop()
                    st.caption(t(
                        "reliability_year_source_counts", year=source_year,
                        finished=annual["finished_count"], total=annual["race_count"],
                        rate=f"{annual['finish_pct']}%" if pd.notna(annual["finish_pct"]) else "—",
                        years=group["season_year"].nunique(),
                    ))
                    st.caption(t("source_group_identity_count", count=len(all_years["name_group_rider_ids"])))
                    records = (annual["records"] if source_mode == "cell" else group).copy()
                    records["finished_input"] = records["status"].eq("INSTND")
                    records["cell_input"] = records["season_year"].eq(source_year)
                    records["category"] = records["category"].map(canonical_category)
                    st.caption(t("contributing_record_count", count=len(records)))
                    records = page_source_records(
                        records, "rel_year_source_destination",
                        scope=(source_scope, source_name, source_year, source_mode),
                    )
                    render_dataframe(records, hide_index=True, width="stretch")
                    if not records.empty:
                        render_session_actions(records, "rel_year_source_destination")

    with st.expander(t("contributing_records"), expanded=st.session_state.get("rel_source_destination") is not None or selected_group is not None):
        st.caption(t("classic_reliability_evidence_method"))
        groups = sorted(agg["rider"].unique())
        if st.session_state.get("rel_source_group") not in groups:
            st.session_state["rel_source_group"] = None
        source_rider = st.selectbox(t("source_display_group"), groups, index=None, key="rel_source_group")
        outcomes = {
            None: t("rel_source_all"), "Finished": t("rel_source_finished"),
            "DNF": "DNF", "DNF Lap 1": t("rel_source_first_lap"), "DNS": "DNS",
            "Other": t("rel_source_other"),
        }
        source_outcome = st.selectbox(t("outcome"), list(outcomes), key="rel_source_outcome",
                                     format_func=lambda value: outcomes[value])
        if source_rider is not None:
            rows = load_reliability_source_rows(sel_years, selected_category)
            try:
                cohort = reliability_contributors(rows, seasons=sel_years, rider=source_rider, outcome=source_outcome)
            except (TypeError, ValueError) as exc:
                st.error(t("navigation_error", reason=str(exc)))
                st.stop()
            parent = agg[agg["rider"].eq(source_rider)].set_index("outcome")["cnt"]
            raw_outcomes = rows.loc[rows["rider"].eq(source_rider), "status"].map(STATUS_MAP).fillna("Other").value_counts()
            mapped_outcomes = [*STATUS_MAP.values(), "Other"]
            expected_rows = int(parent.sum()) if source_outcome is None else int(parent.get(source_outcome, 0))
            if (not raw_outcomes.reindex(mapped_outcomes, fill_value=0).eq(parent.reindex(mapped_outcomes, fill_value=0)).all()
                    or cohort["race_count"] != int(parent.sum())
                    or cohort["finished_count"] != int(parent.get("Finished", 0))
                    or cohort["chart_count"] != int(parent.reindex(["Finished", "DNF", "DNF Lap 1", "DNS"], fill_value=0).sum())
                    or len(cohort["records"]) != expected_rows):
                st.error(t("reliability_evidence_mismatch"))
                st.stop()
            st.caption(t("reliability_source_counts", finished=cohort["finished_count"], total=cohort["race_count"],
                         chart=cohort["chart_count"], rate=f"{cohort['finish_pct']}%"))
            if len(cohort["name_group_rider_ids"]) > 1:
                st.caption(t("source_group_identity_count", count=len(cohort["name_group_rider_ids"])))
                st.caption(", ".join(cohort["name_group_rider_ids"]))
            records = cohort["records"].copy()
            records["category"] = records["category"].map(canonical_category)
            st.caption(t("contributing_record_count", count=len(records)))
            records = page_source_records(records, "rel_source_destination",
                                          scope=(source_scope, source_rider, source_outcome))
            render_dataframe(records, width="stretch", hide_index=True)
            if not records.empty:
                render_session_actions(records, "rel_source_destination")


# =====================================================================
# 🏢 TEAMS & CONSTRUCTORS
# =====================================================================
elif viz == "🏢 Teams & Constructors":
    st.header(t("teams_constructors_header", year=selected_year))

    tc_labels = {"teams": t("teams_label"), "constructors": t("constructors_label")}
    tc_tab = st.radio(t("view_label"), list(tc_labels), format_func=tc_labels.get,
                      horizontal=True, key="tc_tab")

    if tc_tab == "teams":
        st.subheader(t("team_performance"))

        team_pts = premier_q("""
            SELECT t.team_name AS Team, r.full_name AS Rider,
                SUM(c.points) AS Points, COUNT(*) AS source_count
            FROM classifications c
            JOIN sessions s ON c.session_id = s.session_id
            JOIN events e ON s.event_id = e.event_id
            JOIN riders r ON c.rider_id = r.rider_id
            LEFT JOIN teams t ON c.team_id = t.team_id AND t.season_year = e.season_year
            WHERE e.season_year = ? AND s.session_type IN ('RAC', 'SPR') AND c.points > 0
            GROUP BY t.team_name, r.full_name
            ORDER BY t.team_name, Points DESC
        """, [selected_year])

        if team_pts.empty:
            st.info(t("no_data")); st.stop()

        # Stacked bar: team total with rider breakdown
        team_totals = team_pts.groupby("Team")["Points"].sum().sort_values(ascending=False)
        team_order = team_totals.index.tolist()
        team_pts["team_bucket_id"] = team_pts["Team"].map(
            lambda label: None if pd.isna(label) else "team:" + json.dumps(label)
        )
        team_pts["team_rider_group_id"] = [
            "team-rider:" + json.dumps([
                None if pd.isna(row.Team) else row.Team, None if pd.isna(row.Rider) else row.Rider,
            ]) for row in team_pts.itertuples()
        ]
        parent_groups = team_pts.copy()
        source_scope = (selected_year, selected_category, tuple(parent_groups["team_rider_group_id"]))
        if st.session_state.get("_team_source_scope") != source_scope:
            for key in ("team_source_group", "team_source_rider", "team_source_destination",
                        "team_source_destination_page", "_team_source_chart"):
                st.session_state.pop(key, None)
            st.session_state["_team_source_scope"] = source_scope
        team_pts["Team"] = pd.Categorical(team_pts["Team"], categories=team_order, ordered=True)
        team_pts = team_pts.sort_values(["Team", "Points"], ascending=[True, False])

        fig = px.bar(team_pts, x="Team", y="Points", color="Rider", barmode="stack",
                     title=t("team_points_title", year=selected_year),
                     labels={"Points": t("total_points_label")},
                     custom_data=["team_bucket_id", "team_rider_group_id"])
        fig.update_layout(height=500, xaxis_tickangle=-45)
        team_selection = st.plotly_chart(
            fig, width="stretch", key=f"team_performance_{source_scope}",
            on_select="rerun", selection_mode="points",
        )

        # Team championship progression
        st.subheader(t("team_progression"))
        team_prog = premier_q("""
            SELECT e.short_name, e.date_end, t.team_name AS Team,
                SUM(c.points) AS pts, COUNT(*) AS source_count
            FROM classifications c
            JOIN sessions s ON c.session_id = s.session_id
            JOIN events e ON s.event_id = e.event_id
            LEFT JOIN teams t ON c.team_id = t.team_id AND t.season_year = e.season_year
            WHERE e.season_year = ? AND s.session_type IN ('RAC', 'SPR') AND c.points > 0
            GROUP BY e.short_name, e.date_end, t.team_name
            ORDER BY e.date_end
        """, [selected_year])

        if not team_prog.empty:
            team_prog["season_year"] = selected_year
            team_prog["team_progression_group_id"] = [
                "team-gp:" + json.dumps([
                    None if pd.isna(row["short_name"]) else row["short_name"],
                    None if pd.isna(row["date_end"]) else str(row["date_end"]),
                    None if pd.isna(row["Team"]) else row["Team"],
                ]) for _, row in team_prog.iterrows()
            ]
            evts = team_prog.drop_duplicates("short_name").sort_values("date_end")["short_name"].tolist()
            agg = team_prog.groupby(["short_name", "Team"])["pts"].sum().reset_index()
            agg["eo"] = agg["short_name"].map({e: i for i, e in enumerate(evts)})
            agg = agg.sort_values("eo")
            agg["cum"] = agg.groupby("Team")["pts"].cumsum()
            agg["team_prefix_id"] = [
                "team-prefix:" + json.dumps([row["Team"], row["short_name"]])
                for _, row in agg.iterrows()
            ]
            top_teams = agg.groupby("Team")["cum"].max().nlargest(8).index.tolist()

            fig2 = px.line(agg[agg["Team"].isin(top_teams)], x="short_name", y="cum",
                           color="Team", markers=True,
                           custom_data=["team_prefix_id"],
                           title=t("team_pts_progression_title", year=selected_year),
                           labels={"short_name": t("grand_prix_label"), "cum": t("cumulative_points_label")},
                           category_orders={"short_name": evts})
            fig2.update_layout(height=450, xaxis_tickangle=-45)
            progression_selection = st.plotly_chart(
                fig2, width="stretch", key=f"team_progression_{selected_year}_{selected_category}",
                on_select="rerun", selection_mode="points",
            )
            prefix_points = {row["team_prefix_id"]: row for _, row in agg.iterrows()}
            progression_scope = (selected_year, selected_category, tuple(prefix_points))
            if st.session_state.get("_team_progression_source_scope") != progression_scope:
                st.session_state["team_progression_source_point"] = None
                st.session_state["_team_progression_source_scope"] = progression_scope
                st.session_state.pop("_team_progression_source_chart", None)
            try:
                selected = selected_chart_group(
                    progression_selection["selection"]["points"],
                    agg.loc[agg["Team"].isin(top_teams), "team_prefix_id"].tolist(),
                )
            except ValueError as error:
                st.error(t("navigation_error", reason=str(error)))
                st.stop()
            if selected is None:
                st.session_state.pop("_team_progression_source_chart", None)
            elif st.session_state.get("_team_progression_source_chart") != selected:
                st.session_state["team_progression_source_point"] = selected
                st.session_state["_team_progression_source_chart"] = selected
            if st.session_state.get("team_progression_source_point") not in prefix_points:
                st.session_state["team_progression_source_point"] = None
            chosen = st.selectbox(
                t("team_progression_source_point"), list(prefix_points), index=None,
                key="team_progression_source_point",
                format_func=lambda value: (
                    f"{prefix_points[value]['Team']} · {prefix_points[value]['short_name']} · "
                    f"{prefix_points[value]['cum']:g}"
                ),
            )
            if chosen is not None:
                point = agg[agg["team_prefix_id"].eq(chosen)]
                prefix = agg[
                    agg["Team"].eq(prefix_points[chosen]["Team"])
                    & agg["eo"].le(prefix_points[chosen]["eo"])
                ]
                groups = team_prog[
                    team_prog["Team"].eq(prefix_points[chosen]["Team"])
                    & team_prog["short_name"].isin(prefix["short_name"])
                ]
                raw = load_team_progression_source_rows(groups, selected_year, selected_category)
                try:
                    evidence = team_progression_contributors(raw, groups, point, event_order=evts)
                except (TypeError, ValueError) as error:
                    st.error(t("navigation_error", reason=str(error)))
                    st.stop()
                with st.expander(t("contributing_records"), expanded=True):
                    st.caption(t("classic_team_progression_evidence_method"))
                    st.caption(f"{t('source_rider_id')}: {', '.join(evidence['rider_ids'])}")
                    group_page = page_source_records(
                        evidence["source_groups"], "team_progression_group_source",
                        scope=(progression_scope, chosen), identity_columns=("team_progression_group_id",),
                    )
                    render_dataframe(group_page, hide_index=True, width="stretch")
                    records = page_source_records(
                        evidence["records"], "team_progression_source_destination",
                        scope=(progression_scope, chosen),
                    )
                    render_dataframe(records, hide_index=True, width="stretch")
                    render_session_actions(records, "team_progression_source_destination")

        # Team results table
        st.subheader(t("team_standings"))
        team_table = team_totals.reset_index()
        team_table.columns = ["Team", "Points"]
        team_table.insert(0, "Pos", range(1, len(team_table) + 1))
        render_dataframe(team_table, width="stretch", hide_index=True)
        chart_groups = set(parent_groups.loc[parent_groups["Team"].notna(), "team_rider_group_id"])
        try:
            selected_group = selected_chart_group(
                team_selection["selection"]["points"], chart_groups, identity_index=1,
            )
        except ValueError as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
        if selected_group is None:
            st.session_state.pop("_team_source_chart", None)
        elif st.session_state.get("_team_source_chart") != selected_group:
            parent = parent_groups[parent_groups["team_rider_group_id"].eq(selected_group)].iloc[0]
            st.session_state["team_source_group"] = parent["team_bucket_id"]
            st.session_state["team_source_rider"] = selected_group
            st.session_state["_team_source_chart"] = selected_group

        with st.expander(t("contributing_records"),
                         expanded=st.session_state.get("team_source_group") is not None):
            st.caption(t("classic_team_evidence_method"))
            labels = {
                "team:" + json.dumps(label): label for label in team_order
            }
            if st.session_state.get("team_source_group") not in labels:
                st.session_state["team_source_group"] = None
            source_team = st.selectbox(
                t("teams_label"), list(labels), index=None, key="team_source_group",
                format_func=lambda value: f"{labels[value]} · {value}",
            )
            if source_team is not None:
                selected_parents = parent_groups[parent_groups["team_bucket_id"].eq(source_team)]
                rider_labels = selected_parents.set_index("team_rider_group_id")["Rider"].to_dict()
                all_rider_groups = "__all_rider_name_groups__"
                rider_options = [all_rider_groups, *rider_labels]
                if st.session_state.get("team_source_rider") not in (None, *rider_options):
                    st.session_state["team_source_rider"] = None
                rider_choice = st.selectbox(
                    t("source_display_group"), rider_options, index=None, key="team_source_rider",
                    format_func=lambda value: t("team_source_all") if value == all_rider_groups
                    else f"{rider_labels[value]} · {value}",
                )
                source_rider = None if rider_choice == all_rider_groups else rider_choice
                rows = load_team_source_rows(parent_groups, selected_year, selected_category)
                try:
                    evidence = team_contributors(rows, parent_groups, team_bucket_id=source_team)
                except (TypeError, ValueError) as error:
                    st.error(t("navigation_error", reason=str(error)))
                    st.stop()
                if evidence["team_total_points"] != team_totals.loc[labels[source_team]]:
                    st.error(t("team_evidence_mismatch"))
                    st.stop()
                render_dataframe(evidence["rider_groups"][["Team", "Rider", "Points", "source_count", "rider_ids"]],
                             hide_index=True, width="stretch")
                st.caption(t("source_group_identity_count", count=len(evidence["rider_ids"])))
                st.caption(", ".join(evidence["rider_ids"]))
                records = evidence["records"]
                if source_rider is not None:
                    records = records[records["team_rider_group_id"].eq(source_rider)]
                records = records.copy()
                records["category"] = records["category"].map(canonical_category)
                st.caption(t("contributing_record_count", count=len(records)))
                records = page_source_records(
                    records, "team_source_destination",
                    scope=(source_scope, source_team, source_rider),
                )
                render_dataframe(records, hide_index=True, width="stretch")
                if not records.empty:
                    render_session_actions(records, "team_source_destination")

    else:  # Constructors
        st.subheader(t("constructor_performance"))
        st.caption(t("constructor_performance_caption"))

        const_data = premier_q("""
            SELECT COALESCE(c.constructor_name, t.constructor) AS Constructor, r.full_name AS Rider,
                CASE WHEN COUNT(c.points)=COUNT(*) THEN SUM(c.points) END AS Points,
                COUNT(*) AS source_count
            FROM classifications c
            JOIN sessions s ON c.session_id = s.session_id
            JOIN events e ON s.event_id = e.event_id
            JOIN riders r ON c.rider_id = r.rider_id
            LEFT JOIN teams t ON c.team_id = t.team_id AND t.season_year = e.season_year
            WHERE e.season_year = ? AND s.session_type IN ('RAC', 'SPR')
                AND COALESCE(c.constructor_name, t.constructor) IS NOT NULL
            GROUP BY COALESCE(c.constructor_name, t.constructor), r.full_name
        """, [selected_year])

        if const_data.empty:
            st.info(t("no_data")); st.stop()
        const_data["Points"] = pd.to_numeric(const_data["Points"])

        # Compute avg points per rider per constructor
        const_avg = const_data.groupby("Constructor").agg(
            Total_Points=("Points", complete_points),
            Riders=("Rider", "nunique"),
            Avg_Per_Rider=("Points", lambda values: complete_points(values) / len(values)),
        ).reset_index().sort_values("Avg_Per_Rider", ascending=False)
        const_avg["Avg_Per_Rider"] = const_avg["Avg_Per_Rider"].round(1)
        const_data = const_data.reset_index(drop=True)
        const_data["constructor_group_id"] = const_data["Constructor"].map(lambda label: f"constructor:{label}")
        const_avg["constructor_group_id"] = const_avg["Constructor"].map(lambda label: f"constructor:{label}")
        const_data["rider_name_group_id"] = [
            "constructor-rider:" + json.dumps(
                [row["Constructor"], None if pd.isna(row["Rider"]) else row["Rider"]], ensure_ascii=True,
            )
            for _, row in const_data.iterrows()
        ]
        parent_groups = const_data.copy()
        source_scope = (selected_category, int(selected_year))
        if st.session_state.get("_constructor_evidence_scope") != source_scope:
            st.session_state.update(
                constructor_source_group=None, constructor_source_rider=None,
                constructor_source_destination=None,
                _constructor_evidence_scope=source_scope, _constructor_source_chart={},
            )
        constructor_selections = []

        # Side-by-side: avg vs total
        col_l, col_r = st.columns(2)
        with col_l:
            fig = px.bar(const_avg, x="Constructor", y="Avg_Per_Rider",
                         text="Avg_Per_Rider",
                         title=t("avg_points_per_rider"),
                         color="Constructor", custom_data=["constructor_group_id"])
            fig.update_layout(height=400, showlegend=False)
            fig.update_traces(textposition="outside")
            selection = st.plotly_chart(fig, width="stretch", key=f"constructor_average_{source_scope}",
                                        on_select="rerun", selection_mode="points")
            constructor_selections.append(("average", selection, const_avg["constructor_group_id"].tolist()))

        with col_r:
            fig2 = px.bar(const_avg, x="Constructor", y="Total_Points",
                          text="Total_Points",
                          title=t("total_points_all_riders"),
                          color="Constructor", custom_data=["constructor_group_id"])
            fig2.update_layout(height=400, showlegend=False)
            fig2.update_traces(textposition="outside")
            selection = st.plotly_chart(fig2, width="stretch", key=f"constructor_total_{source_scope}",
                                        on_select="rerun", selection_mode="points")
            constructor_selections.append(("total", selection, const_avg["constructor_group_id"].tolist()))

        # Rider breakdown per constructor
        st.subheader(t("rider_points_by_constructor"))
        const_order = const_avg["Constructor"].tolist()
        const_data["Constructor"] = pd.Categorical(const_data["Constructor"],
                                                    categories=const_order, ordered=True)
        fig3 = px.bar(const_data.sort_values(["Constructor", "Points"], ascending=[True, False]),
                      x="Constructor", y="Points", color="Rider", barmode="stack",
                      title=t("constructor_points_breakdown", year=selected_year),
                      custom_data=["rider_name_group_id"])
        fig3.update_layout(height=500, xaxis_tickangle=-45)
        selection = st.plotly_chart(fig3, width="stretch", key=f"constructor_riders_{source_scope}",
                                    on_select="rerun", selection_mode="points")
        constructor_selections.append(("rider", selection, parent_groups["rider_name_group_id"].tolist()))

        # Constructor comparison across years
        st.subheader(t("constructor_avg_across_seasons"))
        const_multi = premier_q("""
            SELECT sub.season_year AS Year, sub.constructor AS Constructor,
                AVG(sub.rider_pts) AS Avg_Per_Rider
            FROM (
                SELECT e2.season_year, COALESCE(c2.constructor_name, t2.constructor) AS constructor,
                    r2.rider_id, CASE WHEN COUNT(c2.points)=COUNT(*)
                        THEN SUM(c2.points) END AS rider_pts
                FROM classifications c2
                JOIN sessions s2 ON c2.session_id = s2.session_id
                JOIN events e2 ON s2.event_id = e2.event_id
                JOIN riders r2 ON c2.rider_id = r2.rider_id
                LEFT JOIN teams t2 ON c2.team_id = t2.team_id AND t2.season_year = e2.season_year
                WHERE s2.session_type IN ('RAC', 'SPR')
                    AND COALESCE(c2.constructor_name, t2.constructor) IS NOT NULL
                GROUP BY e2.season_year, COALESCE(c2.constructor_name, t2.constructor), r2.rider_id
            ) sub
            GROUP BY sub.season_year, sub.constructor
            HAVING COUNT(sub.rider_pts)=COUNT(*)
            ORDER BY sub.season_year
        """)

        if not const_multi.empty:
            const_multi["Avg_Per_Rider"] = const_multi["Avg_Per_Rider"].round(1)
            const_multi["Year"] = const_multi["Year"].astype(str)
            fig4 = px.line(const_multi, x="Year", y="Avg_Per_Rider", color="Constructor",
                           markers=True,
                           title=t("constructor_avg_yoy_title"),
                           labels={"Avg_Per_Rider": t("avg_pts_rider_label")})
            fig4.update_layout(height=450)
            st.plotly_chart(fig4, width="stretch")

        # Summary table
        st.subheader(t("constructor_summary"))
        const_avg_display = const_avg[["Constructor", "Riders", "Avg_Per_Rider", "Total_Points"]].copy()
        const_avg_display.columns = ["Constructor", "Riders", "Avg Pts/Rider", "Total Points"]
        render_dataframe(const_avg_display, width="stretch", hide_index=True)
        chart_state = st.session_state.setdefault("_constructor_source_chart", {})
        for channel, selection, groups in constructor_selections:
            try:
                selected_group = selected_chart_group(selection["selection"]["points"], groups)
            except ValueError as error:
                st.error(t("navigation_error", reason=str(error)))
                st.stop()
            if selected_group is None:
                chart_state.pop(channel, None)
            elif chart_state.get(channel) != selected_group:
                if channel == "rider":
                    parent = parent_groups[parent_groups["rider_name_group_id"].eq(selected_group)].iloc[0]
                    st.session_state["constructor_source_group"] = parent["constructor_group_id"]
                    st.session_state["constructor_source_rider"] = selected_group
                else:
                    st.session_state["constructor_source_group"] = selected_group
                    st.session_state["constructor_source_rider"] = None
                chart_state[channel] = selected_group

        with st.expander(t("contributing_records"),
                         expanded=st.session_state.get("constructor_source_group") is not None):
            st.caption(t("classic_constructor_evidence_method"))
            labels = const_avg.set_index("constructor_group_id")["Constructor"].to_dict()
            if st.session_state.get("constructor_source_group") not in labels:
                st.session_state["constructor_source_group"] = None
            source_constructor = st.selectbox(
                t("constructors_label"), list(labels), index=None, key="constructor_source_group",
                format_func=lambda value: f"{labels[value]} · {value}",
            )
            if source_constructor is not None:
                selected_parents = parent_groups[parent_groups["constructor_group_id"].eq(source_constructor)]
                rider_labels = selected_parents.set_index("rider_name_group_id")["Rider"].to_dict()
                all_rider_groups = "__all_rider_name_groups__"
                rider_options = [all_rider_groups, *rider_labels]
                if st.session_state.get("constructor_source_rider") not in (None, *rider_options):
                    st.session_state["constructor_source_rider"] = None
                rider_choice = st.selectbox(
                    t("source_display_group"), rider_options, index=None, key="constructor_source_rider",
                    format_func=lambda value: t("constructor_source_all") if value == all_rider_groups
                    else f"{rider_labels[value]} · {value}",
                )
                source_rider = None if rider_choice == all_rider_groups else rider_choice
                rows = load_constructor_source_rows(parent_groups, selected_year, selected_category)
                try:
                    evidence = constructor_contributors(rows, parent_groups, constructor_group_id=source_constructor)
                except (TypeError, ValueError) as error:
                    st.error(t("navigation_error", reason=str(error)))
                    st.stop()
                parent = const_avg[const_avg["constructor_group_id"].eq(source_constructor)].iloc[0]
                metrics = {
                    "total_points": "Total_Points", "avg_per_rider": "Avg_Per_Rider", "rider_count": "Riders",
                }
                if any(
                    not ((pd.isna(evidence[key]) and pd.isna(parent[column]))
                         or evidence[key] == parent[column])
                    for key, column in metrics.items()
                ):
                    st.error(t("constructor_evidence_mismatch"))
                    st.stop()
                render_dataframe(evidence["rider_groups"][["Constructor", "Rider", "Points", "source_count", "rider_ids"]],
                             hide_index=True, width="stretch")
                st.caption(t("source_group_identity_count", count=len(evidence["rider_ids"])))
                st.caption(", ".join(evidence["rider_ids"]))
                records = evidence["records"]
                if source_rider is not None:
                    records = records[records["rider_name_group_id"].eq(source_rider)]
                records = records.copy()
                records["category"] = records["category"].map(canonical_category)
                st.caption(t("contributing_record_count", count=len(records)))
                records = page_source_records(
                    records, "constructor_source_destination",
                    scope=(source_scope, source_constructor, source_rider),
                )
                render_dataframe(records, hide_index=True, width="stretch")
                if not records.empty:
                    render_session_actions(records, "constructor_source_destination")


# =====================================================================
# 🏁 GRID ADVANTAGE
# =====================================================================
elif viz == "🏁 Grid Advantage":
    st.header(t("grid_advantage_header"))
    st.caption(t("qualifying_proxy_method"))

    st.session_state.setdefault("grid_yrs", year_list)
    sel_yrs = st.multiselect(t("seasons"), year_list, key="grid_yrs")
    race_labels = {"RAC": t("main_race"), "SPR": t("sprint_race"), "both": t("both")}
    race_type = st.radio(t("race_type_label"), list(race_labels), key="grid_race_type",
                         format_func=lambda value: race_labels[value], horizontal=True)

    if not sel_yrs:
        st.info(t("select_season")); st.stop()

    types = ["RAC", "SPR"] if race_type == "both" else [race_type]
    proxy_rows = load_qualifying_proxy(selected_category)
    grid_data = proxy_rows[
        proxy_rows["season_year"].isin(sel_yrs) & proxy_rows["session_type"].isin(types)
    ]

    if grid_data.empty:
        st.info(t("qualifying_proxy_unavailable")); st.stop()

    col1, col2 = st.columns(2)
    max_grid = int(grid_data["grid_pos"].max())
    st.session_state.setdefault("grid_finish_top", 3)
    if st.session_state.get("grid_start_top") not in range(1, max_grid + 1):
        st.session_state["grid_start_top"] = min(10, max_grid)
    with col1:
        top_x = st.slider(t("finish_top_x"), 1, 10, key="grid_finish_top")
    with col2:
        max_y = st.slider(t("starting_from_y"), 1, max_grid, key="grid_start_top")

    # --- Key metric tile ---
    contributors = grid_contributors(proxy_rows, seasons=sel_yrs, race_types=types,
                                     max_grid=max_y, max_finish=top_x)
    total_xy, in_top_xy, pct_xy = contributors["total"], contributors["in_top_count"], contributors["pct"]
    pct_label = f"{pct_xy}%" if pd.notna(pct_xy) else "—"

    st.markdown(f"""
    <div style="background: linear-gradient(135deg, #1a5276, #2e86c1); border-radius: 12px;
         padding: 20px; text-align: center; margin: 10px 0;">
        <span style="font-size: 3em; font-weight: bold; color: white;">{pct_label}</span><br>
        <span style="font-size: 1.1em; color: #d5e8f0;">
            {t("grid_pct_of_riders", max_y=max_y, top_x=top_x)}
        </span><br>
        <span style="font-size: 0.9em; color: #aed6f1;">
            {t("grid_pct_starts", count=in_top_xy, total=total_xy)}
        </span>
    </div>
    """, unsafe_allow_html=True)

    # --- Bar chart: % for each starting-from-top-Y ---
    results = []
    for grid_pos in range(1, max_y + 1):
        cohort = grid_contributors(proxy_rows, seasons=sel_yrs, race_types=types,
                                   max_grid=grid_pos, max_finish=top_x)
        results.append({"Starting from top": grid_pos, "pct": cohort["pct"],
                        "Count": cohort["total"], "In top": cohort["in_top_count"],
                        "source_group": f"top:{grid_pos}"})

    res_df = pd.DataFrame(results)

    fig = px.bar(res_df, x="Starting from top", y="pct", text="pct",
                 custom_data=["source_group"],
                 title=t("grid_pct_title", top_x=top_x),
                 color="pct", color_continuous_scale="Greens",
                 labels={"pct": t("finished_top_x_pct", top_x=top_x)})
    fig.update_layout(height=450, coloraxis_showscale=False, xaxis=dict(dtick=1))
    fig.update_traces(texttemplate="%{text}%", textposition="outside")
    source_scope = (selected_category, tuple(sorted(sel_yrs)), race_type, top_x, max_y)
    if st.session_state.get("_grid_evidence_scope") != source_scope:
        st.session_state.update(
            grid_source_threshold=max_y, grid_source_metric="starters", grid_source_destination=None,
            _grid_evidence_scope=source_scope, _grid_source_chart=None,
        )
    selection = st.plotly_chart(fig, width="stretch", key=f"grid_conversion_{source_scope}",
                                on_select="rerun", selection_mode="points")
    st.caption(t("touch_source_controls", controls=t("contributing_records")))
    source_groups = {f"top:{value}": value for value in range(1, max_y + 1)}
    try:
        selected_group = selected_chart_group(selection["selection"]["points"], list(source_groups))
    except ValueError as exc:
        st.error(t("navigation_error", reason=str(exc)))
        st.stop()
    if selected_group is not None and st.session_state.get("_grid_source_chart") != (source_scope, selected_group):
        st.session_state["grid_source_threshold"] = source_groups[selected_group]
        st.session_state["_grid_source_chart"] = (source_scope, selected_group)
    with st.expander(t("contributing_records"), expanded=st.session_state.get("grid_source_destination") is not None or selected_group is not None):
        st.caption(t("classic_grid_evidence_method"))
        source_top = st.selectbox(t("grid_source_threshold"), list(range(1, max_y + 1)),
                                 key="grid_source_threshold")
        metric = st.selectbox(t("metric"), ["starters", "in_top"], key="grid_source_metric",
                              format_func=lambda value: t(f"grid_source_{value}"))
        cohort = grid_contributors(proxy_rows, seasons=sel_yrs, race_types=types,
                                   max_grid=source_top, max_finish=top_x)
        source_pct = f"{cohort['pct']}%" if pd.notna(cohort["pct"]) else "—"
        st.caption(t("grid_source_scope", grid=source_top, finish=top_x, total=cohort["total"],
                     count=cohort["in_top_count"], rate=source_pct))
        records = cohort[metric].copy()
        records["category"] = records["category"].map(canonical_category)
        st.caption(t("contributing_record_count", count=len(records)))
        records = page_source_records(records, "grid_source_destination",
                                      scope=(source_scope, source_top, metric))
        render_dataframe(records, width="stretch", hide_index=True)
        if not records.empty:
            render_session_actions(records, "grid_source_destination")

    # --- Heatmap: grid position vs finish position (raw counts) ---
    st.subheader(t("grid_finish_frequency"))
    st.caption(t("grid_finish_frequency_caption"))
    heat = grid_data[(grid_data["grid_pos"] <= 15) & (grid_data["finish_pos"] <= 15)].copy()
    if not heat.empty:
        heat_pivot = heat.groupby(["grid_pos", "finish_pos"]).size().reset_index(name="count")
        heat_matrix = heat_pivot.pivot_table(index="grid_pos", columns="finish_pos",
                                              values="count", fill_value=0)
        fig2 = go.Figure(data=go.Heatmap(
            z=heat_matrix.values,
            x=[f"P{int(c)}" for c in heat_matrix.columns],
            y=[f"Grid {int(r)}" for r in heat_matrix.index],
            colorscale="YlOrRd",
            text=heat_matrix.values, texttemplate="%{text}",
            hovertemplate="Grid: %{y}<br>Finish: %{x}<br>Count: %{z}<extra></extra>",
        ))
        fig2.update_layout(
            height=500, title=t("grid_vs_finish_freq_title"),
            xaxis_title=t("finish_position"), yaxis_title=t("grid_position"),
            yaxis=dict(autorange="reversed"),
        )
        st.plotly_chart(fig2, width="stretch")

    # --- Heatmap: % finishing in top X when starting from top Y ---
    st.subheader(t("conversion_rate_subheader"))
    st.caption(t("conversion_rate_caption"))
    max_hx = min(10, top_x + 5)
    max_hy = min(max_grid, max_y + 5)
    conv_data = []
    for y in range(1, max_hy + 1):
        row = []
        for x in range(1, max_hx + 1):
            starters = grid_data[grid_data["grid_pos"] <= y]
            count = len(starters)
            in_top = len(starters[starters["finish_pos"] <= x])
            row.append(round(in_top / count * 100, 1) if count > 0 else np.nan)
        conv_data.append(row)

    conv_matrix = np.array(conv_data)
    fig3 = go.Figure(data=go.Heatmap(
        z=conv_matrix,
        x=[f"Top {x}" for x in range(1, max_hx + 1)],
        y=[f"Grid ≤ {y}" for y in range(1, max_hy + 1)],
        colorscale=[[0, "#fff5f0"], [0.5, "#fcbba1"], [1.0, "#a50f15"]],
        zmin=0, zmax=100,
        text=[[f"{value}%" if np.isfinite(value) else "" for value in row] for row in conv_matrix],
        texttemplate="%{text}",
        hovertemplate="Starting from: %{y}<br>Finishing in: %{x}<br>Rate: %{z:.1f}%<extra></extra>",
    ))
    fig3.update_layout(
        height=max(450, max_hy * 28),
        title=t("conversion_rate_title"),
        xaxis_title=t("finish_pos_top_x"),
        yaxis_title=t("grid_pos_top_y"),
        yaxis=dict(autorange="reversed"),
    )
    st.plotly_chart(fig3, width="stretch")

    extra_scope = (source_scope, max_hx, max_hy)
    if st.session_state.get("_grid_extra_source_scope") != extra_scope:
        st.session_state["grid_extra_source_metric"] = None
        st.session_state["_grid_extra_source_scope"] = extra_scope
        st.session_state.pop("_grid_extra_source_chart", None)

    # Trend: has grid advantage changed over the years?
    if len(sel_yrs) > 1:
        st.subheader(t("grid_trend_subheader"))
        st.caption(t("grid_trend_caption", top_x=top_x))
        trend = []
        for yr in sorted(sel_yrs):
            yr_data = grid_data[grid_data["season_year"] == yr]
            top3_start = yr_data[yr_data["grid_pos"] <= 3]
            total = len(top3_start)
            in_top = len(top3_start[top3_start["finish_pos"] <= top_x])
            pct = round(in_top / total * 100, 1) if total > 0 else np.nan
            trend.append({"Year": str(int(yr)), "Top 3 grid → top " + str(top_x) + " %": pct})
        trend_df = pd.DataFrame(trend)
        trend_col = f"Top 3 grid → top {top_x} %"
        fig4 = px.line(trend_df, x="Year", y=trend_col, markers=True,
                       title=t("front_row_conversion_title", top_x=top_x),
                       text=trend_col, custom_data=["Year"])
        fig4.update_traces(texttemplate="%{text}%", textposition="top center")
        fig4.update_layout(height=380, xaxis=dict(type="category"))
        trend_selection = st.plotly_chart(
            fig4, width="stretch", key=f"grid_year_trend_{extra_scope}",
            on_select="rerun", selection_mode="points",
        )
        try:
            selected_year = selected_chart_group(
                trend_selection["selection"]["points"], trend_df.loc[trend_df[trend_col].notna(), "Year"].tolist(),
            )
        except ValueError as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
        if selected_year is None:
            st.session_state.pop("_grid_extra_source_chart", None)
        elif st.session_state.get("_grid_extra_source_chart") != selected_year:
            st.session_state["grid_extra_source_metric"] = "trend"
            st.session_state["grid_extra_source_year"] = int(selected_year)
            st.session_state["_grid_extra_source_chart"] = selected_year

    modes = {"conversion": t("conversion_rate_subheader")}
    if not heat.empty:
        modes["frequency"] = t("grid_finish_frequency")
    if len(sel_yrs) > 1:
        modes["trend"] = t("grid_trend_subheader")
    if st.session_state.get("grid_extra_source_metric") not in modes:
        st.session_state["grid_extra_source_metric"] = None
    source_metric = st.selectbox(
        t("grid_extra_source_metric"), list(modes), index=None, key="grid_extra_source_metric",
        format_func=modes.get,
    )
    records = None
    if source_metric == "trend":
        if st.session_state.get("grid_extra_source_year") not in sel_yrs:
            st.session_state["grid_extra_source_year"] = None
        source_year = st.selectbox(
            t("season"), sorted(sel_yrs), index=None, key="grid_extra_source_year",
        )
        if source_year is not None:
            cohort = grid_contributors(
                proxy_rows, seasons=[source_year], race_types=types, max_grid=3, max_finish=top_x,
            )
            expected = trend_df.loc[trend_df["Year"].eq(str(source_year)), trend_col].iloc[0]
            if not ((pd.isna(expected) and pd.isna(cohort["pct"])) or expected == cohort["pct"]):
                st.error(t("navigation_error", reason="Year-trend inputs do not match the displayed rate"))
                st.stop()
            records = cohort["starters"].copy()
            records["in_top_input"] = records["finish_pos"].le(top_x)
            st.caption(t("grid_source_scope", grid=3, finish=top_x, total=cohort["total"],
                         count=cohort["in_top_count"], rate=f"{cohort['pct']}%" if pd.notna(cohort["pct"]) else "—"))
            record_scope = (extra_scope, source_metric, source_year)
    elif source_metric is not None:
        grids = (heat_matrix.index.astype(int).tolist() if source_metric == "frequency"
                 else list(range(1, max_hy + 1)))
        finishes = (heat_matrix.columns.astype(int).tolist() if source_metric == "frequency"
                    else list(range(1, max_hx + 1)))
        for key, options in (("grid_extra_source_grid", grids), ("grid_extra_source_finish", finishes)):
            if st.session_state.get(key) not in options:
                st.session_state[key] = None
        source_grid = st.selectbox(
            t("grid_position"), grids, index=None, key="grid_extra_source_grid")
        source_finish = st.selectbox(
            t("finish_position"), finishes, index=None, key="grid_extra_source_finish")
        if source_grid is not None and source_finish is not None:
            if source_metric == "frequency":
                records = heat[
                    heat["grid_pos"].eq(source_grid) & heat["finish_pos"].eq(source_finish)
                ].copy()
                if len(records) != heat_matrix.loc[source_grid, source_finish]:
                    st.error(t("navigation_error", reason="Frequency-cell source count does not match the chart"))
                    st.stop()
            else:
                cohort = grid_contributors(
                    proxy_rows, seasons=sel_yrs, race_types=types,
                    max_grid=source_grid, max_finish=source_finish,
                )
                expected = conv_matrix[source_grid - 1, source_finish - 1]
                if not ((pd.isna(expected) and pd.isna(cohort["pct"])) or expected == cohort["pct"]):
                    st.error(t("navigation_error", reason="Conversion-cell inputs do not match the displayed rate"))
                    st.stop()
                records = cohort["starters"].copy()
                records["in_top_input"] = records["finish_pos"].le(source_finish)
                st.caption(t("grid_source_scope", grid=source_grid, finish=source_finish,
                             total=cohort["total"], count=cohort["in_top_count"],
                             rate=f"{cohort['pct']}%" if pd.notna(cohort["pct"]) else "—"))
            record_scope = (extra_scope, source_metric, source_grid, source_finish)
    if records is not None:
        with st.expander(t("contributing_records"), expanded=True):
            st.caption(t("classic_grid_additional_evidence_method"))
            st.caption(t("classic_grid_evidence_method"))
            st.caption(t("contributing_record_count", count=len(records)))
            records = page_source_records(records, "grid_extra_source_destination", scope=record_scope)
            render_dataframe(records, hide_index=True, width="stretch")
            if not records.empty:
                render_session_actions(records, "grid_extra_source_destination")


# =====================================================================
# 🏟 CIRCUITS
# =====================================================================
elif viz == "🏟 Circuits":
    st.header(t("circuit_analysis_header"))

    circuit_events = q("""
        SELECT event_id, circuit_name, circuit_place, country_name, season_year
        FROM events WHERE circuit_name IS NOT NULL AND circuit_place IS NOT NULL
    """)
    if not circuit_events.empty and st.session_state.get("_circuit_year") is not None:
        circuit_events = circuit_events[circuit_events["season_year"].eq(st.session_state["_circuit_year"])]
    if circuit_events.empty:
        st.info(t("no_data")); st.stop()

    circuit_events["circuit_key"] = [
        circuit_key(row.circuit_name, row.circuit_place)
        for row in circuit_events.itertuples()
    ]
    circuits = circuit_events.drop_duplicates("circuit_key").sort_values("circuit_name")
    circuit_labels = {r.circuit_key: f"{r.circuit_name}, {r.circuit_place}"
                      for _, r in circuits.iterrows()}
    circuit_list = list(circuit_labels.keys())
    requested_circuit = st.session_state.pop("_requested_circuit_key", None)
    if requested_circuit is not None and requested_circuit not in circuit_list:
        st.error(t("navigation_error", reason="Requested physical circuit is unavailable in this source scope"))
        st.stop()

    if st.session_state.get("circuit_selection") not in circuit_list:
        st.session_state["circuit_selection"] = circuit_list[0]
    sel_circuit = st.sidebar.selectbox(t("circuit_label"), circuit_list, key="circuit_selection",
                                       format_func=lambda x: circuit_labels[x])

    circuit_info = circuits[circuits["circuit_key"] == sel_circuit].iloc[0]
    circuit_event_ids = sorted(circuit_events.loc[
        circuit_events["circuit_key"] == sel_circuit, "event_id"
    ].unique())
    circuit_placeholders = ", ".join("?" for _ in circuit_event_ids)
    cd = premier_q(f"""
        SELECT e.circuit_name, e.short_name, e.circuit_place, e.country_name,
            e.season_year, s.category, r.full_name AS rider, COALESCE(c.constructor_name, t.constructor) AS constructor,
            COALESCE(ta.canonical_name, t.team_name) AS team_name,
            c.position, c.points, c.best_lap_time, c.top_speed,
            e.event_id, s.session_id, c.rider_id, s.session_label, s.session_type,
            s.status AS session_status, c.source_kind
        FROM classifications c
        JOIN sessions s ON c.session_id = s.session_id
        JOIN events e ON s.event_id = e.event_id
        JOIN riders r ON c.rider_id = r.rider_id
        LEFT JOIN teams t ON c.team_id = t.team_id AND t.season_year = e.season_year
        LEFT JOIN team_aliases ta ON t.team_name = ta.team_name
        WHERE s.session_type = 'RAC' AND e.event_id IN ({circuit_placeholders})
    """, circuit_event_ids)

    st.subheader(f"📍 {circuit_info.circuit_name}")
    st.caption(str(circuit_info.circuit_place))
    if st.session_state.get("_circuit_year") is not None:
        st.caption(f"{t('season')}: {st.session_state['_circuit_year']}")
    if st.session_state.get("_circuit_class"):
        st.caption(f"{t('category')}: {st.session_state['_circuit_class']}")
    if not cd.empty:
        st.caption(t("seasons_in_db", seasons=", ".join(
            str(int(y)) for y in sorted(cd["season_year"].unique())
        )))

    details = circuit_details(circuit_info.circuit_name)
    if details is not None:
        record = details.get("attendance_record")
        fact_columns = st.columns(3 if record else 2)
        distance, turns = fact_columns[:2]
        distance.metric(t("circuit_distance"), f"{details['length_km']:.3f} km")
        turns.metric(t("circuit_turns"), details["turns"])
        if record:
            fact_columns[2].metric(t("circuit_record_attendance"), f"{record['count']:,}")
        st.caption(f"[{t('circuit_facts_source')}]({details['facts_source']})")
        if details.get("facts_verified"):
            st.caption(t("circuit_facts_verified", date=details["facts_verified"]))
        if record:
            st.caption(t("circuit_attendance_scope", year=record["year"],
                         scope=t(f"attendance_{record['scope']}")))
            st.caption(f"[{t('circuit_attendance_source')}]({record['source']})")
    render_circuit_outline(circuit_info.circuit_name, key="history_circuit_outline")
    st.divider()

    if cd.empty:
        st.info(t("no_race_data")); st.stop()
    cd["category"] = cd["category"].map(canonical_category)
    cd["circuit_key"] = sel_circuit

    # --- Key stats ---
    n_races = cd[cd["position"] == 1].shape[0]
    unique_winners = cd[cd["position"] == 1]["rider"].nunique()
    unique_constructors = cd[cd["position"] == 1]["constructor"].dropna().nunique()

    c1, c2, c3 = st.columns(3)
    c1.metric(t("races_in_db"), n_races)
    c2.metric(t("different_winners"), unique_winners)
    c3.metric(t("winning_constructors"), unique_constructors)

    st.divider()

    # --- Top winners ---
    col_l, col_r = st.columns(2)
    selected_winner_group = None
    circuit_aggregate_channels = []

    with col_l:
        st.subheader(t("top_winners_riders"))
        wins = cd[cd["position"] == 1].groupby("rider").size().sort_values(ascending=False).reset_index()
        wins.columns = ["Rider", "Wins"]
        if not wins.empty:
            fig = px.bar(wins.head(10), x="Rider", y="Wins", text="Wins",
                         color="Wins", color_continuous_scale="YlOrRd", custom_data=["Rider"])
            fig.update_layout(height=380, coloraxis_showscale=False, xaxis_tickangle=-45,
                              yaxis=dict(range=[0, wins["Wins"].max() * 1.3]))
            fig.update_traces(textposition="outside")
            chart_key = (f"circuit_wins_{sel_circuit}_{selected_category}_"
                         f"{st.session_state.get('_circuit_year')}_{st.session_state.get('_circuit_class')}")
            selection = st.plotly_chart(fig, width="stretch", key=chart_key,
                                        on_select="rerun", selection_mode="points")
            try:
                selected_winner_group = selected_chart_group(selection["selection"]["points"],
                                                             wins.head(10)["Rider"].tolist())
            except ValueError as error:
                st.error(t("navigation_error", reason=str(error)))
                st.stop()

    with col_r:
        st.subheader(t("top_winners_constructors"))
        const_wins = cd[cd["position"] == 1]["constructor"].dropna().value_counts().reset_index()
        const_wins.columns = ["Constructor", "Wins"]
        if not const_wins.empty:
            const_wins["_source_group"] = [
                json.dumps(["constructor", constructor]) for constructor in const_wins["Constructor"]
            ]
            fig = px.pie(const_wins, values="Wins", names="Constructor",
                         custom_data=["_source_group"],
                         color_discrete_sequence=px.colors.qualitative.Set2)
            fig.update_layout(height=380)
            circuit_aggregate_channels.append(("constructor", st.plotly_chart(
                fig, width="stretch",
                key=f"circuit_constructor_sources_{sel_circuit}_{selected_category}_{tuple(circuit_event_ids)}_{st.session_state.get('_circuit_class')}",
                on_select="rerun", selection_mode="points",
            )))

    st.divider()

    # --- Race winners history ---
    st.subheader(t("race_winners_by_year"))
    winners = cd[cd["position"] == 1][["season_year", "category", "rider", "constructor", "team_name"]].copy()
    winners["category"] = winners["category"].map(canonical_category)
    winners["Year"] = winners["season_year"].astype(int)
    winners = winners.sort_values("Year")
    winners_display = winners[["Year", "category", "rider", "team_name", "constructor"]].copy()
    winners_display.columns = ["Year", t("category"), "Winner", "Team", "Constructor"]
    render_dataframe(winners_display, source=cd.loc[winners_display.index], width="stretch", hide_index=True)

    with st.expander(t("contributing_records"), expanded=st.session_state.get("circuit_evidence_destination") is not None or selected_winner_group is not None):
        source_scope = (sel_circuit, selected_category, st.session_state.get("_circuit_year"),
                        st.session_state.get("_circuit_class"), selected_winner_group)
        if (selected_winner_group is not None
                and st.session_state.get("_circuit_winner_selection") != source_scope):
            st.session_state["circuit_evidence_metric"] = "classic_gp_wins"
            st.session_state["circuit_evidence_rider"] = selected_winner_group
            st.session_state["_circuit_winner_selection"] = source_scope
        labels = {"classic_gp_wins": t("race_wins_label"), "classic_gp_podiums": t("podiums")}
        metric = st.selectbox(t("metric"), list(labels), key="circuit_evidence_metric", format_func=labels.get)
        evidence = profile_contributors(cd, metric)
        names = sorted(evidence["rider"].dropna().unique())
        if st.session_state.get("circuit_evidence_rider") not in names:
            st.session_state["circuit_evidence_rider"] = None
        group = st.selectbox(t("source_display_group"), names, index=None, key="circuit_evidence_rider")
        if group is not None:
            evidence = evidence[evidence["rider"].eq(group)]
            st.caption(t("source_group_identity_count", count=evidence["rider_id"].nunique()))
        st.caption(t("contributing_record_count", count=len(evidence)))
        st.caption(t("circuit_evidence_method"))
        evidence = page_source_records(evidence, "circuit_evidence_destination",
                                       scope=(source_scope, metric, group))
        columns = [
            "source_row", "season_year", "category", "rider", "session_label", "position", "points", "event_id",
            "session_id", "rider_id", "circuit_key", "session_status", "source_kind",
        ]
        render_dataframe(evidence[columns], hide_index=True, width="stretch", column_config={
            "season_year": t("year"), "category": t("category"), "rider": t("rider"),
            "position": t("position"), "points": t("points"), "source_kind": t("classification_source"),
            "event_id": t("source_event_id"), "session_id": t("source_session_id"),
            "rider_id": t("source_rider_id"), "circuit_key": t("source_circuit_key"),
        })
        if not evidence.empty:
            render_session_actions(evidence, "circuit_evidence_destination")

    st.divider()

    # --- Podium frequency ---
    st.subheader(t("most_podiums_circuit"))
    podiums = cd[cd["position"].isin([1, 2, 3])].copy()
    pod_count = podiums.groupby(["rider", "position"]).size().reset_index(name="count")
    pod_pivot = pod_count.pivot_table(index="rider", columns="position", values="count",
                                       aggfunc="sum", fill_value=0).reset_index()
    pod_pivot.columns = ["Rider"] + [f"P{int(c)}" for c in pod_pivot.columns[1:]]
    for c in ["P1", "P2", "P3"]:
        if c not in pod_pivot.columns:
            pod_pivot[c] = 0
    pod_pivot["Total"] = pod_pivot["P1"] + pod_pivot["P2"] + pod_pivot["P3"]
    pod_pivot = pod_pivot.sort_values("Total", ascending=False)

    fig = px.bar(pod_pivot.head(10), x="Rider", y=["P1", "P2", "P3"],
                 title=t("podiums_circuit_title"),
                 color_discrete_map={"P1": "#FFD700", "P2": "#C0C0C0", "P3": "#CD7F32"},
                 barmode="stack")
    fig.update_layout(height=420, xaxis_tickangle=-45)
    for trace in fig.data:
        trace.customdata = [[json.dumps(["podium", rider, int(trace.name[1:])])] for rider in trace.x]
    circuit_aggregate_channels.append(("podium", st.plotly_chart(
        fig, width="stretch",
        key=f"circuit_podium_sources_{sel_circuit}_{selected_category}_{tuple(circuit_event_ids)}_{st.session_state.get('_circuit_class')}",
        on_select="rerun", selection_mode="points",
    )))

    st.divider()

    # --- Lap time evolution (from laps table, not classification) ---
    st.subheader(t("winning_pace_evolution"))
    bl = premier_q(f"""
        SELECT e.season_year, r.full_name AS rider, MIN(l.lap_time) AS best_lap,
            COUNT(*) AS source_count, COUNT(l.lap_time) AS time_count
        FROM laps l
        JOIN sessions s ON l.session_id = s.session_id
        JOIN events e ON s.event_id = e.event_id
        JOIN riders r ON l.rider_id = r.rider_id
        JOIN classifications c ON c.session_id = s.session_id AND c.rider_id = l.rider_id
        WHERE s.session_type = 'RAC' AND e.event_id IN ({circuit_placeholders}) AND c.position = 1
            AND l.is_pit = 0
        GROUP BY e.season_year, r.full_name
        ORDER BY e.season_year
    """, circuit_event_ids)
    if not bl.empty:
        bl["sec"] = bl["best_lap"].apply(lap_to_sec)
        bl = bl.dropna(subset=["sec"])
    if not bl.empty:
        bl["Year"] = bl["season_year"].astype(str)
        bl["source_group"] = [
            "circuit-pace:" + json.dumps([int(row.season_year), row.rider])
            for row in bl.itertuples()
        ]
        fig = px.scatter(bl, x="Year", y="sec", text="rider",
                         title=t("winner_best_lap_title"),
                         labels={"sec": t("best_lap_s")}, color="rider", custom_data=["source_group"])
        fig.update_traces(marker=dict(size=12), textposition="top center", textfont_size=9)
        fig.update_layout(height=400, showlegend=False)
        pace_scope = (sel_circuit, selected_category, tuple(circuit_event_ids),
                      st.session_state.get("_circuit_class"))
        if st.session_state.get("_circuit_pace_source_scope") != pace_scope:
            st.session_state.update(circuit_pace_source_group=None, _circuit_pace_source_scope=pace_scope)
            st.session_state.pop("_circuit_pace_source_chart", None)
        selection = st.plotly_chart(
            fig, width="stretch", key=f"circuit_pace_{pace_scope}", on_select="rerun", selection_mode="points",
        )
        groups = bl.set_index("source_group")
        try:
            selected = selected_chart_group(selection["selection"]["points"], groups.index.tolist())
        except ValueError as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
        if selected is None:
            st.session_state.pop("_circuit_pace_source_chart", None)
        elif st.session_state.get("_circuit_pace_source_chart") != selected:
            st.session_state["circuit_pace_source_group"] = selected
            st.session_state["_circuit_pace_source_chart"] = selected
        if st.session_state.get("circuit_pace_source_group") not in groups.index:
            st.session_state["circuit_pace_source_group"] = None
        pace_group = st.selectbox(
            t("circuit_pace_source_group"), groups.index.tolist(), index=None, key="circuit_pace_source_group",
            format_func=lambda value: f"{groups.loc[value, 'Year']} · {groups.loc[value, 'rider']}",
        )
        if pace_group is not None:
            parent = groups.loc[pace_group]
            records = load_circuit_pace_source_rows(
                circuit_event_ids, int(parent["season_year"]), parent["rider"],
                parent["best_lap"], selected_category,
            )
            if (len(records) != parent["source_count"] or records.empty
                    or not records["source_best_lap"].eq(parent["best_lap"]).all()
                    or not records["source_time_count"].eq(parent["time_count"]).all()
                    or not records["minimum_input"].eq(1).any()):
                st.error(t("navigation_error", reason="Circuit pace inputs do not match the displayed SQL minimum"))
                st.stop()
            render_lap_sources(
                records, "circuit_pace_source_lap", scope=(pace_scope, pace_group),
                caption=t("circuit_pace_evidence_method"), expanded=True,
            )
    else:
        st.info(t("no_data"))

    # --- Top speed evolution (from laps table) ---
    st.subheader(t("top_speed_circuit"))
    ts = premier_q(f"""
        SELECT e.season_year, MAX(l.speed_kmh) AS max_speed, AVG(l.speed_kmh) AS avg_speed,
            COUNT(*) AS source_count
        FROM laps l
        JOIN sessions s ON l.session_id = s.session_id
        JOIN events e ON s.event_id = e.event_id
        WHERE s.session_type = 'RAC' AND e.event_id IN ({circuit_placeholders})
            AND l.speed_kmh IS NOT NULL AND l.speed_kmh > 0
        GROUP BY e.season_year
        ORDER BY e.season_year
    """, circuit_event_ids)
    if not ts.empty:
        ts["Year"] = ts["season_year"].astype(str)
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=ts["Year"], y=ts["max_speed"],
                                  mode="lines+markers", name=t("max_speed_trace"),
                                  customdata=[[value] for value in ts["Year"]],
                                  marker=dict(size=10)))
        fig.add_trace(go.Scatter(x=ts["Year"], y=ts["avg_speed"].round(1),
                                  mode="lines+markers", name=t("avg_speed_trace"),
                                  customdata=[[value] for value in ts["Year"]],
                                  marker=dict(size=8), line=dict(dash="dash")))
        fig.update_layout(height=380, title=t("top_speed_evolution_title"),
                          yaxis_title=t("kmh"), hovermode="x unified",
                          yaxis=dict(range=[ts[["max_speed", "avg_speed"]].min().min() - 5,
                                            ts["max_speed"].max() + 5]))
        speed_scope = (sel_circuit, selected_category, tuple(circuit_event_ids),
                       st.session_state.get("_circuit_class"))
        if st.session_state.get("_circuit_speed_source_scope") != speed_scope:
            st.session_state.update(circuit_speed_source_year=None, _circuit_speed_source_scope=speed_scope)
            st.session_state.pop("_circuit_speed_source_chart", None)
        selection = st.plotly_chart(
            fig, width="stretch", key=f"circuit_speed_{speed_scope}", on_select="rerun", selection_mode="points",
        )
        try:
            selected = selected_chart_group(selection["selection"]["points"], ts["Year"].tolist())
        except ValueError as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
        if selected is None:
            st.session_state.pop("_circuit_speed_source_chart", None)
        elif st.session_state.get("_circuit_speed_source_chart") != selected:
            st.session_state["circuit_speed_source_year"] = int(selected)
            st.session_state["_circuit_speed_source_chart"] = selected
        if st.session_state.get("circuit_speed_source_year") not in ts["season_year"].tolist():
            st.session_state["circuit_speed_source_year"] = None
        speed_year = st.selectbox(
            t("circuit_speed_source_year"), ts["season_year"].astype(int).tolist(),
            index=None, key="circuit_speed_source_year",
        )
        if speed_year is not None:
            parent = ts[ts["season_year"].eq(speed_year)].iloc[0]
            records = load_circuit_speed_source_rows(
                circuit_event_ids, speed_year, parent["max_speed"], selected_category,
            )
            if (len(records) != parent["source_count"] or records.empty
                    or not records["source_max_speed"].eq(parent["max_speed"]).all()
                    or not np.isclose(records["source_avg_speed"], parent["avg_speed"], rtol=1e-12, atol=1e-12).all()
                    or not records["maximum_input"].eq(1).any()):
                st.error(t("navigation_error", reason="Circuit speed inputs do not match the displayed SQL aggregates"))
                st.stop()
            render_lap_sources(
                records, "circuit_speed_source_lap", scope=(speed_scope, speed_year),
                caption=t("circuit_speed_evidence_method"), expanded=True,
            )
    else:
        st.info(t("no_data"))

    st.divider()

    # --- Points scored at this circuit ---
    st.subheader(t("total_points_circuit"))
    pts = cd.groupby("rider")["points"].sum(min_count=1).sort_values(ascending=False).reset_index()
    pts.columns = ["Rider", "Points"]
    pts = pts[pts["Points"] > 0]
    pts["_source_group"] = [json.dumps(["points", rider]) for rider in pts["Rider"]]
    fig = px.bar(pts.head(12), x="Rider", y="Points", text="Points",
                 custom_data=["_source_group"],
                 color="Points", color_continuous_scale="Greens")
    fig.update_layout(height=400, coloraxis_showscale=False, xaxis_tickangle=-45,
                      yaxis=dict(range=[0, pts["Points"].iloc[0] * 1.2] if not pts.empty else [0, 1]))
    fig.update_traces(textposition="outside")
    circuit_aggregate_channels.append(("points", st.plotly_chart(
        fig, width="stretch",
        key=f"circuit_point_sources_{sel_circuit}_{selected_category}_{tuple(circuit_event_ids)}_{st.session_state.get('_circuit_class')}",
        on_select="rerun", selection_mode="points",
    )))

    # --- Competitiveness at this circuit ---
    st.subheader(t("circuit_competitiveness"))
    winners_per_yr = cd[cd["position"] == 1].groupby("season_year")["rider"].first().reset_index()
    repeat_winners = winners_per_yr["rider"].value_counts()
    pct_repeat = round((repeat_winners > 1).sum() / len(repeat_winners) * 100, 1) if len(repeat_winners) > 0 else 0
    avg_pos_range = cd.groupby("season_year").apply(
        lambda g: g[g["position"] <= 5]["position"].max() - g[g["position"] <= 5]["position"].min()
        if len(g[g["position"] <= 5]) > 0 else 0
    )

    c1, c2 = st.columns(2)
    c1.metric(t("repeat_winners_pct"), f"{pct_repeat}%",
              help=t("repeat_winners_help"))
    c2.metric(t("different_podium_riders"),
              cd[cd["position"].isin([1, 2, 3])]["rider"].nunique())
    render_circuit_aggregate_sources(
        cd, circuit_aggregate_channels,
        (sel_circuit, selected_category, tuple(circuit_event_ids), st.session_state.get("_circuit_class")),
    )


# =====================================================================
# 🏅 PILOT RANKINGS
# =====================================================================
elif viz == "🏅 Pilot Rankings":
    st.header(t("pilot_rankings_header"))
    st.caption(t("pilot_rankings_caption"))

    # Load comprehensive rider stats
    pstats = premier_q(f"""
        SELECT r.full_name AS rider, r.nationality,
            COUNT(*) AS source_count,
            COUNT(CASE WHEN s.session_type IN ('RAC','SPR') AND c.points IS NOT NULL THEN 1 END) AS point_count,
            COUNT(CASE WHEN s.session_type = 'RAC' THEN 1 END) AS race_starts,
            COUNT(CASE WHEN s.session_type = 'SPR' THEN 1 END) AS sprint_starts,
            COUNT(CASE WHEN s.session_type = 'RAC' AND c.position = 1 THEN 1 END) AS race_wins,
            COUNT(CASE WHEN s.session_type = 'SPR' AND c.position = 1 THEN 1 END) AS sprint_wins,
            COUNT(CASE WHEN s.session_type = 'RAC' AND c.position <= 3 THEN 1 END) AS race_podiums,
            COUNT(CASE WHEN s.session_type = 'SPR' AND c.position <= 3 THEN 1 END) AS sprint_podiums,
            COUNT(CASE WHEN s.session_type = 'Q' AND s.session_number = 2 AND c.position = 1
                AND e.season_year >= {QUALIFYING_START.get(selected_category, 3001)} THEN 1 END) AS poles,
            COUNT(CASE WHEN s.session_type = 'Q' AND s.session_number = 2
                AND e.season_year >= {QUALIFYING_START.get(selected_category, 3001)} THEN 1 END) AS qualifying_entries,
            COUNT(CASE WHEN s.session_type = 'RAC' AND c.status = 'INSTND' THEN 1 END) AS race_finishes,
            COUNT(CASE WHEN s.session_type = 'RAC' AND c.status IN ('OUTSTND','NOTFINISHFIRST') THEN 1 END) AS dnfs,
            CASE WHEN COUNT(CASE WHEN s.session_type IN ('RAC','SPR') AND c.points IS NULL THEN 1 END)=0
                THEN SUM(CASE WHEN s.session_type IN ('RAC','SPR') THEN c.points END) END AS total_pts,
            COUNT(DISTINCT e.season_year) AS seasons,
            MIN(e.season_year) AS first_year,
            MAX(e.season_year) AS last_year
        FROM classifications c
        JOIN sessions s ON c.session_id = s.session_id
        JOIN events e ON s.event_id = e.event_id
        JOIN riders r ON c.rider_id = r.rider_id
        GROUP BY r.full_name, r.nationality
    """)
    if pstats.empty:
        st.info(t("no_data")); st.stop()

    # Only independently recorded official finals establish titles.
    champs = premier_q(f"""
        SELECT r.full_name AS rider, COUNT(*) AS championships
        FROM championship_standings cs JOIN riders r ON r.rider_id=cs.rider_id
        WHERE cs.is_final=1 AND cs.position=1 AND {category_sql(selected_category, 'cs.category')}
        GROUP BY r.full_name
    """)
    champ_map = dict(zip(champs["rider"], champs["championships"])) if not champs.empty else {}
    pstats["championships"] = pstats["rider"].map(champ_map).fillna(0).astype(int)

    pstats["total_pts"] = pd.to_numeric(pstats["total_pts"])
    pstats["poles"] = pstats["poles"].where(pstats["qualifying_entries"].gt(0))
    pstats["max_pts"] = nominal_maximum(pstats["first_year"], pstats["race_starts"], pstats["sprint_starts"])
    pstats["pts_pct"] = points_efficiency(pstats["total_pts"], pstats["max_pts"])
    st.caption(t("recorded_efficiency_method"))
    pstats["win_pct"] = (pstats["race_wins"] / pstats["race_starts"].replace(0, 1) * 100).round(1)
    pstats["podium_pct"] = (pstats["race_podiums"] / pstats["race_starts"].replace(0, 1) * 100).round(1)
    pstats["finish_pct"] = (pstats["race_finishes"] / pstats["race_starts"].replace(0, 1) * 100).round(1)
    pstats["years"] = pstats["first_year"].astype(int).astype(str) + "–" + pstats["last_year"].astype(int).astype(str)
    pstats["rider_group_id"] = [
        "pilot-group:" + json.dumps([
            None if pd.isna(row["rider"]) else row["rider"],
            None if pd.isna(row["nationality"]) else row["nationality"],
        ]) for _, row in pstats.iterrows()
    ]

    ranking = st.selectbox(t("rank_by"), [
        t("ranking_championships_won"), t("ranking_race_wins"), t("ranking_sprint_wins"), t("ranking_total_wins"),
        t("ranking_race_podiums"), t("ranking_pole_positions"), t("ranking_total_points"),
        t("ranking_points_efficiency"), t("ranking_win_rate"), t("ranking_podium_rate"),
        t("ranking_race_starts"), t("ranking_finish_rate"),
    ], key="pilot_ranking")

    ranking_descriptions = {
        t("ranking_championships_won"): t("ranking_desc_championships"),
        t("ranking_race_wins"): t("ranking_desc_race_wins"),
        t("ranking_sprint_wins"): t("ranking_desc_sprint_wins"),
        t("ranking_total_wins"): t("ranking_desc_total_wins"),
        t("ranking_race_podiums"): t("ranking_desc_race_podiums"),
        t("ranking_pole_positions"): t("ranking_desc_poles"),
        t("ranking_total_points"): t("ranking_desc_total_points"),
        t("ranking_points_efficiency"): t("ranking_desc_points_efficiency"),
        t("ranking_win_rate"): t("ranking_desc_win_rate"),
        t("ranking_podium_rate"): t("ranking_desc_podium_rate"),
        t("ranking_race_starts"): t("ranking_desc_race_starts"),
        t("ranking_finish_rate"): t("ranking_desc_finish_rate"),
    }
    st.caption(ranking_descriptions.get(ranking, ""))

    col_map = {
        t("ranking_championships_won"): "championships",
        t("ranking_race_wins"): "race_wins", t("ranking_sprint_wins"): "sprint_wins",
        t("ranking_total_wins"): None,
        t("ranking_race_podiums"): "race_podiums", t("ranking_pole_positions"): "poles",
        t("ranking_total_points"): "total_pts", t("ranking_points_efficiency"): "pts_pct",
        t("ranking_win_rate"): "win_pct", t("ranking_podium_rate"): "podium_pct",
        t("ranking_race_starts"): "race_starts", t("ranking_finish_rate"): "finish_pct",
    }

    if ranking == t("ranking_total_wins"):
        pstats["total_wins"] = pstats["race_wins"] + pstats["sprint_wins"]
        sort_col = "total_wins"
    else:
        sort_col = col_map[ranking]

    # Filter: minimum race starts for rate-based rankings
    min_starts = 10 if "%" in ranking else 1
    filtered = pstats[pstats["race_starts"] >= min_starts].sort_values(sort_col, ascending=False)

    groups = {row["rider_group_id"]: row for _, row in pstats.iterrows()}
    source_scope = (selected_category, tuple(groups))
    if st.session_state.get("_pilot_source_scope") != source_scope:
        st.session_state["pilot_source_group"] = None
        st.session_state["_pilot_source_scope"] = source_scope
        st.session_state["_pilot_source_chart"] = {}

    # Bar chart of top 15
    top15 = filtered.dropna(subset=[sort_col]).head(15)
    if top15.empty:
        st.info(t("no_data"))
    else:
        fig = px.bar(top15, x="rider", y=sort_col, text=sort_col,
                     title=t("top_pilots_by", ranking=ranking),
                     color=sort_col, color_continuous_scale="Viridis",
                     custom_data=["rider_group_id"],
                     labels={"rider": "", sort_col: ranking})
        fig.update_layout(height=480, coloraxis_showscale=False, xaxis_tickangle=-45,
                          yaxis=dict(range=[0, max(1, top15[sort_col].max() * 1.2)]))
        if "%" in ranking:
            fig.update_traces(texttemplate="%{text}%", textposition="outside")
        else:
            fig.update_traces(textposition="outside")
        selection = st.plotly_chart(
            fig, width="stretch", key=f"pilot_ranking_{selected_category}_{sort_col}",
            on_select="rerun", selection_mode="points",
        )
        try:
            selected = selected_chart_group(selection["selection"]["points"], top15["rider_group_id"].tolist())
        except ValueError as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
        chart_state = st.session_state["_pilot_source_chart"]
        if selected is None:
            chart_state.pop(sort_col, None)
        elif chart_state.get(sort_col) != selected:
            st.session_state["pilot_source_group"] = selected
            chart_state[sort_col] = selected

    if st.session_state.get("pilot_source_group") not in groups:
        st.session_state["pilot_source_group"] = None
    chosen = st.selectbox(
        t("pilot_source_group"), list(groups), index=None, key="pilot_source_group",
        format_func=lambda value: f"{groups[value]['rider']} · {groups[value]['nationality']} · {groups[value]['years']}",
    )
    if chosen is not None:
        parent = pstats[pstats["rider_group_id"].eq(chosen)]
        raw, titles = load_pilot_source_rows(parent, selected_category)
        try:
            evidence = pilot_ranking_evidence(
                raw, titles, parent, QUALIFYING_START.get(selected_category, 3001),
            )
        except (TypeError, ValueError) as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
        with st.expander(t("contributing_records"), expanded=True):
            st.caption(t("classic_pilot_ranking_evidence_method"))
            st.caption(f"{t('source_rider_id')}: {', '.join(evidence['rider_ids'])}")
            render_dataframe(parent.drop(columns=["rider_group_id"]), hide_index=True, width="stretch")
            mode = st.selectbox(
                t("career_source_records"), ["metric", "membership"], key="pilot_source_records",
                format_func=lambda value: t(f"career_records_{value}"),
            )
            records = evidence["source_rows"].copy()
            if sort_col == "championships":
                records["metric_input"] = False
            else:
                inputs = evidence["metric_inputs"][sort_col]
                records["metric_input"] = records.index.isin(inputs.index)
            if mode == "metric":
                records = records[records["metric_input"]]
            if sort_col == "championships":
                title_page = page_source_records(
                    evidence["title_rows"], "pilot_title_source_destination",
                    scope=(source_scope, chosen), identity_columns=("season_year", "category", "rider_id"),
                )
                st.caption(t("pilot_title_source_method"))
                render_dataframe(title_page, hide_index=True, width="stretch", column_config={
                    "source_url": st.column_config.LinkColumn(t("standings_source")),
                })
                choices = {
                    (int(row["season_year"]), row["category"], row["rider_id"]): row
                    for _, row in title_page.iterrows()
                }
                if st.session_state.get("pilot_title_source_destination") not in choices:
                    st.session_state["pilot_title_source_destination"] = None
                render_source_row_lookup(choices, "pilot_title_source_destination")
                title = st.selectbox(
                    t("pilot_title_source"), list(choices), index=None, key="pilot_title_source_destination",
                    format_func=lambda value: f"{value[0]} · {value[1]} · {value[2]}",
                )
                if title is not None:
                    render_dataframe(choices[title].to_frame().T, hide_index=True, width="stretch")
                    st.button(t("explore_season_report"), key="pilot_title_source_open",
                              on_click=open_season_report, args=title[:2])
            st.caption(t("contributing_record_count", count=len(records)))
            records = page_source_records(
                records, "pilot_source_destination", scope=(source_scope, chosen, sort_col, mode),
            )
            render_dataframe(records, hide_index=True, width="stretch")
            if not records.empty:
                render_session_actions(records, "pilot_source_destination")

    st.divider()

    # --- Comprehensive leaderboards side by side ---
    st.subheader(t("leaderboards"))

    lb0a, lb0b, lb0c = st.columns(3)
    with lb0a:
        st.markdown(t("lb_championships"))
        st.caption(t("lb_championships_caption"))
        ch = pstats[pstats["championships"] > 0].nlargest(10, "championships")[["rider", "championships"]].copy()
        ch.columns = ["Rider", "Titles"]
        render_dataframe(ch, hide_index=True, width="stretch")

    with lb0b:
        st.markdown(t("lb_race_wins"))
        st.caption(t("lb_race_wins_caption"))
        w = pstats.nlargest(10, "race_wins")[["rider", "race_wins"]].copy()
        w.columns = ["Rider", "Wins"]
        render_dataframe(w, hide_index=True, width="stretch")

    with lb0c:
        st.markdown(t("lb_sprint_wins"))
        st.caption(t("lb_sprint_wins_caption"))
        sw = pstats.nlargest(10, "sprint_wins")[["rider", "sprint_wins"]].copy()
        sw.columns = ["Rider", "Wins"]
        render_dataframe(sw, hide_index=True, width="stretch")

    lb1, lb2, lb3 = st.columns(3)
    with lb1:
        st.markdown(t("lb_poles"))
        st.caption(t("lb_poles_caption"))
        pp = pstats.dropna(subset=["poles"]).nlargest(10, "poles")[["rider", "poles"]].copy()
        pp.columns = ["Rider", "Poles"]
        render_dataframe(pp, hide_index=True, width="stretch")

    lb4, lb5, lb6 = st.columns(3)
    with lb4:
        st.markdown(t("lb_podiums"))
        st.caption(t("lb_podiums_caption"))
        pd_lb = pstats.nlargest(10, "race_podiums")[["rider", "race_podiums"]].copy()
        pd_lb.columns = ["Rider", "Podiums"]
        render_dataframe(pd_lb, hide_index=True, width="stretch")

    with lb5:
        st.markdown(t("lb_efficiency"))
        st.caption(t("lb_efficiency_caption"))
        eff = pstats[pstats["race_starts"] >= 10].dropna(subset=["pts_pct"]).nlargest(10, "pts_pct")[["rider", "pts_pct"]].copy()
        eff.columns = ["Rider", "Pts %"]
        render_dataframe(eff, hide_index=True, width="stretch")

    with lb6:
        st.markdown(t("lb_finish_rate"))
        st.caption(t("lb_finish_rate_caption"))
        fr = pstats[pstats["race_starts"] >= 10].nlargest(10, "finish_pct")[["rider", "finish_pct"]].copy()
        fr.columns = ["Rider", "Finish %"]
        render_dataframe(fr, hide_index=True, width="stretch")

    st.divider()

    # --- Full stats table ---
    st.subheader(t("complete_pilot_stats"))
    full = pstats.sort_values("total_pts", ascending=False).copy()
    display_cols = ["rider", "nationality", "years", "seasons", "championships", "race_starts", "race_wins",
                    "sprint_wins", "race_podiums", "sprint_podiums", "poles", "dnfs",
                    "total_pts", "pts_pct", "win_pct", "podium_pct", "finish_pct"]
    display_names = ["Rider", "Nationality", "Years", "Seasons", "Titles", "Races", "Race Wins",
                     "Sprint Wins", "Race Podiums", "Sprint Podiums", "Poles", "DNFs",
                     "Points", "Pts %", "Win %", "Podium %", "Finish %"]
    full_display = full[display_cols].copy()
    full_display.columns = display_names
    render_dataframe(full_display, width="stretch", hide_index=True, height=600)


# =====================================================================
# 👤 PILOT PROFILE
# =====================================================================
elif viz == "👤 Pilot Profile":
    st.header(t("pilot_profile_header"))
    st.caption(t("profile_scope_help"))
    riders_all = premier_q(
        "SELECT r.rider_id, r.full_name FROM riders r WHERE EXISTS "
        "(SELECT 1 FROM classifications c JOIN sessions s ON c.session_id = s.session_id "
        "WHERE c.rider_id = r.rider_id) OR EXISTS "
        "(SELECT 1 FROM championship_standings cs WHERE cs.rider_id=r.rider_id "
        f"AND cs.is_final=1 AND ({scope_predicate(tuple(CATEGORY_FAMILIES), 'cs.category')})) "
        "ORDER BY r.full_name, r.rider_id", family=tuple(CATEGORY_FAMILIES),
    )
    if riders_all.empty:
        st.info(t("no_riders")); st.stop()
    riders_all["rider_id"] = riders_all["rider_id"].astype(str)
    rider_names = riders_all.set_index("rider_id")["full_name"].to_dict()
    saved_rider = st.session_state.get("profile_rider")
    if saved_rider is not None and saved_rider not in rider_names:
        legacy = riders_all.loc[riders_all["full_name"].eq(saved_rider), "rider_id"].tolist()
        if len(legacy) == 1:
            st.session_state["profile_rider"] = legacy[0]
            if st.session_state.get("_profile_rider") == saved_rider:
                st.session_state["_profile_rider"] = legacy[0]
        else:
            st.session_state.pop("profile_rider", None)
    duplicate_names = set(riders_all.loc[riders_all["full_name"].duplicated(keep=False), "full_name"])
    pilot_id = st.sidebar.selectbox(
        t("rider"), riders_all["rider_id"].tolist(), key="profile_rider",
        format_func=lambda identity: (
            f"{rider_names[identity]} · {identity[:8]}" if rider_names[identity] in duplicate_names
            else rider_names[identity]
        ),
    )
    pilot = rider_names[pilot_id]

    career = premier_q("""
        SELECT e.season_year, e.short_name, e.date_end, s.session_type, s.session_label,
            s.session_id, s.category, c.rider_id, e.event_id, s.session_number,
            s.status AS session_status,
            c.position, c.points, c.best_lap_time, c.top_speed, c.status, c.source_kind,
            COALESCE(ta.canonical_name, t.team_name) AS team_name,
            COALESCE(c.constructor_name, t.constructor) AS constructor, e.circuit_name, e.circuit_place
        FROM classifications c
        JOIN sessions s ON c.session_id = s.session_id
        JOIN events e ON s.event_id = e.event_id
        JOIN riders r ON c.rider_id = r.rider_id
        LEFT JOIN teams t ON c.team_id = t.team_id AND t.season_year = e.season_year
        LEFT JOIN team_aliases ta ON t.team_name = ta.team_name
        WHERE c.rider_id = ? ORDER BY e.date_end, s.session_date""", [pilot_id],
        family=tuple(CATEGORY_FAMILIES))
    career_finals = load_archive_finals(tuple(CATEGORY_FAMILIES), pilot_id)

    if career.empty and career_finals.empty:
        st.info(t("no_data_for_pilot", pilot=pilot)); st.stop()

    career["category"] = career["category"].map(canonical_category)
    category_options = sorted(set(career["category"]) | set(career_finals["category"]))
    if st.session_state.get("_profile_rider") != pilot_id:
        st.session_state.pop("profile_categories", None)
        st.session_state["pp_yr"] = "All"
        st.session_state["_profile_rider"] = pilot_id
    st.session_state["profile_categories"] = st.session_state.get("profile_categories", category_options)
    st.session_state["profile_categories"] = [
        category for category in st.session_state["profile_categories"] if category in category_options
    ]
    profile_categories = st.sidebar.multiselect(t("categories"), category_options, key="profile_categories")
    if not profile_categories:
        st.info(t("select_category")); st.stop()
    career = career[career["category"].isin(profile_categories)]
    career_finals = career_finals[career_finals["category"].isin(profile_categories)]
    py_list = sorted(set(career["season_year"]) | set(career_finals["season_year"]), reverse=True)
    if st.session_state.get("pp_yr") not in ["All"] + py_list:
        st.session_state["pp_yr"] = "All"
    yr_sel = st.sidebar.selectbox(t("season"), ["All"] + py_list, key="pp_yr")
    filter_year = None if yr_sel == "All" else yr_sel
    if filter_year is not None:
        career = career[career["season_year"] == filter_year]
        career_finals = career_finals[career_finals["season_year"] == filter_year]
    career["circuit_key"] = [
        circuit_key(row.circuit_name, row.circuit_place)
        if pd.notna(row.circuit_name) and pd.notna(row.circuit_place) else None
        for row in career.itertuples()
    ]

    races = career[career["session_type"] == "RAC"]
    sprints = career[career["session_type"] == "SPR"]
    race_sprint = career[career["session_type"].isin(["RAC", "SPR"])]
    seasons = sorted(set(career["season_year"]) | set(career_finals["season_year"]))

    # --- Key stats ---
    identity_categories = sorted(set(career["category"]) | set(career_finals["category"]))
    render_rider_identity(
        pilot_id, pilot, filter_year, identity_categories,
    )

    n_races = len(races)
    n_sprints = len(sprints)
    wins = len(races[races["position"] == 1])
    sprint_wins = len(sprints[sprints["position"] == 1])
    podiums = len(races[races["position"].isin([1, 2, 3])])
    multiple_classes = len(profile_categories) > 1
    total_pts = complete_points(race_sprint["points"]) if not multiple_classes else np.nan
    dnfs = len(races[races["status"].isin(["OUTSTND", "NOTFINISHFIRST"])])
    dns = len(races[races["status"] == "NOTSTARTED"])
    finished = len(races[races["status"] == "INSTND"])
    finish_pct = round(finished / n_races * 100, 1) if n_races > 0 else 0

    max_total_pts = nominal_maximum(min(seasons), n_races, n_sprints)
    pts_pct = float(points_efficiency(total_pts, max_total_pts))

    # Average finish position (races only, excluding DNF/DNS)
    valid_pos = races[races["position"].notna() & races["status"].isin(["INSTND"])]
    avg_pos = round(valid_pos["position"].mean(), 1) if not valid_pos.empty else None

    row1 = st.columns(6)
    row1[0].metric(t("seasons"), len(seasons))
    row1[1].metric(t("race_starts"), n_races)
    row1[2].metric(t("race_wins_label"), wins)
    row1[3].metric(t("podiums"), podiums)
    row1[4].metric(t("categories"), len(profile_categories))
    row1[5].metric(t("points_pct"), "—" if pd.isna(pts_pct) else f"{pts_pct}%")
    st.caption(t("recorded_efficiency_method"))
    if multiple_classes:
        st.caption(t("profile_class_points"))
    class_stats = races.groupby("category").agg(
        Races=("session_id", "nunique"),
        Wins=("position", lambda values: values.eq(1).sum()),
        Podiums=("position", lambda values: values.isin([1, 2, 3]).sum()),
    ).reset_index()
    class_stats["Points"] = class_stats["category"].map(
        race_sprint.groupby("category")["points"].agg(complete_points)
    )
    render_dataframe(class_stats.rename(columns={
        "category": t("category"), "Races": t("race_starts"), "Wins": t("race_wins_label"),
        "Podiums": t("podiums"), "Points": t("points"),
    }), hide_index=True, width="stretch")

    row2 = st.columns(6)
    row2[0].metric(t("sprint_starts"), n_sprints)
    row2[1].metric(t("sprint_wins_label"), sprint_wins)
    row2[2].metric(t("dnf"), dnfs)
    row2[3].metric(t("dns"), dns)
    row2[4].metric(t("finish_rate"), f"{finish_pct}%")
    row2[5].metric(t("avg_pos"), avg_pos if avg_pos else "—")

    st.caption(t("profile_seasons_teams",
        seasons=', '.join(str(y) for y in seasons),
        teams=', '.join(career['team_name'].dropna().unique()),
        constructors=', '.join(career['constructor'].dropna().unique())))

    with st.expander(t("contributing_records"), expanded=st.session_state.get("profile_evidence_destination") is not None):
        evidence_labels = {
            "classic_gp_wins": t("race_wins_label"),
            "classic_gp_podiums": t("podiums"),
            "classic_gp_appearances": t("race_starts"),
            "classic_sprint_wins": t("sprint_wins_label"),
            "classic_sprint_appearances": t("sprint_starts"),
        }
        metric = st.selectbox(t("metric"), list(evidence_labels), key="profile_evidence_metric",
                              format_func=evidence_labels.get)
        evidence = profile_contributors(career, metric)
        st.caption(t("contributing_record_count", count=len(evidence)))
        st.caption(t("classic_profile_evidence_method"))
        evidence = page_source_records(evidence, "profile_evidence_destination",
                                       scope=(pilot_id, filter_year, tuple(profile_categories), metric))
        evidence_columns = [
            "source_row", "season_year", "category", "short_name", "session_label", "position", "points", "status",
            "event_id", "session_id", "rider_id", "circuit_key", "source_kind",
        ]
        render_dataframe(evidence[evidence_columns], hide_index=True, width="stretch", column_config={
            "season_year": t("year"), "category": t("category"), "position": t("position"),
            "points": t("points"), "source_kind": t("classification_source"),
            "event_id": t("source_event_id"), "session_id": t("source_session_id"),
            "rider_id": t("source_rider_id"), "circuit_key": t("source_circuit_key"),
        })
        if not evidence.empty:
            render_session_actions(evidence, "profile_evidence_destination")

    st.divider()

    st.subheader(t("career_timeline_title"))
    career_view = st.radio(
        t("chart_type"), ["classes", "positions"], horizontal=True,
        key="profile_career_view", format_func=lambda value: t("career_view_" + value),
    )
    position_view = career_view == "positions"
    st.caption(t("career_position_method" if position_view else "career_timeline_method"))
    timeline = career_seasons(races, career_finals)
    season_choices = sorted(
        {(int(row.season_year), row.category) for row in timeline.itertuples()}
        | {(int(row.season_year), row.category) for row in race_sprint.itertuples()}
    )
    season_groups = {
        json.dumps([year, category]): (year, category) for year, category in season_choices
    }
    season_source_scope = (pilot_id, filter_year, tuple(profile_categories), tuple(season_choices))
    if st.session_state.get("_profile_season_source_scope") != season_source_scope:
        for key in ("profile_season_destination", "_profile_season_chart",
                    "_profile_season_actions_expanded", "profile_season_source_metric"):
            st.session_state.pop(key, None)
        st.session_state["_profile_season_source_scope"] = season_source_scope
    timeline["_season_group"] = [
        json.dumps([int(row.season_year), row.category]) for row in timeline.itertuples()
    ]
    if not timeline.empty:
        fig = go.Figure()
        groups = timeline.groupby("category", sort=False) if position_view else [
            (t("career_recorded_season"), timeline)
        ]
        for label, rows in groups:
            rank_text = rows["position"].map(lambda value: f"P{int(value)}" if pd.notna(value) else "—")
            fig.add_trace(go.Scatter(
                x=rows["season_year"].tolist(),
                y=rows["position"].astype(object).where(rows["position"].notna(), None).tolist()
                if position_view else rows["category"].tolist(),
                mode="lines+markers+text" if position_view else "markers+text", connectgaps=False,
                marker=dict(size=10) if position_view else dict(size=10, color="#3785bf"),
                text=rank_text.tolist(), textposition="top center", textfont=dict(size=10),
                name=label,
                customdata=np.column_stack([
                    rows["races"], rows["wins"], rows["podiums"], rank_text, rows["category"],
                    rows["_season_group"],
                ]),
                hovertemplate=(
                    "%{customdata[4]} · %{x}<br>" + t("race_starts") + ": %{customdata[0]}<br>"
                    + t("wins") + ": %{customdata[1]}<br>" + t("podiums") + ": %{customdata[2]}<br>"
                    + t("career_official_rank") + ": %{customdata[3]}<extra></extra>"
                ),
            ))
        titles = timeline[timeline["position"].eq(1)]
        if not titles.empty:
            fig.add_trace(go.Scatter(
                x=titles["season_year"].tolist(),
                y=titles["position"].tolist() if position_view else titles["category"].tolist(),
                mode="markers", customdata=np.column_stack([
                    titles["races"], titles["wins"], titles["podiums"],
                    titles["position"].map(lambda value: f"P{int(value)}"), titles["category"],
                    titles["_season_group"],
                ]),
                marker=dict(size=14, symbol="star", color="#bf8e19", line=dict(color="#72520b", width=1)),
                name=t("career_official_title"),
                hovertemplate="%{customdata[4]} · %{x}<extra>" + t("career_official_title") + "</extra>",
            ))
        observed_years = sorted(int(year) for year in timeline["season_year"].unique())
        yaxis = dict(
            title=t("category"), categoryorder="array",
            categoryarray=[category for category in CATEGORY_ORDER if category in timeline["category"].unique()],
        )
        if position_view:
            ranks = timeline["position"].dropna()
            yaxis = dict(
                title=t("career_official_rank"), tickprefix="P", tickformat="d", dtick=1,
                range=[float(ranks.max()) + 0.5 if not ranks.empty else 1.5, 0.5],
            )
            missing_ranks = timeline[timeline["position"].isna()]
            if not missing_ranks.empty:
                st.caption(t("career_missing_ranks", seasons=", ".join(
                    f"{int(row.season_year)} · {row.category}" for row in missing_ranks.itertuples()
                )))
        fig.update_layout(
            height=max(350 if position_view else 300, timeline["category"].nunique() * 85),
            title=t("career_view_positions") if position_view else None,
            xaxis=dict(
                title=t("year"), tickmode="array", tickvals=observed_years,
                ticktext=[str(year) for year in observed_years],
                range=[observed_years[0] - 0.5, observed_years[-1] + 0.5],
            ),
            yaxis=yaxis,
            margin=dict(t=65), legend=dict(orientation="h", y=1.05, yanchor="bottom"),
        )
        selection = st.plotly_chart(
            fig, width="stretch", on_select="rerun", selection_mode="points",
            key=f"profile_career_seasons_{season_source_scope}_{career_view}",
        )
        timeline_choices = {key: season_groups[key] for key in timeline["_season_group"]}
        apply_profile_season_selection(selection, timeline_choices, "career", identity_index=5)
        if not career_finals.empty:
            with st.expander(t("career_official_rank")):
                render_dataframe(career_finals[["season_year", "category", "position", "source_url"]].rename(columns={
                    "season_year": t("year"), "category": t("category"), "position": t("career_official_rank"),
                    "source_url": t("standings_source"),
                }), hide_index=True, width="stretch", column_config={
                    t("standings_source"): st.column_config.LinkColumn(t("standings_source")),
                })

    # --- Race positions scatter (by season overlay) ---
    st.subheader(t("race_finishing_positions"))
    if not races.empty:
        if filter_year is None:
            detail_years = sorted(races["season_year"].unique(), reverse=True)
            if st.session_state.get("profile_detail_year") not in detail_years:
                st.session_state["profile_detail_year"] = detail_years[0]
            detail_year = st.selectbox(t("career_detail_season"), detail_years, key="profile_detail_year")
        else:
            detail_year = filter_year
        rp = races[races["season_year"].eq(detail_year)].copy().sort_values("date_end")
        if rp["position"].notna().any():
            rp["year"] = rp["season_year"].astype(str) + " · " + rp["category"]
            rp["gp_label"] = rp["short_name"] + " " + rp["year"]
            label_order = rp["gp_label"].tolist()
            fig = go.Figure()
            for yr in sorted(rp["year"].unique()):
                yr_data = rp[rp["year"] == yr]
                fig.add_trace(go.Scatter(
                    x=yr_data["gp_label"], y=yr_data["position"],
                    mode="lines+markers", name=yr,
                    marker=dict(size=10),
                    customdata=yr_data[["session_id", "rider_id"]].astype(str).to_numpy(),
                    hovertemplate="%{x}<br>P%{y}<extra></extra>",
                ))
            max_pos = rp["position"].dropna().max()
            fig.update_layout(
                title=t("race_results_title", pilot=pilot),
                height=400, hovermode="x unified",
                yaxis=dict(autorange=False, dtick=1, title=t("position"),
                           range=[max_pos + 0.5, 0.5], tick0=1),
                xaxis=dict(title="", tickangle=-60, categoryorder="array", categoryarray=label_order),
            )
            selection = render_rider_chart(
                fig, pilot_id, key="profile_race_positions",
                on_select="rerun", selection_mode="points",
            )
            try:
                selected_record = selected_race_record(selection["selection"]["points"], rp)
            except ValueError as error:
                st.error(t("navigation_error", reason=str(error)))
                st.stop()
            source_page = page_source_records(
                rp, "profile_race_destination", selected_record,
                scope=(pilot_id, detail_year, tuple(profile_categories)),
            )
            render_session_actions(source_page, "profile_race_destination", selected_record)
        else:
            st.info(t("no_classified_finishes"))

    # --- Points per season ---
    st.subheader(t("points_per_season"))
    pts_yr = race_sprint.groupby(["season_year", "category"])["points"].agg(complete_points).reset_index()
    pts_yr.columns = ["Year", "Category", "Points"]
    pts_yr["Year"] = pts_yr["Year"].astype(str)
    pts_yr["_season_group"] = [
        json.dumps([int(row.Year), row.Category]) for row in pts_yr.itertuples()
    ]
    if pts_yr["Points"].notna().any():
        plotted_points = pts_yr.dropna(subset=["Points"])
        fig = px.bar(plotted_points, x="Year", y="Points", title=t("season_points_title", pilot=pilot),
                     text="Points", color="Category", barmode="group",
                     labels={"Category": t("category")}, custom_data=["_season_group"])
        fig.update_layout(height=350, xaxis_type="category")
        fig.update_traces(textposition="outside")
        selection = render_rider_chart(
            fig, pilot_id, key=f"profile_season_points_{season_source_scope}",
            on_select="rerun", selection_mode="points",
        )
        point_choices = {key: season_groups[key] for key in plotted_points["_season_group"]}
        apply_profile_season_selection(selection, point_choices, "points")
    else:
        st.info(t("no_recorded_points"))

    # --- Season-by-season detailed stats table ---
    st.subheader(t("season_statistics"))
    pole_counts = recorded_q2_poles(career.to_dict("records"))
    st.caption(t("profile_poles_method"))
    season_stats = []
    for (yr, category), yr_all in race_sprint.groupby(["season_year", "category"]):
        yr_races = yr_all[yr_all["session_type"] == "RAC"]
        yr_sprints = yr_all[yr_all["session_type"] == "SPR"]
        yr_finished = yr_races[yr_races["status"] == "INSTND"]
        yr_wins = len(yr_races[yr_races["position"] == 1])
        yr_podiums = len(yr_races[yr_races["position"].isin([1, 2, 3])])
        yr_sprint_wins = len(yr_sprints[yr_sprints["position"] == 1])
        yr_sprint_podiums = len(yr_sprints[yr_sprints["position"].isin([1, 2, 3])])
        yr_pts = complete_points(yr_all["points"])
        yr_max = float(nominal_maximum(yr, len(yr_races), len(yr_sprints)))
        yr_avg = round(yr_finished["position"].mean(), 1) if not yr_finished.empty else None
        yr_dnf = len(yr_races[yr_races["status"].isin(["OUTSTND", "NOTFINISHFIRST"])])
        team = yr_all["team_name"].dropna().unique()
        row = {
            "Year": int(yr),
            t("category"): category,
            "Team": team[0] if len(team) > 0 else "",
            "Races": len(yr_races),
            "Wins": yr_wins,
            "Podiums": yr_podiums,
            t("profile_poles"): pole_counts.get((int(yr), category), {}).get("gp_poles"),
            t("profile_poles_events"): pole_counts.get((int(yr), category), {}).get("gp_poles_q2_events", 0),
        }
        if len(yr_sprints) > 0:
            row["Sprints"] = len(yr_sprints)
            row["Sprint Wins"] = yr_sprint_wins
            row["Sprint Podiums"] = yr_sprint_podiums
        row.update({
            "DNFs": yr_dnf,
            "Points": yr_pts,
            "Max Pts": yr_max,
            "Pts %": float(points_efficiency(yr_pts, yr_max)),
            "Avg Pos": yr_avg if yr_avg else "",
        })
        season_stats.append(row)
    if season_stats:
        render_dataframe(pd.DataFrame(season_stats), width="stretch", hide_index=True)
    if season_choices:
        with st.expander(t("explore_season_report"),
                         expanded=bool(st.session_state.get("_profile_season_actions_expanded"))
                         or st.session_state.get("profile_season_source_destination") is not None):
            if st.session_state.get("profile_season_destination") not in season_choices:
                st.session_state["profile_season_destination"] = season_choices[0]
            selected_season = st.selectbox(
                t("season"), season_choices, key="profile_season_destination",
                format_func=lambda choice: f"{choice[0]} · {choice[1]}",
            )
            st.button(t("home_explore_championship"), key="profile_open_championship",
                      on_click=open_season_report, args=selected_season)
            source_year, source_class = selected_season
            metrics = {"races": t("race_starts"), "points": t("points")}
            source_metric = st.selectbox(
                t("metric"), list(metrics), key="profile_season_source_metric",
                format_func=metrics.get,
            )
            records = race_sprint[
                race_sprint["season_year"].eq(source_year) & race_sprint["category"].eq(source_class)
            ].copy()
            if source_metric == "races":
                records = records[records["session_type"].eq("RAC")]
            st.caption(t("classic_profile_season_evidence_method"))
            st.caption(t("contributing_record_count", count=len(records)))
            standings = career_finals[
                career_finals["season_year"].eq(source_year) & career_finals["category"].eq(source_class)
            ]
            if not standings.empty:
                render_dataframe(standings[["season_year", "category", "position", "source_url"]],
                             hide_index=True, width="stretch", column_config={
                                 "source_url": st.column_config.LinkColumn(t("standings_source")),
                             })
            records = page_source_records(
                records, "profile_season_source_destination",
                scope=(season_source_scope, selected_season, source_metric),
            )
            render_dataframe(records[evidence_columns], hide_index=True, width="stretch")
            if not records.empty:
                render_session_actions(records, "profile_season_source_destination")

    st.divider()

    # --- Best lap evolution ---
    st.subheader(t("best_lap_evolution"))
    bl = races[races["best_lap_time"].notna()].copy()
    bl["sec"] = bl["best_lap_time"].apply(lap_to_sec)
    bl = bl.dropna(subset=["sec"]).sort_values("date_end")
    if not bl.empty:
        bl["year"] = bl["season_year"].astype(str) + " · " + bl["category"]
        bl["label"] = bl["short_name"] + " " + bl["year"]
        fig = px.scatter(bl, x="label", y="sec", color="year",
                         title=t("race_best_laps_title", pilot=pilot), labels={"label": "", "sec": t("seconds_label")},
                         category_orders={"label": bl["label"].tolist()})
        fig.update_traces(marker=dict(size=8))
        fig.update_layout(height=400, xaxis_tickangle=-60)
        render_rider_chart(fig, pilot_id)

    # --- Top speed trend ---
    st.subheader(t("top_speed_trend"))
    ts = races[races["top_speed"].notna()].copy().sort_values("date_end")
    if not ts.empty:
        ts["label"] = ts["short_name"] + " " + ts["season_year"].astype(str)
        fig = px.line(ts, x="label", y="top_speed", color="category", markers=True,
                      title=t("race_top_speeds_title", pilot=pilot), labels={"label": "", "top_speed": t("kmh")},
                      category_orders={"label": ts["label"].tolist()})
        fig.update_layout(height=350, xaxis_tickangle=-60)
        render_rider_chart(fig, pilot_id)

    st.divider()

    # --- Head-to-head ---
    st.subheader(t("head_to_head"))
    others = premier_q(
        "SELECT DISTINCT full_name FROM riders r WHERE full_name != ? AND EXISTS "
        "(SELECT 1 FROM classifications c JOIN sessions s ON c.session_id = s.session_id "
        "WHERE c.rider_id = r.rider_id) ORDER BY full_name", [pilot], family=tuple(CATEGORY_FAMILIES),
    )
    if not others.empty:
        rival = st.selectbox(t("compare_with"), others["full_name"].tolist(), key="profile_rival")
        rival_races = premier_q("""
            SELECT s.session_id, e.season_year, e.short_name, e.date_end, c.position, c.rider_id
            FROM classifications c JOIN sessions s ON c.session_id = s.session_id
            JOIN events e ON s.event_id = e.event_id
            JOIN riders r ON c.rider_id = r.rider_id
            WHERE r.full_name = ? AND s.session_type = 'RAC' ORDER BY e.date_end""", [rival],
            family=tuple(CATEGORY_FAMILIES))
        p1 = races[["session_id", "season_year", "short_name", "date_end", "category", "position"]].rename(columns={"position": "pos1"})
        p2 = rival_races[["session_id", "position"]].rename(columns={"position": "pos2"})
        mg = p1.merge(p2, on="session_id", validate="one_to_one").sort_values("date_end")
        if not mg.empty:
            mg["label"] = mg["short_name"] + " " + mg["season_year"].astype(str) + " · " + mg["category"]
            label_order = mg["label"].tolist()
            mg["winner"] = mg.apply(lambda r: pilot if r.pos1 < r.pos2 else rival if r.pos2 < r.pos1 else "Tie", axis=1)
            wc = mg["winner"].value_counts()
            c1, c2, c3 = st.columns(3, vertical_alignment="bottom")
            with c1:
                render_rider_heading(pilot, pilot_id)
                st.metric(t("comparison_finishes_ahead"), wc.get(pilot, 0))
            c2.metric(t("ties"), wc.get("Tie", 0))
            with c3:
                render_rider_heading(rival, unique_rider_id(rival_races))
                st.metric(t("comparison_finishes_ahead"), wc.get(rival, 0))
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=mg["label"], y=mg["pos1"], mode="lines+markers", name=pilot))
            fig.add_trace(go.Scatter(x=mg["label"], y=mg["pos2"], mode="lines+markers", name=rival))
            max_p = max(mg["pos1"].max(), mg["pos2"].max())
            fig.update_layout(title=t("pilot_vs_rival_title", pilot=pilot, rival=rival),
                              yaxis=dict(autorange=False, title=t("position"), dtick=1, range=[max_p + 0.5, 0.5], tick0=1),
                              xaxis=dict(tickangle=-60, categoryorder="array", categoryarray=label_order),
                              height=400, hovermode="x unified")
            render_rider_chart(fig, pilot_id, unique_rider_id(rival_races))


# =====================================================================
# 📈 CROSS-YEAR
# =====================================================================
elif viz == "📈 Cross-Year":
    st.header(t("cross_year_header"))
    st.caption(t("cross_year_caption"))

    cross_options = [
        t("cross_bar_chart_race"),
        t("cross_bump_chart"),
        t("cross_championship_concentration"),
        t("cross_top_riders"),
        t("cross_team_evolution"),
        t("cross_constructor_evolution"),
        t("cross_rider_career"),
        t("cross_dnf_safety"),
        t("cross_pole_stats"),
        t("cross_qualifying_race"),
        t("cross_race_competitiveness"),
        t("cross_season_dominance"),
        t("cross_nationality_trends"),
        t("cross_circuit_pace"),
        t("cross_champions_matrix"),
        t("cross_constructor_eras"),
    ]
    if st.session_state.get("cross_analysis") not in cross_options:
        st.session_state.pop("cross_analysis", None)
    cross = st.selectbox(t("chart_label"), cross_options, key="cross_analysis")

    if cross == t("cross_champions_matrix"):
        st.subheader(t("cross_champions_matrix"))
        st.caption(t("champions_matrix_method"))
        champions = load_archive_finals(tuple(comparison_categories or [selected_category]))
        champions = champions[champions["position"].eq(1)].copy()
        if champions.empty:
            st.info(t("no_data")); st.stop()
        first, last = int(champions["season_year"].min()), int(champions["season_year"].max())
        if first < last:
            saved_era = st.session_state.get("champion_era")
            if saved_era is not None and not first <= saved_era[0] <= saved_era[1] <= last:
                st.session_state.pop("champion_era", None)
            first, last = st.slider(
                t("seasons"), first, last,
                value=None if "champion_era" in st.session_state else (max(first, last - 14), last),
                key="champion_era",
            )
        champions = champions[champions["season_year"].between(first, last)]
        if champions.empty:
            st.info(t("no_data")); st.stop()
        winners = champions.groupby(["category", "season_year"]).agg(
            rider=("rider", lambda names: " & ".join(sorted(set(names)))),
            identity=("rider_id", lambda identities: "|".join(sorted(set(identities)))),
        ).reset_index()
        names = winners.pivot(index="category", columns="season_year", values="rider").reindex(
            index=[category for category in CATEGORY_ORDER if category in winners["category"].unique()],
            columns=range(first, last + 1),
        )
        identities = winners.pivot(index="category", columns="season_year", values="identity").reindex_like(names)
        years_as_rows = st.toggle(t("champion_year_rows"), key="champion_year_rows")
        if years_as_rows:
            names, identities = names.T, identities.T
        codes = {identity: index for index, identity in enumerate(sorted(set(winners["identity"])))}
        palette = px.colors.qualitative.Alphabet
        scale = [
            [position / max(1, len(codes) - 1), palette[position % len(palette)]]
            for position in range(max(2, len(codes)))
        ]
        fig = go.Figure(go.Heatmap(
            x=names.columns.tolist(), y=names.index.tolist(),
            z=identities.map(lambda value: codes[value] if pd.notna(value) else np.nan).values,
            text=names.map(
                lambda value: " & ".join(name.split(" ")[-1][:10] for name in value.split(" & "))
                if pd.notna(value) else ""
            ).values,
            customdata=names.fillna("").values, texttemplate="%{text}", textfont=dict(size=10),
            colorscale=scale, zmin=0, zmax=max(1, len(codes) - 1), showscale=False, hoverongaps=False,
            hovertemplate="%{y} · %{x}<br>%{customdata}<extra></extra>", xgap=2, ygap=2,
        ))
        fig.update_layout(
            height=max(300, len(names) * (28 if years_as_rows else 70) + (100 if years_as_rows else 0)),
            xaxis=dict(title=t("category") if years_as_rows else t("year"), type="category"),
            yaxis=dict(
                title=t("year") if years_as_rows else t("category"), type="category", autorange="reversed",
            ),
        )
        st.plotly_chart(fig, width="stretch")
        with st.expander(t("official_final_standings")):
            render_dataframe(champions[["season_year", "category", "rider", "source_url"]].rename(columns={
                "season_year": t("year"), "category": t("category"), "rider": t("rider"),
                "source_url": t("standings_source"),
            }), hide_index=True, width="stretch", column_config={
                t("standings_source"): st.column_config.LinkColumn(t("standings_source")),
            })
        with st.expander(t("contributing_records"), expanded=True):
            st.caption(t("champions_matrix_source_method"))
            source_classes = [category for category in CATEGORY_ORDER if category in winners["category"].unique()]
            if st.session_state.get("champion_source_class") not in source_classes:
                st.session_state["champion_source_class"] = None
            source_class = st.selectbox(
                t("category"), source_classes, index=None, key="champion_source_class",
            )
            source_years = list(range(first, last + 1))
            if st.session_state.get("champion_source_year") not in source_years:
                st.session_state["champion_source_year"] = None
            source_year = st.selectbox(t("season"), source_years, index=None, key="champion_source_year")
            if source_class is not None and source_year is not None:
                records = champions[
                    champions["category"].eq(source_class) & champions["season_year"].eq(source_year)
                ].copy()
                records = records.rename(columns={"category": "display_category"})
                records["category"] = records["stored_category"]
                st.caption(t("contributing_record_count", count=len(records)))
                records = page_source_records(
                    records, "champion_source_destination",
                    scope=(tuple(comparison_categories or [selected_category]), first, last, source_class, source_year),
                    identity_columns=("season_year", "category", "rider_id"),
                )
                render_dataframe(records, hide_index=True, width="stretch")
                if not records.empty:
                    render_standing_actions(records, "champion_source")

    elif cross == t("cross_constructor_eras"):
        st.subheader(t("cross_constructor_eras"))
        st.caption(t("constructor_eras_method"))
        victories = premier_q("""
            SELECT e.season_year, s.category, COALESCE(c.constructor_name, t.constructor) AS constructor,
                COUNT(*) AS wins
            FROM classifications c JOIN sessions s ON s.session_id=c.session_id
            JOIN events e ON e.event_id=s.event_id
            LEFT JOIN teams t ON t.team_id=c.team_id AND t.season_year=e.season_year
            WHERE s.session_type='RAC' AND s.status='FINISHED' AND c.position=1
            GROUP BY e.season_year, s.category, COALESCE(c.constructor_name, t.constructor)
        """, family=tuple(comparison_categories or [selected_category]))
        if victories.empty:
            st.info(t("no_data")); st.stop()
        top_n = st.slider(t("constructor_eras_top"), 3, 15,
                          value=None if "constructor_era_top" in st.session_state else 8,
                          key="constructor_era_top")
        eras = constructor_eras(victories, top_n, t("constructor_unknown"), t("constructor_other"))
        eras["decade"] = eras["decade"].astype(str)
        eras["_source_group"] = [
            json.dumps([row.category, int(row.decade), row.constructor]) for row in eras.itertuples()
        ]
        fig = px.bar(
            eras, x="decade", y="share", color="constructor", facet_row="category",
            custom_data=["wins", "_source_group"], category_orders={
                "category": [category for category in CATEGORY_ORDER if category in eras["category"].unique()],
                "decade": sorted(eras["decade"].unique()),
            },
            labels={"decade": t("decade"), "share": t("constructor_win_share"),
                    "constructor": t("constructor"), "category": t("category")},
            height=max(350, eras["category"].nunique() * 230 + 100),
        )
        fig.update_traces(
            hovertemplate="%{x}<br>%{fullData.name}<br>%{customdata[0]} · %{y:.1f}%<extra></extra>"
        )
        fig.update_yaxes(range=[0, 100], title_text="", ticksuffix="%", tickvals=[0, 50, 100])
        fig.update_xaxes(type="category")
        fig.for_each_annotation(lambda annotation: annotation.update(text=annotation.text.split("=")[-1]))
        fig.update_layout(
            legend=dict(orientation="h", y=1.02, yanchor="bottom", title_text=""),
            margin=dict(l=60, r=45, t=90, b=60),
        )
        selection = st.plotly_chart(
            fig, width="stretch", key=f"constructor_eras_{comparison_categories}_{top_n}",
            on_select="rerun", selection_mode="points",
        )
        render_dataframe(eras.drop(columns="_source_group").rename(columns={
            "category": t("category"), "decade": t("decade"), "constructor": t("constructor"),
            "wins": t("wins"), "share": t("constructor_win_share"),
        }), width="stretch", hide_index=True)
        render_constructor_era_sources(
            victories, eras, top_n, tuple(comparison_categories or [selected_category]), selection,
        )

    # --- Animated Bar Chart Race ---
    elif cross == t("cross_bar_chart_race"):
        st.subheader(t("bar_chart_race_title"))
        st.caption(t("bar_chart_race_caption"))

        race_metric = st.radio(t("metric"), [
            t("constructor_wins"), t("constructor_points"),
            t("rider_wins"), t("rider_points"),
        ], horizontal=True, key="bar_race_metric")
        is_wins = race_metric in [t("constructor_wins"), t("rider_wins")]
        if not is_wins:
            st.caption(t("point_animation_limits"))

        from raceplotly.plots import barplot

        if race_metric in [t("constructor_wins"), t("constructor_points")]:
            is_wins = race_metric == t("constructor_wins")
            cdata = premier_q("""
                SELECT e.season_year, e.short_name, e.date_end,
                    COALESCE(c.constructor_name, t.constructor) AS Item,
                    COUNT(CASE WHEN c.position = 1 AND s.session_type = 'RAC' THEN 1 END) AS wins,
                    SUM(c.points) AS pts, COUNT(*) AS source_count
                FROM classifications c
                JOIN sessions s ON c.session_id = s.session_id
                JOIN events e ON s.event_id = e.event_id
                LEFT JOIN teams t ON c.team_id = t.team_id AND t.season_year = e.season_year
                WHERE s.session_type IN ('RAC','SPR') AND COALESCE(c.constructor_name, t.constructor) IS NOT NULL
                    AND (e.season_year>=1990 OR ?=1)
                GROUP BY e.season_year, e.short_name, e.date_end, COALESCE(c.constructor_name, t.constructor)
                HAVING ?=1 OR COUNT(c.points)=COUNT(*)
                ORDER BY e.date_end
            """, [int(is_wins), int(is_wins)])
            if cdata.empty:
                st.info(t("no_data")); st.stop()
            val_col = "wins" if is_wins else "pts"

        else:
            is_wins = race_metric == t("rider_wins")
            cdata = premier_q("""
                SELECT e.season_year, e.short_name, e.date_end, r.full_name AS Item,
                    COUNT(CASE WHEN c.position = 1 AND s.session_type = 'RAC' THEN 1 END) AS wins,
                    SUM(c.points) AS pts, COUNT(*) AS source_count
                FROM classifications c
                JOIN sessions s ON c.session_id = s.session_id
                JOIN events e ON s.event_id = e.event_id
                JOIN riders r ON c.rider_id = r.rider_id
                WHERE s.session_type IN ('RAC','SPR')
                    AND (e.season_year>=1990 OR ?=1)
                GROUP BY e.season_year, e.short_name, e.date_end, r.full_name
                HAVING ?=1 OR COUNT(c.points)=COUNT(*)
                ORDER BY e.date_end
            """, [int(is_wins), int(is_wins)])
            if cdata.empty:
                st.info(t("no_data")); st.stop()
            val_col = "wins" if is_wins else "pts"

        # Compute cumulative per GP (finest granularity)
        cdata = cdata.sort_values("date_end")
        cdata["GP"] = cdata["short_name"] + " " + cdata["season_year"].astype(str)
        cdata["cumulative"] = cdata.groupby("Item")[val_col].cumsum()
        cdata["source_group_id"] = [
            json.dumps([int(row.season_year), None if pd.isna(row.short_name) else row.short_name,
                        None if pd.isna(row.date_end) else str(row.date_end),
                        None if pd.isna(row.Item) else row.Item])
            for row in cdata.itertuples()
        ]

        # Build ordered list of unique GPs
        gp_order = list(dict.fromkeys(cdata["GP"]))

        # Sample every N GPs based on slider
        n_step = st.slider(t("gps_per_frame"), min_value=1, max_value=20,
                           value=None if "bar_race_step" in st.session_state else 5,
                           help=t("gps_per_frame_help"), key="bar_race_step")
        sampled_gps = [gp_order[i] for i in range(0, len(gp_order), n_step)]
        # Always include the last GP
        if gp_order[-1] not in sampled_gps:
            sampled_gps.append(gp_order[-1])

        # Keep only sampled GPs — for each item, take the last cumulative value at or before each sample point
        gp_to_idx = {gp: i for i, gp in enumerate(gp_order)}
        cdata["_gp_idx"] = cdata["GP"].map(gp_to_idx)

        # Use zero-padded numeric IDs as Time column so raceplotly sorts correctly
        # (raceplotly uses np.sort which sorts alphabetically — "AUS" < "JPN" breaks chronological order)
        sampled_time_ids = [f"{i:04d} {gp}" for i, gp in enumerate(sampled_gps)]
        time_id_to_gp = dict(zip(sampled_time_ids, sampled_gps))

        rows = []
        all_items = cdata["Item"].unique()
        for item in all_items:
            item_data = cdata[cdata["Item"] == item].set_index("_gp_idx")["cumulative"]
            prev_val = 0
            for time_id, gp in zip(sampled_time_ids, sampled_gps):
                gp_idx = gp_to_idx[gp]
                valid = item_data[item_data.index <= gp_idx]
                val = float(valid.iloc[-1]) if not valid.empty else prev_val
                prev_val = val
                rows.append({"Item": item, "Value": val, "Time": time_id})

        plot_data = pd.DataFrame(rows)

        # Add Start frame (sorts before "0000" alphabetically)
        start = pd.DataFrame({"Item": all_items, "Value": 0, "Time": "0000 Start"})
        plot_data = pd.concat([start, plot_data], ignore_index=True)

        # Only keep top 20 items by final value
        top_items = plot_data.groupby("Item")["Value"].max().nlargest(20).index
        plot_data = plot_data[plot_data["Item"].isin(top_items)]

        # Assign consistent colors per item
        # Brand colors for known constructors (avoid very dark colors for text readability)
        CONSTRUCTOR_COLORS = {
            "Ducati": "#CC0000", "Honda": "#2E8B57", "Yamaha": "#0066CC",
            "KTM": "#FF6600", "Aprilia": "#666666", "Suzuki": "#00BCD4",
            "Kawasaki": "#00CC00", "APR": "#666666",
        }
        all_items = plot_data.groupby("Item")["Value"].max().sort_values(ascending=False).index.tolist()
        # Use bright/medium palettes — exclude very dark colors that hide black text
        palette = [c for c in (
            px.colors.qualitative.Plotly + px.colors.qualitative.Set2 +
            px.colors.qualitative.Pastel + px.colors.qualitative.Safe
        ) if c.lower() not in ("#000000", "#1a1a1a", "#2e2e2e", "#333333")]
        color_map = {}
        palette_idx = 0
        for item in all_items:
            if item in CONSTRUCTOR_COLORS:
                color_map[item] = CONSTRUCTOR_COLORS[item]
            else:
                color_map[item] = palette[palette_idx % len(palette)]
                palette_idx += 1

        # Add color column directly (raceplotly's dict handling is buggy)
        plot_data["color"] = plot_data["Item"].map(color_map)

        my_raceplot = barplot(
            plot_data,
            item_column="Item",
            value_column="Value",
            time_column="Time",
            item_color=None,
        )
        # Override the random colors with our fixed ones
        my_raceplot.df["color"] = my_raceplot.df["Item"].map(color_map)
        fig = my_raceplot.plot(
            title=race_metric,
            item_label="",
            value_label=t("cumulative_total"),
            time_label="Grand Prix",
            frame_duration=800,
            orientation="horizontal",
        )
        fig.update_layout(height=600, template="streamlit",
                          paper_bgcolor=None, plot_bgcolor=None,
                          yaxis=dict(showticklabels=True, tickfont=dict(size=12)),
                          xaxis=dict(tickformat="d"))

        # Fix text labels: show name + value, dark color, integer format
        def fix_traces(traces):
            for trace in traces:
                if hasattr(trace, "textfont"):
                    trace.textfont = dict(color="#1a1a1a", size=11)
                if hasattr(trace, "texttemplate") or hasattr(trace, "text"):
                    trace.texttemplate = "%{y} — %{x:d}"
                    trace.textposition = "inside"
                    trace.insidetextanchor = "start"
                    trace.constraintext = "none"
        fix_traces(fig.data)
        for frame in fig.frames:
            fix_traces(frame.data)

        # Add a time marker trace — a large text label showing the current GP/year
        # This is the most reliable way to show animated text in Plotly
        max_val = plot_data["Value"].max()
        # Add invisible scatter with text to initial data
        fig.add_trace(go.Scatter(
            x=[max_val * 0.85], y=[0.5],
            mode="text", text=["Start"],
            textfont=dict(size=36), opacity=0.35,
            textposition="middle center",
            showlegend=False, xaxis="x", yaxis="y",
        ))
        time_trace_idx = len(fig.data) - 1
        # Update each frame to include this trace with the current GP name (strip numeric prefix)
        for frame in fig.frames:
            raw_name = frame.name if frame.name else ""
            # Strip "0000 " prefix to show just "JPN 1990" or "Start"
            gp_display = raw_name.split(" ", 1)[1] if " " in raw_name and raw_name[:4].isdigit() else raw_name
            time_trace = go.Scatter(
                x=[max_val * 0.85], y=[0.5],
                mode="text", text=[gp_display],
                textfont=dict(size=36), opacity=0.35,
                textposition="middle center",
                showlegend=False,
            )
            frame.data = tuple(list(frame.data) + [time_trace])
            # Tell Plotly which traces to animate
            if not frame.traces:
                frame.traces = tuple(range(len(frame.data)))

        # Style play/pause buttons for visibility
        if fig.layout.updatemenus:
            for menu in fig.layout.updatemenus:
                menu.bgcolor = None
                menu.font = dict(size=13)
                menu.bordercolor = None
                menu.borderwidth = 1
        st.plotly_chart(fig, width="stretch")
        render_bar_race_sources(
            cdata, sampled_gps, gp_to_idx,
            race_metric in [t("constructor_wins"), t("constructor_points")],
            is_wins, selected_category,
        )

    # --- Championship Bump Chart ---
    elif cross == t("cross_bump_chart"):
        st.subheader(t("bump_chart_subheader"))
        st.caption(t("bump_chart_caption"))
        bump_yr = st.selectbox(t("season"), year_list, key="bump_yr")
        if bump_yr < 1990:
            show_historical_standings(bump_yr, selected_category)
            st.stop()

        official = load_official_standings(bump_yr, selected_category)
        if final_points_need_verification(official):
            show_official_standings(official, bump_yr)
            st.stop()
        bump = load_championship(bump_yr, selected_category).rename(columns={"race_pts": "pts"})

        if bump.empty:
            st.info(t("no_data")); st.stop()

        events_order = bump.drop_duplicates("short_name").sort_values("date_end")["short_name"].tolist()
        event_map = {e: i for i, e in enumerate(events_order)}
        pivot = bump.pivot_table(index="rider", columns="short_name", values="pts",
                                  aggfunc="sum", fill_value=0)
        # Reorder columns chronologically
        pivot = pivot[[e for e in events_order if e in pivot.columns]]
        cum = pivot.cumsum(axis=1)
        # Rank at each event (1 = most points)
        ranks = cum.rank(ascending=False, method="min").astype(int)

        # Show top N riders
        n_show = st.slider(t("show_top_n"), 5, 22,
                          value=None if "bump_n" in st.session_state else 10, key="bump_n")
        final_top = cum.iloc[:, -1].nlargest(n_show).index.tolist()
        ranks_top = ranks.loc[final_top]

        # Build long-form for plotting
        ranks_long = ranks_top.T.reset_index()
        ranks_long.columns = ["GP"] + list(ranks_top.index)
        ranks_long = ranks_long.melt(id_vars="GP", var_name="Rider", value_name="Position")
        parent_groups = championship_parent_groups(bump.rename(columns={"pts": "race_pts"}))
        source_scope = (bump_yr, selected_category, tuple(parent_groups["championship_input_group_id"]))
        if st.session_state.get("_bump_source_scope") != source_scope:
            for key in ("bump_source_rider", "bump_source_gp", "bump_source_metric",
                        "bump_source_destination", "bump_source_destination_page", "_bump_source_chart"):
                st.session_state.pop(key, None)
            st.session_state["_bump_source_scope"] = source_scope
        ranks_long["_source_group"] = [
            json.dumps([row.Rider, json.dumps(None if pd.isna(row.GP) else row.GP)])
            for row in ranks_long.itertuples()
        ]

        fig = px.line(ranks_long, x="GP", y="Position", color="Rider",
                      markers=True, custom_data=["_source_group"],
                      title=t("bump_chart_title", year=bump_yr),
                      category_orders={"GP": events_order},
                      labels={"GP": t("grand_prix_label"), "Position": t("championship_position_label")})
        # Make lines thicker, markers larger for bump chart aesthetics
        fig.update_traces(line=dict(width=3), marker=dict(size=8))
        max_pos = int(ranks_long["Position"].max())
        fig.update_layout(
            height=max(500, n_show * 35),
            yaxis=dict(autorange=False, dtick=1, range=[max_pos + 0.5, 0.5], tick0=1),
            xaxis_tickangle=-45, hovermode="x unified",
        )
        selection = st.plotly_chart(
            fig, width="stretch", key=f"cross_bump_positions_{source_scope}_{n_show}",
            on_select="rerun", selection_mode="points",
        )

        # Final standings table
        final = cum.iloc[:, -1].sort_values(ascending=False).reset_index()
        final.columns = ["Rider", "Points"]
        final.insert(0, "Pos", range(1, len(final) + 1))
        if not official.empty:
            show_official_standings(official, bump_yr)
        else:
            st.caption(t("home_championship_method"))
            render_dataframe(with_season_category(final.head(n_show).assign(Year=bump_yr), "Year", selected_category),
                         width="stretch", hide_index=True)
        chart_choices = {
            row["_source_group"]: (row.Rider, json.dumps(None if pd.isna(row.GP) else row.GP))
            for _, row in ranks_long.iterrows()
        }
        try:
            chosen = selected_chart_group(selection["selection"]["points"], chart_choices)
        except ValueError as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
        if chosen is None:
            st.session_state.pop("_bump_source_chart", None)
        elif st.session_state.get("_bump_source_chart") != chosen:
            st.session_state["bump_source_rider"], st.session_state["bump_source_gp"] = chart_choices[chosen]
            st.session_state["bump_source_metric"] = "rank_comparison"
            st.session_state["_bump_source_chart"] = chosen
        render_championship_source_inputs(
            parent_groups, cum, events_order, year=bump_yr, family=selected_category,
            actual_class=None, scope=source_scope, key="bump_source",
        )

    # --- Championship Concentration: % of max possible points ---
    elif cross == t("cross_championship_concentration"):
        st.subheader(t("championship_concentration"))
        st.caption(t("championship_concentration_caption"))

        conc = premier_q("""
            SELECT e.season_year, r.full_name AS rider, SUM(c.points) AS pts,
                COUNT(CASE WHEN s.session_type = 'RAC' THEN 1 END) AS races,
                COUNT(CASE WHEN s.session_type = 'SPR' THEN 1 END) AS sprints,
                COUNT(*) AS source_count, COUNT(c.points) AS point_count
            FROM classifications c JOIN sessions s ON c.session_id = s.session_id
            JOIN events e ON s.event_id = e.event_id
            JOIN riders r ON c.rider_id = r.rider_id
            WHERE s.session_type IN ('RAC','SPR') AND e.season_year>=1993
            GROUP BY e.season_year, r.full_name
            HAVING COUNT(c.points)=COUNT(*)
            ORDER BY e.season_year, pts DESC
        """)
        if conc.empty:
            st.info(t("no_data")); st.stop()

        conc["max_pts"] = nominal_maximum(conc["season_year"], conc["races"], conc["sprints"])
        conc["rider_season_group_id"] = [
            "efficiency:" + json.dumps(
                [int(row["season_year"]), None if pd.isna(row["rider"]) else row["rider"]], ensure_ascii=True,
            )
            for _, row in conc.iterrows()
        ]
        st.caption(t("recorded_efficiency_method"))

        rows = []
        official_by_year = {}
        for yr, grp in conc.groupby("season_year"):
            official = load_official_standings(int(yr), selected_category)
            if final_points_need_verification(official):
                st.caption(f"{t('season')} {int(yr)}")
                show_official_standings(official, int(yr))
                continue
            if official.empty or not official["is_final"].all():
                continue
            official_by_year[int(yr)] = official.copy()
            top3 = official.head(3).rename(columns={"points": "official_pts"}).merge(
                grp, on="rider", how="left"
            )
            top3_names = ", ".join(top3["rider"].tolist())
            champion = top3.iloc[0]
            efficiencies = pd.Series(points_efficiency(top3["pts"], top3["max_pts"]))
            champ_pct = efficiencies.iloc[0]
            top3_avg_pct = efficiencies.mean() if len(efficiencies) == 3 and efficiencies.notna().all() else np.nan
            rows.append({
                "Year": str(int(yr)),
                "Champion": champion["rider"],
                "Champion Pts": champion["official_pts"],
                "Champion Max": champion["max_pts"],
                "Champion %": champ_pct,
                "Top 3 Avg %": top3_avg_pct,
                "Top 3": top3_names,
            })
        df = pd.DataFrame(rows)
        if df.empty:
            st.info(t("no_data")); st.stop()

        fig = go.Figure()
        fig.add_trace(go.Bar(x=df["Year"], y=df["Top 3 Avg %"], name=t("top3_avg_efficiency"),
                              customdata=[[f"top3:{year}"] for year in df["Year"]],
                             marker_color="#3498db", text=df["Top 3 Avg %"].astype(str) + "%",
                             textposition="outside"))
        fig.add_trace(go.Scatter(x=df["Year"], y=df["Champion %"], name=t("champion_efficiency"),
                                  customdata=[[f"champion:{year}"] for year in df["Year"]],
                                 mode="lines+markers", marker=dict(size=10, color="#e74c3c"),
                                 line=dict(width=3)))
        max_val = max(100, df["Top 3 Avg %"].max(), df["Champion %"].max())
        fig.update_layout(height=450, title=t("points_efficiency_title"),
                          yaxis_title=t("pct_max_possible_points"), hovermode="x unified",
                          yaxis=dict(range=[0, max_val * 1.15]))
        source_scope = (selected_category, tuple(df["Year"]))
        if st.session_state.get("_efficiency_evidence_scope") != source_scope:
            st.session_state.update(
                eff_source_year=None, eff_source_metric="top3", eff_source_destination=None,
                _efficiency_evidence_scope=source_scope, _eff_source_chart=None,
            )
        selection = st.plotly_chart(fig, width="stretch", key=f"cross_efficiency_{source_scope}",
                                    on_select="rerun", selection_mode="points")
        source_groups = {f"{metric}:{year}": (metric, int(year))
                         for year in df["Year"] for metric in ("top3", "champion")}
        try:
            selected_group = selected_chart_group(selection["selection"]["points"], list(source_groups))
        except ValueError as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
        if selected_group is None:
            st.session_state["_eff_source_chart"] = None
        elif st.session_state.get("_eff_source_chart") != (source_scope, selected_group):
            st.session_state["eff_source_metric"], st.session_state["eff_source_year"] = source_groups[selected_group]
            st.session_state["_eff_source_chart"] = (source_scope, selected_group)

        render_dataframe(with_season_category(df, "Year", selected_category), width="stretch", hide_index=True)
        with st.expander(t("contributing_records"), expanded=st.session_state.get("eff_source_year") is not None):
            st.caption(t("classic_efficiency_evidence_method"))
            years = [int(year) for year in df["Year"]]
            if st.session_state.get("eff_source_year") not in years:
                st.session_state["eff_source_year"] = None
            source_year = st.selectbox(t("season"), years, index=None, key="eff_source_year")
            metrics = {"top3": t("top3_avg_efficiency"), "champion": t("champion_efficiency"),
                       "all": t("efficiency_source_all")}
            source_metric = st.selectbox(t("metric"), list(metrics), key="eff_source_metric",
                                         format_func=metrics.get)
            if source_year is not None:
                groups = conc[conc["season_year"].eq(source_year)].copy()
                raw = load_efficiency_source_rows(groups, source_year, selected_category)
                try:
                    evidence = cross_efficiency_evidence(
                        raw, groups, official_by_year[source_year], season=source_year, needs_verification=False,
                    )
                except (TypeError, ValueError) as error:
                    st.error(t("navigation_error", reason=str(error)))
                    st.stop()
                parent = df[df["Year"].eq(str(source_year))].iloc[0]
                comparisons = {
                    "champion_points": "Champion Pts", "champion_max": "Champion Max",
                    "champion_pct": "Champion %", "top3_avg_pct": "Top 3 Avg %",
                }
                if (not evidence["eligible"]
                        or evidence["official_top3"].iloc[0]["rider"] != parent["Champion"]
                        or any(not ((pd.isna(evidence[key]) and pd.isna(parent[column]))
                                    or evidence[key] == parent[column])
                               for key, column in comparisons.items())):
                    st.error(t("efficiency_evidence_mismatch"))
                    st.stop()
                standings = (official_by_year[source_year] if source_metric == "all"
                             else evidence["official_top3"])
                if source_metric == "champion":
                    standings = standings.head(1)
                standings = page_source_records(
                    standings.assign(season_year=source_year), "eff_source_standing_destination",
                    scope=(source_scope, source_year, source_metric),
                    identity_columns=("season_year", "category", "rider_id"),
                )
                render_dataframe(standings, hide_index=True, width="stretch")
                if not standings.empty:
                    render_standing_actions(standings, "eff_source_standing")
                calculations = evidence["rider_efficiencies"]
                if source_metric == "champion":
                    calculations = calculations.head(1)
                if source_metric == "all":
                    calculations = groups.copy()
                    calculations["efficiency_pct"] = points_efficiency(calculations["pts"], calculations["max_pts"])
                    calculations["name_group_rider_ids"] = [
                        sorted(set(raw.loc[raw["rider_season_group_id"].eq(group), "rider_id"]))
                        for group in calculations["rider_season_group_id"]
                    ]
                    render_dataframe(calculations[[
                        "rider", "pts", "races", "sprints", "max_pts", "efficiency_pct", "name_group_rider_ids",
                    ]], hide_index=True, width="stretch")
                    records = raw.copy()
                else:
                    render_dataframe(calculations[[
                        "rider_id", "rider", "official_pts", "pts", "races", "sprints", "max_pts",
                        "efficiency_pct", "efficiency_available", "name_group_rider_ids",
                    ]], hide_index=True, width="stretch")
                    records = evidence["classification_inputs"]
                    records = records[records["rider_season_group_id"].isin(
                        calculations["rider_season_group_id"].dropna()
                    )].copy()
                records["stored_category"] = records["category"]
                records["category"] = records["category"].map(canonical_category)
                st.caption(t("contributing_record_count", count=len(records)))
                records = page_source_records(
                    records, "eff_source_destination", scope=(source_scope, source_year, source_metric),
                )
                render_dataframe(records, hide_index=True, width="stretch")
                if not records.empty:
                    render_session_actions(records, "eff_source_destination")

    # --- Top Riders Evolution ---
    elif cross == t("cross_top_riders"):
        st.subheader(t("top_riders_evolution"))
        st.caption(t("top_riders_evolution_caption"))

        rider_yr = premier_q("""
            SELECT e.season_year, r.full_name AS rider,
                SUM(CASE WHEN s.session_type = 'RAC' THEN c.points ELSE 0 END) AS race_pts,
                CASE WHEN COUNT(c.points)=COUNT(*) THEN SUM(c.points) END AS total_pts,
                COUNT(CASE WHEN s.session_type = 'RAC' AND c.position = 1 THEN 1 END) AS wins,
                COUNT(CASE WHEN s.session_type = 'RAC' AND c.position <= 3 THEN 1 END) AS podiums,
                COUNT(CASE WHEN s.session_type = 'RAC' THEN 1 END) AS races,
                COUNT(CASE WHEN s.session_type = 'SPR' THEN 1 END) AS sprints,
                COUNT(*) AS source_count, COUNT(c.points) AS point_count
            FROM classifications c JOIN sessions s ON c.session_id = s.session_id
            JOIN events e ON s.event_id = e.event_id
            JOIN riders r ON c.rider_id = r.rider_id
            WHERE s.session_type IN ('RAC','SPR')
            GROUP BY e.season_year, r.full_name
        """)
        if rider_yr.empty:
            st.info(t("no_data")); st.stop()

        # Max possible points
        rider_yr["max_pts"] = nominal_maximum(rider_yr["season_year"], rider_yr["races"], rider_yr["sprints"])
        rider_yr["pts_pct"] = points_efficiency(rider_yr["total_pts"], rider_yr["max_pts"])
        st.caption(t("recorded_efficiency_method"))
        rider_yr["Year"] = rider_yr["season_year"].astype(str)
        rider_yr["rider_season_group_id"] = [
            "rider-season:" + json.dumps([int(row.season_year), row.rider])
            for row in rider_yr.itertuples(index=False)
        ]

        # Pick top riders by total career wins
        career_wins = rider_yr.groupby("rider")["wins"].sum().nlargest(10).index.tolist()
        top = rider_yr[rider_yr["rider"].isin(career_wins)]

        # Wins per year
        fig = px.line(top, x="Year", y="wins", color="rider", markers=True,
                      title=t("race_wins_per_season"), labels={"wins": t("wins")},
                      custom_data=["rider_season_group_id"])
        fig.update_layout(height=420, hovermode="x unified")
        win_selection = st.plotly_chart(fig, width="stretch", key=f"top_wins_{selected_category}",
                                       on_select="rerun", selection_mode="points")

        # Points % per year
        fig2 = px.line(top, x="Year", y="pts_pct", color="rider", markers=True,
                       title=t("points_efficiency_pct_title"),
                       labels={"pts_pct": t("points_pct")},
                       custom_data=["rider_season_group_id"])
        fig2.update_layout(height=420, hovermode="x unified")
        efficiency_selection = st.plotly_chart(
            fig2, width="stretch", key=f"top_efficiency_{selected_category}",
            on_select="rerun", selection_mode="points")

        # Podiums per year
        fig3 = px.line(top, x="Year", y="podiums", color="rider", markers=True,
                       title=t("podiums_per_season"), labels={"podiums": t("podiums")},
                       custom_data=["rider_season_group_id"])
        fig3.update_layout(height=420, hovermode="x unified")
        podium_selection = st.plotly_chart(
            fig3, width="stretch", key=f"top_podiums_{selected_category}",
            on_select="rerun", selection_mode="points")
        groups = {row["rider_season_group_id"]: row for _, row in top.iterrows()}
        source_scope = (selected_category, tuple(groups))
        if st.session_state.get("_top_source_scope") != source_scope:
            st.session_state["top_source_group"] = None
            st.session_state["_top_source_scope"] = source_scope
            st.session_state["_top_source_chart"] = {}
        chart_state = dict(st.session_state.get("_top_source_chart", {}))
        try:
            for metric, selection in (
                ("efficiency", efficiency_selection), ("wins", win_selection), ("podiums", podium_selection),
            ):
                selected = selected_chart_group(selection["selection"]["points"], list(groups))
                if selected is None:
                    chart_state.pop(metric, None)
                elif chart_state.get(metric) != selected:
                    st.session_state["top_source_group"] = selected
                    st.session_state["top_source_metric"] = metric
                    chart_state[metric] = selected
        except ValueError as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
        st.session_state["_top_source_chart"] = chart_state
        if st.session_state.get("top_source_group") not in groups:
            st.session_state["top_source_group"] = None
        chosen = st.selectbox(
            t("top_source_group"), list(groups), index=None, key="top_source_group",
            format_func=lambda value: f"{int(groups[value]['season_year'])} · {groups[value]['rider']}",
        )
        if chosen is not None:
            metric = st.selectbox(
                t("metric_label"), ["efficiency", "wins", "podiums"], key="top_source_metric",
                format_func=lambda value: t("points_pct" if value == "efficiency" else value),
            )
            parent = top[top["rider_season_group_id"].eq(chosen)]
            raw = load_efficiency_source_rows(parent, int(groups[chosen]["season_year"]), selected_category)
            try:
                evidence = top_rider_efficiency_evidence(raw, parent)
                race = raw["session_type"].eq("RAC")
                wins = race & raw["position"].eq(1)
                podiums = race & raw["position"].le(3)
                if int(wins.sum()) != groups[chosen]["wins"] or int(podiums.sum()) != groups[chosen]["podiums"]:
                    raise ValueError("Source wins/podiums do not match the selected SQL group")
                displayed = groups[chosen]["pts_pct"]
                actual = evidence["efficiency_pct"]
                if not ((pd.isna(displayed) and pd.isna(actual)) or
                        (pd.notna(displayed) and pd.notna(actual) and math.isclose(displayed, actual))):
                    raise ValueError("Source efficiency does not match the displayed calculation")
            except (TypeError, ValueError) as error:
                st.error(t("navigation_error", reason=str(error)))
                st.stop()
            records = raw if metric == "efficiency" else raw[wins if metric == "wins" else podiums]
            with st.expander(t("contributing_records"), expanded=True):
                st.caption(t("classic_top_rider_evidence_method"))
                st.caption(f"{t('source_rider_id')}: {', '.join(evidence['name_group_rider_ids'])}")
                st.caption(t("contributing_record_count", count=len(records)))
                records = page_source_records(
                    records, "top_source_destination", scope=(source_scope, chosen, metric))
                render_dataframe(records, hide_index=True, width="stretch")
                if not records.empty:
                    render_session_actions(records, "top_source_destination")

        # Summary table
        st.subheader(t("career_totals"))
        rider_yr = with_season_category(rider_yr, "season_year", selected_category)
        career = rider_yr[rider_yr["rider"].isin(career_wins)].groupby(["rider", t("category")]).agg(
            Seasons=("season_year", "nunique"), Races=("races", "sum"),
            Wins=("wins", "sum"), Podiums=("podiums", "sum"),
            Points=("total_pts", complete_points), Max_Pts=("max_pts", complete_points),
        ).reset_index()
        career["Pts %"] = points_efficiency(career["Points"], career["Max_Pts"])
        career = career.sort_values("Wins", ascending=False)
        career = career.drop("Max_Pts", axis=1)
        career.columns = ["Rider", t("category"), "Seasons", "Races", "Wins", "Podiums", "Points", "Pts %"]
        render_dataframe(career, width="stretch", hide_index=True)

    # --- Team Evolution ---
    elif cross == t("cross_team_evolution"):
        st.subheader(t("team_evolution"))
        st.caption(t("team_evolution_caption"))

        teams = premier_q("""
            SELECT e.season_year, COALESCE(ta.canonical_name, t.team_name) AS Team,
                SUM(c.points) AS total_pts,
                COUNT(CASE WHEN c.position = 1 AND s.session_type = 'RAC' THEN 1 END) AS wins,
                COUNT(CASE WHEN c.position <= 3 AND s.session_type = 'RAC' THEN 1 END) AS podiums,
                COUNT(DISTINCT r.rider_id) AS riders, COUNT(*) AS source_count
            FROM classifications c
            JOIN sessions s ON c.session_id = s.session_id
            JOIN events e ON s.event_id = e.event_id
            JOIN riders r ON c.rider_id = r.rider_id
            LEFT JOIN teams t ON c.team_id = t.team_id AND t.season_year = e.season_year
            LEFT JOIN team_aliases ta ON t.team_name = ta.team_name
            WHERE s.session_type IN ('RAC','SPR') AND t.team_name IS NOT NULL
            GROUP BY e.season_year, COALESCE(ta.canonical_name, t.team_name)
        """)
        if teams.empty:
            st.info(t("no_data")); st.stop()

        teams["Year"] = teams["season_year"].astype(str)
        teams["source_group_id"] = year_group_source_ids(teams, "team", "Team")
        teams["source_label"] = teams["Team"]

        # Top teams by career points
        career_pts = teams.groupby("Team")["total_pts"].sum().nlargest(10).index.tolist()
        top = teams[teams["Team"].isin(career_pts)]

        fig = px.line(top, x="Year", y="total_pts", color="Team", markers=True,
                      custom_data=["source_group_id"],
                      title=t("team_total_pts_title"),
                      labels={"total_pts": t("points")})
        fig.update_layout(height=450, hovermode="x unified")
        points_selection = st.plotly_chart(
            fig, width="stretch", key=f"team_evolution_points_{selected_category}_{tuple(teams['source_group_id'])}",
            on_select="rerun", selection_mode="points",
        )
        channels = [("points", points_selection)]

        # Team wins stacked
        team_wins = top[top["wins"] > 0]
        if not team_wins.empty:
            fig2 = px.bar(team_wins, x="Year", y="wins", color="Team", barmode="stack",
                          custom_data=["source_group_id"],
                          title=t("race_wins_by_team"), labels={"wins": t("wins")})
            fig2.update_layout(height=420)
            channels.append(("wins", st.plotly_chart(
                fig2, width="stretch", key=f"team_evolution_wins_{selected_category}_{tuple(teams['source_group_id'])}",
                on_select="rerun", selection_mode="points",
            )))

        # Team podiums
        fig3 = px.line(top, x="Year", y="podiums", color="Team", markers=True,
                       custom_data=["source_group_id"],
                       title=t("podiums_by_team"), labels={"podiums": t("podiums")})
        fig3.update_layout(height=420, hovermode="x unified")
        channels.append(("podiums", st.plotly_chart(
            fig3, width="stretch", key=f"team_evolution_podiums_{selected_category}_{tuple(teams['source_group_id'])}",
            on_select="rerun", selection_mode="points",
        )))

        # Team standings table per year
        st.subheader(t("alltime_team_rankings"))
        teams = with_season_category(teams, "season_year", selected_category)
        team_career = teams.groupby(["Team", t("category")]).agg(
            Seasons=("season_year", "nunique"), Points=("total_pts", "sum"),
            Wins=("wins", "sum"), Podiums=("podiums", "sum"),
        ).reset_index().sort_values("Points", ascending=False)
        render_dataframe(team_career.head(15), width="stretch", hide_index=True)
        render_year_group_sources(teams, channels, "team", selected_category, "team_evolution_source")

    # --- Constructor Evolution ---
    elif cross == t("cross_constructor_evolution"):
        st.subheader(t("constructor_evolution"))

        const = premier_q("""
            SELECT e.season_year, COALESCE(c.constructor_name, t.constructor) AS constructor,
                COUNT(DISTINCT r.rider_id) AS riders,
                CASE WHEN COUNT(c.points)=COUNT(*) THEN SUM(c.points) END AS total_pts,
                COUNT(CASE WHEN c.position = 1 AND s.session_type = 'RAC' THEN 1 END) AS wins,
                COUNT(CASE WHEN s.session_type = 'RAC' THEN 1 END) AS race_entries,
                COUNT(*) AS source_count
            FROM classifications c JOIN sessions s ON c.session_id = s.session_id
            JOIN events e ON s.event_id = e.event_id
            JOIN riders r ON c.rider_id = r.rider_id
            LEFT JOIN teams t ON c.team_id = t.team_id AND t.season_year = e.season_year
            WHERE s.session_type IN ('RAC','SPR') AND COALESCE(c.constructor_name, t.constructor) IS NOT NULL
            GROUP BY e.season_year, COALESCE(c.constructor_name, t.constructor)
        """)
        if const.empty:
            st.info(t("no_data")); st.stop()

        const["Year"] = const["season_year"].astype(str)
        const["total_pts"] = pd.to_numeric(const["total_pts"])
        const["avg_pts"] = (const["total_pts"] / const["riders"]).round(1)
        const["source_group_id"] = year_group_source_ids(const, "constructor", "constructor")
        const["source_label"] = const["constructor"]

        # Avg points per rider (fair comparison)
        fig = px.line(const, x="Year", y="avg_pts", color="constructor", markers=True,
                      custom_data=["source_group_id"],
                      title=t("constructor_avg_pts_title"),
                      labels={"avg_pts": t("avg_pts_rider_label"), "constructor": t("constructor")})
        fig.update_layout(height=420, hovermode="x unified")
        points_selection = st.plotly_chart(
            fig, width="stretch", key=f"constructor_evolution_points_{selected_category}_{tuple(const['source_group_id'])}",
            on_select="rerun", selection_mode="points",
        )

        # Win share per season (stacked area)
        const_wins = const[const["wins"] > 0].copy()
        fig2 = px.bar(const_wins, x="Year", y="wins", color="constructor", barmode="stack",
                      custom_data=["source_group_id"],
                      title=t("race_wins_by_constructor"),
                      labels={"wins": t("wins")})
        fig2.update_layout(height=420)
        wins_selection = st.plotly_chart(
            fig2, width="stretch", key=f"constructor_evolution_wins_{selected_category}_{tuple(const['source_group_id'])}",
            on_select="rerun", selection_mode="points",
        )

        # Number of riders per constructor
        fig3 = px.bar(const, x="Year", y="riders", color="constructor", barmode="group",
                      custom_data=["source_group_id"],
                      title=t("grid_size_constructor"),
                      labels={"riders": t("riders")})
        fig3.update_layout(height=400)
        riders_selection = st.plotly_chart(
            fig3, width="stretch", key=f"constructor_evolution_riders_{selected_category}_{tuple(const['source_group_id'])}",
            on_select="rerun", selection_mode="points",
        )
        render_year_group_sources(
            const, [("points", points_selection), ("wins", wins_selection), ("riders", riders_selection)],
            "constructor", selected_category, "constructor_evolution_source",
        )

    # --- Rider Career Tracker ---
    elif cross == t("cross_rider_career"):
        st.subheader(t("rider_career_tracker"))
        st.caption(t("rider_career_caption"))

        all_riders = premier_q("""
            SELECT r.full_name, COUNT(DISTINCT e.season_year) AS seasons,
                SUM(CASE WHEN s.session_type = 'RAC' AND c.position = 1 THEN 1 ELSE 0 END) AS wins
            FROM classifications c JOIN sessions s ON c.session_id = s.session_id
            JOIN events e ON s.event_id = e.event_id
            JOIN riders r ON c.rider_id = r.rider_id
            WHERE s.session_type IN ('RAC','SPR')
            GROUP BY r.full_name HAVING COUNT(DISTINCT e.season_year) >= 2
            ORDER BY wins DESC
        """)
        if all_riders.empty:
            st.info(t("no_data")); st.stop()

        default_riders = all_riders["full_name"].head(5).tolist()
        st.session_state.setdefault("career_riders", default_riders)
        sel_riders = st.multiselect(t("riders_to_compare"), all_riders["full_name"].tolist(),
                                    key="career_riders")
        if not sel_riders:
            st.info(t("select_rider")); st.stop()

        ph = ",".join("?" * len(sel_riders))
        rd = premier_q(f"""
            SELECT e.season_year, r.full_name AS rider,
                CASE WHEN COUNT(CASE WHEN s.session_type IN ('RAC','SPR') AND c.points IS NULL THEN 1 END)=0
                    THEN SUM(CASE WHEN s.session_type IN ('RAC','SPR') THEN c.points END) END AS pts,
                COUNT(CASE WHEN s.session_type = 'RAC' AND c.position = 1 THEN 1 END) AS wins,
                COUNT(CASE WHEN s.session_type = 'RAC' AND c.position <= 3 THEN 1 END) AS podiums,
                COUNT(CASE WHEN s.session_type = 'RAC' THEN 1 END) AS races,
                COUNT(CASE WHEN s.session_type = 'SPR' THEN 1 END) AS sprints,
                COUNT(CASE WHEN s.session_type = 'Q' AND s.session_number = 2 AND c.position = 1
                    AND e.season_year >= {QUALIFYING_START.get(selected_category, 3001)} THEN 1 END) AS poles,
                COUNT(CASE WHEN s.session_type = 'Q' AND s.session_number = 2
                    AND e.season_year >= {QUALIFYING_START.get(selected_category, 3001)} THEN 1 END) AS qualifying_entries,
                COUNT(*) AS source_count,
                COUNT(CASE WHEN s.session_type IN ('RAC','SPR') THEN c.points END) AS point_count
            FROM classifications c JOIN sessions s ON c.session_id = s.session_id
            JOIN events e ON s.event_id = e.event_id
            JOIN riders r ON c.rider_id = r.rider_id
            WHERE r.full_name IN ({ph}) AND s.session_type IN ('RAC','SPR','Q')
            GROUP BY e.season_year, r.full_name
            ORDER BY e.season_year
        """, sel_riders)

        if rd.empty:
            st.info(t("no_data")); st.stop()

        rd["Year"] = rd["season_year"].astype(str)
        rd["rider_season_group_id"] = [
            "career-season:" + json.dumps([int(row.season_year), row.rider])
            for row in rd.itertuples(index=False)
        ]
        rd["pts"] = pd.to_numeric(rd["pts"])
        rd["poles"] = rd["poles"].where(rd["qualifying_entries"].gt(0))
        rd["max_pts"] = nominal_maximum(rd["season_year"], rd["races"], rd["sprints"])
        rd["pts_pct"] = points_efficiency(rd["pts"], rd["max_pts"])
        st.caption(t("recorded_efficiency_method"))
        rd["win_pct"] = (rd["wins"] / rd["races"].replace(0, 1) * 100).round(1)

        metric = st.selectbox(t("metric_label"), [
            t("points"), t("points_pct"), t("wins"), t("ranking_win_rate"), t("podiums"), t("poles")
        ], key="career_metric")

        metric_map = {t("points"): "pts", t("points_pct"): "pts_pct", t("wins"): "wins",
                      t("ranking_win_rate"): "win_pct", t("podiums"): "podiums", t("poles"): "poles"}
        col = metric_map[metric]

        fig = px.line(rd, x="Year", y=col, color="rider", markers=True,
                      title=t("metric_per_season", metric=metric),
                      labels={col: metric}, custom_data=["rider_season_group_id"])
        fig.update_layout(height=450, hovermode="x unified")
        annual_selection = st.plotly_chart(
            fig, width="stretch", key=f"career_annual_{selected_category}_{col}",
            on_select="rerun", selection_mode="points")

        # Cumulative career metrics
        st.subheader(t("cumulative_career_comparison"))
        for r_name in sel_riders:
            rd_r = rd[rd["rider"] == r_name].sort_values("season_year")
            rd.loc[rd["rider"] == r_name, "cum_wins"] = rd_r["wins"].cumsum().values
            rd.loc[rd["rider"] == r_name, "cum_pts"] = rd_r["pts"].cumsum(skipna=False).values
            rd.loc[rd["rider"] == r_name, "cum_podiums"] = rd_r["podiums"].cumsum().values

        cum_metric = st.selectbox(t("cumulative_metric_label"), [t("wins"), t("points"), t("podiums")], key="cum_m")
        cum_col = {t("wins"): "cum_wins", t("points"): "cum_pts", t("podiums"): "cum_podiums"}[cum_metric]

        fig2 = px.line(rd, x="Year", y=cum_col, color="rider", markers=True,
                       title=t("cumulative_title", metric=cum_metric),
                       labels={cum_col: t("total_metric", metric=cum_metric)},
                       custom_data=["rider_season_group_id"])
        fig2.update_layout(height=420, hovermode="x unified")
        cumulative_selection = st.plotly_chart(
            fig2, width="stretch", key=f"career_cumulative_{selected_category}_{cum_col}",
            on_select="rerun", selection_mode="points")
        groups = {row["rider_season_group_id"]: row for _, row in rd.iterrows()}
        source_scope = (selected_category, tuple(sel_riders), tuple(groups))
        if st.session_state.get("_career_source_scope") != source_scope:
            st.session_state["career_source_group"] = None
            st.session_state["_career_source_scope"] = source_scope
            st.session_state["_career_source_chart"] = {}
        chart_state = dict(st.session_state.get("_career_source_chart", {}))
        try:
            for mode, selection, column in (
                ("annual", annual_selection, col), ("cumulative", cumulative_selection, cum_col),
            ):
                selected = selected_chart_group(selection["selection"]["points"], list(groups))
                marker = (selected, column)
                if selected is None:
                    chart_state.pop(mode, None)
                elif chart_state.get(mode) != marker:
                    st.session_state["career_source_group"] = selected
                    st.session_state["career_source_mode"] = mode
                    chart_state[mode] = marker
        except ValueError as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
        st.session_state["_career_source_chart"] = chart_state
        if st.session_state.get("career_source_group") not in groups:
            st.session_state["career_source_group"] = None
        chosen = st.selectbox(
            t("top_source_group"), list(groups), index=None, key="career_source_group",
            format_func=lambda value: f"{int(groups[value]['season_year'])} · {groups[value]['rider']}",
        )
        if chosen is not None:
            mode = st.selectbox(
                t("career_source_mode"), ["annual", "cumulative"], key="career_source_mode",
                format_func=lambda value: t(f"career_source_{value}"),
            )
            record_mode = st.selectbox(
                t("career_source_records"), ["metric", "membership"], key="career_source_records",
                format_func=lambda value: t(f"career_records_{value}"),
            )
            parents = rd[rd["rider_season_group_id"].eq(chosen)]
            source_column = col
            if mode == "cumulative":
                parents = rd[rd["rider"].eq(groups[chosen]["rider"]) &
                             rd["season_year"].le(groups[chosen]["season_year"])].sort_values("season_year")
                source_column = {"cum_pts": "pts", "cum_wins": "wins", "cum_podiums": "podiums"}[cum_col]
            source_parts = []
            identities = set()
            try:
                for group_id in parents["rider_season_group_id"]:
                    parent = parents[parents["rider_season_group_id"].eq(group_id)]
                    raw = load_efficiency_source_rows(
                        parent, int(groups[group_id]["season_year"]), selected_category, include_qualifying=True)
                    evidence = career_efficiency_evidence(raw, parent)
                    identities.update(evidence["name_group_rider_ids"])
                    race = raw["session_type"].eq("RAC")
                    wins = race & raw["position"].eq(1)
                    podiums = race & raw["position"].le(3)
                    qualifying = (raw["session_type"].eq("Q") & raw["session_number"].eq(2) &
                                  raw["season_year"].ge(QUALIFYING_START.get(selected_category, 3001)))
                    poles = qualifying & raw["position"].eq(1)
                    group = groups[group_id]
                    if (int(wins.sum()) != group["wins"] or int(podiums.sum()) != group["podiums"] or
                            int(qualifying.sum()) != group["qualifying_entries"]):
                        raise ValueError("Source result/qualifying counts do not match the selected SQL group")
                    expected_poles = int(poles.sum()) if qualifying.any() else np.nan
                    for actual, expected in (
                        (group["poles"], expected_poles), (group["pts_pct"], evidence["efficiency_pct"]),
                    ):
                        if not ((pd.isna(actual) and pd.isna(expected)) or
                                (pd.notna(actual) and pd.notna(expected) and math.isclose(actual, expected))):
                            raise ValueError("Source calculation does not match the selected SQL group")
                    if source_column in ("pts", "pts_pct"):
                        inputs = evidence["classification_inputs"]
                    elif source_column == "win_pct":
                        inputs = raw[race]
                    elif source_column == "poles":
                        inputs = raw[qualifying]
                    else:
                        inputs = raw[wins if source_column == "wins" else podiums]
                    if record_mode == "membership":
                        raw = raw.copy()
                        raw["metric_input"] = raw.index.isin(inputs.index)
                    source_parts.append(raw if record_mode == "membership" else inputs)
                if mode == "cumulative":
                    expected = parents[source_column].cumsum(skipna=source_column != "pts").iloc[-1]
                    actual = groups[chosen][cum_col]
                    if not ((pd.isna(actual) and pd.isna(expected)) or
                            (pd.notna(actual) and pd.notna(expected) and math.isclose(actual, expected))):
                        raise ValueError("Source prefix does not match the displayed cumulative value")
            except (TypeError, ValueError) as error:
                st.error(t("navigation_error", reason=str(error)))
                st.stop()
            records = pd.concat(source_parts, ignore_index=True)
            with st.expander(t("contributing_records"), expanded=True):
                st.caption(t("classic_career_comparison_evidence_method"))
                st.caption(f"{t('source_rider_id')}: {', '.join(sorted(identities))}")
                st.caption(t("contributing_record_count", count=len(records)))
                records = page_source_records(
                    records, "career_source_destination",
                    scope=(source_scope, chosen, mode, record_mode, source_column,
                           tuple(parents["rider_season_group_id"])))
                render_dataframe(records, hide_index=True, width="stretch")
                if not records.empty:
                    render_session_actions(records, "career_source_destination")

    # --- Qualifying vs Race ---
    elif cross == t("cross_qualifying_race"):
        st.subheader(t("qualifying_vs_race"))
        st.caption(t("qualifying_proxy_method"))
        qvr = load_qualifying_proxy(selected_category)
        qvr = qvr[qvr["session_type"].eq("RAC")].copy()

        if qvr.empty:
            st.info(t("qualifying_proxy_unavailable")); st.stop()
        st.caption(t("classified_gain_method"))

        qvr["Year"] = qvr["season_year"].astype(str)
        qvr["positions_gained"] = qvr["grid_pos"] - qvr["finish_pos"]  # positive = gained

        # Average positions gained per rider across all races
        avg_gain = qvr.groupby("rider").agg(
            avg_gained=("positions_gained", "mean"),
            races=("session_id", "nunique"),
            classified=("finish_pos", "count"),
        ).reset_index()
        avg_gain = avg_gain[avg_gain["classified"] >= 5]
        if avg_gain.empty:
            st.info(t("no_data")); st.stop()
        avg_gain["avg_gained"] = avg_gain["avg_gained"].round(2)

        # Best gainers
        gainers = avg_gain.sort_values("avg_gained", ascending=False).head(15)
        gainers["_source_group"] = [json.dumps(["rider", rider]) for rider in gainers["rider"]]
        fig = px.bar(gainers, x="rider", y="avg_gained", text="avg_gained",
                     custom_data=["_source_group"],
                     title=t("best_race_starters_title"),
                     color="avg_gained", color_continuous_scale="RdYlGn",
                     labels={"avg_gained": t("avg_positions_gained"), "rider": ""})
        fig.update_layout(height=450, xaxis_tickangle=-45, coloraxis_showscale=False,
                          yaxis=dict(range=[min(0, gainers["avg_gained"].min() - 0.5),
                                            gainers["avg_gained"].max() * 1.2]))
        fig.update_traces(textposition="outside")
        source_scope = (selected_category, tuple(avg_gain["rider"]), tuple(qvr["Year"].unique()))
        if st.session_state.get("_gain_source_scope") != source_scope:
            st.session_state.update(gain_source_group=None, _gain_source_scope=source_scope, _gain_source_chart={})
        gain_selection = st.plotly_chart(
            fig, width="stretch", key=f"cross_gain_riders_{source_scope}",
            on_select="rerun", selection_mode="points",
        )

        # Trend: avg positions gained per year (top riders)
        st.subheader(t("positions_gained_trend"))
        top_riders = avg_gain.nlargest(8, "avg_gained")["rider"].tolist()
        yr_gain = qvr[qvr["rider"].isin(top_riders)].groupby(["Year", "rider"])["positions_gained"].mean().round(2).reset_index()
        yr_gain["_source_group"] = [json.dumps(["year", row.Year, row.rider]) for row in yr_gain.itertuples()]
        fig2 = px.line(yr_gain, x="Year", y="positions_gained", color="rider", markers=True,
                       custom_data=["_source_group"],
                       title=t("avg_gained_per_season_title"),
                       labels={"positions_gained": t("avg_gained_label")})
        fig2.update_layout(height=420, hovermode="x unified")
        year_selection = st.plotly_chart(
            fig2, width="stretch", key=f"cross_gain_years_{source_scope}",
            on_select="rerun", selection_mode="points",
        )

        # Scatter: grid pos vs finish pos for all data
        st.subheader(t("grid_vs_finish"))
        fig3 = px.density_heatmap(qvr, x="grid_pos", y="finish_pos",
                                   title=t("grid_vs_finish_density_title"),
                                   labels={"grid_pos": t("grid_position"), "finish_pos": t("finish_position")},
                                   nbinsx=22, nbinsy=22, color_continuous_scale="YlOrRd")
        fig3.update_layout(height=500,
                           yaxis=dict(autorange="reversed"),
                           xaxis=dict(dtick=1), yaxis_dtick=1)
        st.plotly_chart(fig3, width="stretch")
        groups = {"all": ("all", None, None)}
        labels = {"all": t("gain_source_all")}
        for row in avg_gain.itertuples():
            group = json.dumps(["rider", row.rider])
            groups[group] = ("rider", None, row.rider)
            labels[group] = row.rider
        for row in yr_gain.itertuples():
            group = json.dumps(["year", row.Year, row.rider])
            groups[group] = ("year", row.Year, row.rider)
            labels[group] = f"{row.Year} · {row.rider}"
        chart_state = st.session_state.setdefault("_gain_source_chart", {})
        for channel, selection in (("riders", gain_selection), ("years", year_selection)):
            try:
                chosen = selected_chart_group(selection["selection"]["points"], groups)
            except ValueError as error:
                st.error(t("navigation_error", reason=str(error)))
                st.stop()
            if chosen is None:
                chart_state.pop(channel, None)
            elif chart_state.get(channel) != chosen:
                st.session_state["gain_source_group"] = chosen
                chart_state[channel] = chosen
        if st.session_state.get("gain_source_group") not in groups:
            st.session_state["gain_source_group"] = None
        with st.expander(t("contributing_records"), expanded=True):
            st.caption(t("gain_source_method"))
            chosen = st.selectbox(
                t("metric"), list(groups), index=None, key="gain_source_group", format_func=labels.get,
            )
            if chosen is not None:
                mode, year, rider = groups[chosen]
                records = qvr.copy()
                if mode != "all":
                    records = records[records["rider"].eq(rider)].copy()
                if mode == "year":
                    records = records[records["Year"].eq(year)].copy()
                records["gain_input"] = records["positions_gained"].notna()
                records["density_input"] = records["grid_pos"].notna() & records["finish_pos"].notna()
                records["eligible_rider_input"] = records["rider"].isin(avg_gain["rider"])
                st.caption(t("contributing_record_count", count=len(records)))
                records = page_source_records(
                    records, "gain_source_destination", scope=(source_scope, chosen),
                )
                render_dataframe(records, hide_index=True, width="stretch")
                if not records.empty:
                    render_session_actions(records, "gain_source_destination")

    # --- DNF & Safety Trends ---
    elif cross == t("cross_dnf_safety"):
        st.subheader(t("dnf_safety_trends"))
        st.caption(t("dnf_safety_caption"))

        dnf = premier_q("""
            SELECT e.season_year, cl.status, COUNT(*) AS cnt
            FROM classifications cl
            JOIN sessions s ON cl.session_id = s.session_id
            JOIN events e ON s.event_id = e.event_id
            WHERE s.session_type = 'RAC'
            GROUP BY e.season_year, cl.status
        """)
        if dnf.empty:
            st.info(t("no_data")); st.stop()

        STATUS_MAP = {"INSTND": "Finished", "OUTSTND": "DNF",
                      "NOTFINISHFIRST": "DNF Lap 1", "NOTSTARTED": "DNS"}
        dnf["outcome"] = dnf["status"].map(STATUS_MAP).fillna("Other")
        dnf["Year"] = dnf["season_year"].astype(str)

        # Totals per year
        yr_totals = dnf.groupby(["Year", "outcome"])["cnt"].sum().reset_index()
        yr_sum = yr_totals.groupby("Year")["cnt"].sum().reset_index().rename(columns={"cnt": "total"})

        # DNF rate per year
        dnf_rate = yr_totals[yr_totals["outcome"] != "Finished"].groupby("Year")["cnt"].sum().reset_index()
        dnf_rate = dnf_rate.merge(yr_sum, on="Year")
        dnf_rate["dnf_pct"] = (dnf_rate["cnt"] / dnf_rate["total"] * 100).round(1)

        fig = go.Figure()
        fig.add_trace(go.Bar(x=dnf_rate["Year"], y=dnf_rate["dnf_pct"],
                             customdata=[[value] for value in dnf_rate["Year"]],
                             name="DNF Rate %", marker_color="#e74c3c",
                             text=dnf_rate["dnf_pct"].astype(str) + "%", textposition="outside"))
        fig.update_layout(height=400, title=t("dnf_rate_title"),
                          yaxis_title=t("dnf_rate_yaxis"))
        source_scope = (selected_category, tuple(dnf["Year"].unique()))
        if st.session_state.get("_dnf_source_scope") != source_scope:
            st.session_state.update(dnf_source_year=None, dnf_source_outcome=None,
                                    _dnf_source_scope=source_scope, _dnf_source_chart={})
        rate_selection = st.plotly_chart(
            fig, width="stretch", key=f"cross_dnf_rate_{source_scope}", on_select="rerun", selection_mode="points",
        )

        # Avg DNFs per race
        races_per_yr = premier_q("""
            SELECT e.season_year, COUNT(DISTINCT s.session_id) AS n_races
            FROM sessions s JOIN events e ON s.event_id = e.event_id
            WHERE s.session_type = 'RAC' GROUP BY e.season_year
        """)
        dnf_counts = yr_totals[yr_totals["outcome"].isin(["DNF", "DNF Lap 1"])].groupby("Year")["cnt"].sum().reset_index()
        dnf_counts["Year_int"] = dnf_counts["Year"].astype(int)
        races_per_yr["Year"] = races_per_yr["season_year"].astype(str)
        avg_dnf = dnf_counts.merge(races_per_yr, on="Year")
        avg_dnf["avg_dnf_per_race"] = (avg_dnf["cnt"] / avg_dnf["n_races"]).round(2)

        fig2 = px.line(avg_dnf, x="Year", y="avg_dnf_per_race", markers=True,
                       custom_data=["Year"],
                       title=t("avg_dnf_per_race_title"),
                       labels={"avg_dnf_per_race": t("avg_dnf_per_race_label")})
        fig2.update_layout(height=350)
        average_selection = st.plotly_chart(
            fig2, width="stretch", key=f"cross_dnf_average_{source_scope}", on_select="rerun", selection_mode="points",
        )

        # Breakdown stacked bar
        yr_totals["source_group"] = [
            json.dumps([row.Year, row.outcome]) for row in yr_totals.itertuples()
        ]
        fig3 = px.bar(yr_totals, x="Year", y="cnt", color="outcome", barmode="stack",
                      custom_data=["source_group"],
                      title=t("race_outcomes_per_season"),
                      labels={"cnt": t("riders")},
                      color_discrete_map={"Finished": "#2ecc71", "DNF": "#e74c3c",
                                          "DNF Lap 1": "#e67e22", "DNS": "#95a5a6"})
        fig3.update_layout(height=420)
        breakdown_selection = st.plotly_chart(
            fig3, width="stretch", key=f"cross_dnf_breakdown_{source_scope}", on_select="rerun", selection_mode="points",
        )
        chart_state = st.session_state.setdefault("_dnf_source_chart", {})
        for channel, selection, years in (
            ("rate", rate_selection, dnf_rate["Year"].tolist()),
            ("average", average_selection, avg_dnf["Year"].tolist()),
        ):
            try:
                chosen = selected_chart_group(selection["selection"]["points"], years)
            except ValueError as error:
                st.error(t("navigation_error", reason=str(error)))
                st.stop()
            if chosen is None:
                chart_state.pop(channel, None)
            elif chart_state.get(channel) != chosen:
                st.session_state["dnf_source_year"] = int(chosen)
                st.session_state["dnf_source_outcome"] = None
                chart_state[channel] = chosen
        groups = {row.source_group: (int(row.Year), row.outcome) for row in yr_totals.itertuples()}
        try:
            chosen = selected_chart_group(breakdown_selection["selection"]["points"], groups)
        except ValueError as error:
            st.error(t("navigation_error", reason=str(error)))
            st.stop()
        if chosen is None:
            chart_state.pop("breakdown", None)
        elif chart_state.get("breakdown") != chosen:
            st.session_state["dnf_source_year"], st.session_state["dnf_source_outcome"] = groups[chosen]
            chart_state["breakdown"] = chosen
        source_years = sorted(set(dnf["season_year"]) | set(races_per_yr["season_year"]))
        if st.session_state.get("dnf_source_year") not in source_years:
            st.session_state["dnf_source_year"] = None
        source_year = st.selectbox(t("season"), source_years, index=None, key="dnf_source_year")
        outcomes = [None, *STATUS_MAP.values(), "Other"]
        source_outcome = st.selectbox(
            t("outcome"), outcomes, key="dnf_source_outcome",
            format_func=lambda value: t("rel_source_all") if value is None else value,
        )
        if source_year is not None:
            raw, sessions = load_dnf_source_rows(source_year, selected_category)
            session_counts = races_per_yr.loc[races_per_yr["season_year"].eq(source_year), "n_races"]
            expected_sessions = int(session_counts.iloc[0]) if not session_counts.empty else 0
            try:
                evidence = dnf_source_evidence(raw, sessions, dnf, expected_sessions, year=source_year)
            except (TypeError, ValueError) as error:
                st.error(t("navigation_error", reason=str(error)))
                st.stop()
            st.caption(t("cross_dnf_source_counts", non_finished=evidence["non_finished_count"],
                         classified=evidence["classification_count"], retirement=evidence["retirement_count"],
                         sessions=evidence["session_count"]))
            with st.expander(t("contributing_records"), expanded=True):
                st.caption(t("cross_dnf_source_method"))
                records = evidence["classifications"].copy()
                records["outcome_input"] = True if source_outcome is None else records["outcome"].eq(source_outcome)
                if source_outcome is not None:
                    st.caption(t("cross_dnf_outcome_count", count=int(records["outcome_input"].sum())))
                records = page_source_records(
                    records, "dnf_source_destination", scope=(source_scope, source_year, source_outcome),
                )
                render_dataframe(records, hide_index=True, width="stretch")
                if not records.empty:
                    render_session_actions(records, "dnf_source_destination")
            with st.expander(t("cross_dnf_session_inputs"), expanded=True):
                sessions = page_source_records(
                    evidence["sessions"], "dnf_source_session", scope=(source_scope, source_year),
                    identity_columns=("session_id",),
                )
                render_dataframe(sessions, hide_index=True, width="stretch")
                choices = {row.session_id: row for row in sessions.itertuples()}
                if st.session_state.get("dnf_source_session") not in choices:
                    st.session_state["dnf_source_session"] = None
                render_source_row_lookup(choices, "dnf_source_session")
                chosen = st.selectbox(t("session"), list(choices), index=None, key="dnf_source_session")
                if chosen is not None:
                    record = sessions[sessions["session_id"].eq(chosen)].iloc[0]
                    render_session_record(record, "dnf_source_session_record")

    # --- Pole Position Stats ---
    elif cross == t("cross_pole_stats"):
        st.subheader(t("pole_position_trends"))
        st.caption(t("pole_caption"))

        poles = premier_q(f"""
            SELECT e.season_year, r.full_name AS rider, COALESCE(c.constructor_name, t.constructor) AS constructor,
                COUNT(*) AS poles
            FROM classifications c
            JOIN sessions s ON c.session_id = s.session_id
            JOIN events e ON s.event_id = e.event_id
            JOIN riders r ON c.rider_id = r.rider_id
            LEFT JOIN teams t ON c.team_id = t.team_id AND t.season_year = e.season_year
            WHERE s.session_type = 'Q' AND c.position = 1
                AND s.session_number = 2 AND e.season_year >= {QUALIFYING_START.get(selected_category, 3001)}
            GROUP BY e.season_year, r.full_name, COALESCE(c.constructor_name, t.constructor)
        """)
        if poles.empty:
            st.info(t("no_qualifying_data")); st.stop()

        poles["Year"] = poles["season_year"].astype(str)
        poles["pole_group_id"] = [
            json.dumps([int(row.season_year), None if pd.isna(row.rider) else row.rider,
                        None if pd.isna(row.constructor) else row.constructor])
            for row in poles.itertuples()
        ]
        source_scope = (selected_category, tuple(poles["pole_group_id"]))
        if st.session_state.get("_pole_source_scope") != source_scope:
            st.session_state.update(pole_source_group=None, _pole_source_scope=source_scope, _pole_source_chart={})

        # Poles per rider per year (top riders)
        career_poles = poles.groupby("rider")["poles"].sum().nlargest(8).index.tolist()
        top_poles = poles[poles["rider"].isin(career_poles)]

        fig = px.line(top_poles, x="Year", y="poles", color="rider", markers=True,
                      custom_data=["pole_group_id"],
                      title=t("poles_per_season_title"),
                      labels={"poles": t("poles")})
        fig.update_layout(height=420, hovermode="x unified")
        rider_selection = st.plotly_chart(
            fig, width="stretch", key=f"cross_pole_riders_{source_scope}",
            on_select="rerun", selection_mode="points",
        )

        # Poles by constructor
        const_poles = poles.groupby(["Year", "constructor"])["poles"].sum().reset_index()
        const_poles["_source_group"] = [
            "constructor:" + json.dumps([row.Year, row.constructor]) for row in const_poles.itertuples()
        ]
        fig2 = px.bar(const_poles, x="Year", y="poles", color="constructor", barmode="stack",
                      custom_data=["_source_group"],
                      title=t("poles_by_constructor_title"),
                      labels={"poles": t("poles")})
        fig2.update_layout(height=400)
        constructor_selection = st.plotly_chart(
            fig2, width="stretch", key=f"cross_pole_constructors_{source_scope}",
            on_select="rerun", selection_mode="points",
        )

        # Career pole table
        st.subheader(t("alltime_poles"))
        poles = with_season_category(poles, "season_year", selected_category)
        all_poles = poles.groupby(["rider", t("category")])["poles"].sum().sort_values(ascending=False).reset_index()
        all_poles.columns = ["Rider", t("category"), "Poles"]
        render_dataframe(all_poles.head(15), width="stretch", hide_index=True)
        groups = {"all": poles}
        labels = {"all": t("pole_source_all")}
        for row in poles.itertuples():
            groups[row.pole_group_id] = poles[poles["pole_group_id"].eq(row.pole_group_id)]
            labels[row.pole_group_id] = f"{row.season_year} · {row.rider} · {row.constructor}"
        for row in const_poles.itertuples():
            group = "constructor:" + json.dumps([row.Year, row.constructor])
            groups[group] = poles[poles["Year"].eq(row.Year) & poles["constructor"].eq(row.constructor)]
            labels[group] = f"{row.Year} · {row.constructor}"
        chart_state = st.session_state.setdefault("_pole_source_chart", {})
        for channel, selection in (("riders", rider_selection), ("constructors", constructor_selection)):
            try:
                chosen = selected_chart_group(selection["selection"]["points"], groups)
            except ValueError as error:
                st.error(t("navigation_error", reason=str(error)))
                st.stop()
            if chosen is None:
                chart_state.pop(channel, None)
            elif chart_state.get(channel) != chosen:
                st.session_state["pole_source_group"] = chosen
                chart_state[channel] = chosen
        if st.session_state.get("pole_source_group") not in groups:
            st.session_state["pole_source_group"] = None
        with st.expander(t("contributing_records"), expanded=True):
            st.caption(t("pole_source_method"))
            chosen = st.selectbox(t("metric"), list(groups), index=None, key="pole_source_group", format_func=labels.get)
            if chosen is not None:
                parents = groups[chosen]
                records = load_pole_source_rows(parents, selected_category)
                counts = records.groupby("pole_group_id").size()
                expected = parents.set_index("pole_group_id")["poles"]
                if set(counts.index) != set(expected.index) or not counts.reindex(expected.index).eq(expected).all():
                    st.error(t("navigation_error", reason="Pole source rows do not match the original SQL group counts"))
                    st.stop()
                st.caption(t("contributing_record_count", count=len(records)))
                records = page_source_records(records, "pole_source_destination", scope=(source_scope, chosen))
                render_dataframe(records, hide_index=True, width="stretch")
                if not records.empty:
                    render_session_actions(records, "pole_source_destination")

    # --- Race Competitiveness ---
    elif cross == t("cross_race_competitiveness"):
        st.subheader(t("race_competitiveness"))
        st.caption(t("race_competitiveness_caption"))

        comp = premier_q("""
            SELECT e.season_year, e.short_name, r.full_name AS rider,
                c.position, c.gap_first, e.event_id, s.session_id, c.rider_id, s.category,
                s.session_type, s.session_label, s.status AS session_status, c.status, c.points,
                c.source_kind, e.circuit_name, e.circuit_place
            FROM classifications c
            JOIN sessions s ON c.session_id = s.session_id
            JOIN events e ON s.event_id = e.event_id
            JOIN riders r ON c.rider_id = r.rider_id
            WHERE s.session_type = 'RAC' AND c.position <= 5
        """)
        if comp.empty:
            st.info(t("no_data")); st.stop()

        # Parse gap_first to float
        comp["gap_sec"] = comp["gap_first"].apply(lap_to_sec)

        rows = []
        for yr, grp in comp.groupby("season_year"):
            winners = grp[grp["position"] == 1]["rider"].nunique()
            gap_2nd = grp[grp["position"] == 2]["gap_sec"].dropna().mean()
            gap_3rd = grp[grp["position"] == 3]["gap_sec"].dropna().mean()
            gap_5th = grp[grp["position"] == 5]["gap_sec"].dropna().mean()
            races = grp[grp["position"] == 1].shape[0]
            rows.append({
                "Year": str(int(yr)), "Races": races,
                "Different Winners": winners,
                "Avg Gap to P2 (s)": round(gap_2nd, 2) if gap_2nd else None,
                "Avg Gap to P3 (s)": round(gap_3rd, 2) if gap_3rd else None,
                "Avg Gap to P5 (s)": round(gap_5th, 2) if gap_5th else None,
            })
        cdf = pd.DataFrame(rows)
        source_scope = (selected_category, tuple(cdf["Year"]))
        if st.session_state.get("_competitiveness_source_scope") != source_scope:
            st.session_state.update(
                competitiveness_source_year=None, competitiveness_source_metric="winners",
                _competitiveness_source_scope=source_scope, _competitiveness_source_chart={},
            )
        cdf["_source_group"] = [json.dumps([year, "winners"]) for year in cdf["Year"]]

        # Different winners per season
        fig = px.bar(cdf, x="Year", y="Different Winners", text="Different Winners",
                     custom_data=["_source_group"],
                     title=t("different_winners_per_season"),
                     color="Different Winners", color_continuous_scale="Viridis")
        fig.update_layout(height=380, coloraxis_showscale=False)
        fig.update_traces(textposition="outside")
        winner_selection = st.plotly_chart(
            fig, width="stretch", key=f"cross_competitiveness_winners_{source_scope}",
            on_select="rerun", selection_mode="points",
        )

        # Average gaps trend
        gap_melt = cdf.melt(id_vars="Year",
                            value_vars=["Avg Gap to P2 (s)", "Avg Gap to P3 (s)", "Avg Gap to P5 (s)"],
                            var_name="Gap to", value_name="Seconds")
        gap_metrics = {
            "Avg Gap to P2 (s)": "gap_p2", "Avg Gap to P3 (s)": "gap_p3", "Avg Gap to P5 (s)": "gap_p5",
        }
        gap_melt["_source_group"] = [
            json.dumps([row.Year, gap_metrics[row["Gap to"]]]) for _, row in gap_melt.iterrows()
        ]
        fig2 = px.line(gap_melt, x="Year", y="Seconds", color="Gap to", markers=True,
                       custom_data=["_source_group"],
                       title=t("avg_winner_gap_title"),
                       labels={"Seconds": t("avg_gap_s")})
        fig2.update_layout(height=400, hovermode="x unified")
        gap_selection = st.plotly_chart(
            fig2, width="stretch", key=f"cross_competitiveness_gaps_{source_scope}",
            on_select="rerun", selection_mode="points",
        )

        render_dataframe(with_season_category(cdf.drop(columns="_source_group"), "Year", selected_category),
                     width="stretch", hide_index=True)
        chart_choices = {
            json.dumps([year, metric]): (int(year), metric)
            for year in cdf["Year"] for metric in ("winners", *gap_metrics.values())
        }
        chart_state = st.session_state.setdefault("_competitiveness_source_chart", {})
        for channel, selection in (("winners", winner_selection), ("gaps", gap_selection)):
            try:
                chosen = selected_chart_group(selection["selection"]["points"], chart_choices)
            except ValueError as error:
                st.error(t("navigation_error", reason=str(error)))
                st.stop()
            if chosen is None:
                chart_state.pop(channel, None)
            elif chart_state.get(channel) != chosen:
                st.session_state["competitiveness_source_year"], st.session_state["competitiveness_source_metric"] = chart_choices[chosen]
                chart_state[channel] = chosen
        with st.expander(t("contributing_records"), expanded=True):
            st.caption(t("competitiveness_source_method"))
            source_years = sorted(comp["season_year"].unique())
            if st.session_state.get("competitiveness_source_year") not in source_years:
                st.session_state["competitiveness_source_year"] = None
            source_year = st.selectbox(
                t("season"), source_years, index=None, key="competitiveness_source_year",
            )
            metrics = {"winners": t("different_winners_per_season"), **{
                value: label for label, value in gap_metrics.items()
            }}
            source_metric = st.selectbox(
                t("metric"), list(metrics), key="competitiveness_source_metric", format_func=metrics.get,
            )
            if source_year is not None:
                records = comp[comp["season_year"].eq(source_year)].copy()
                records["winner_input"] = records["position"].eq(1)
                for position in (2, 3, 5):
                    records[f"gap_p{position}_input"] = records["position"].eq(position) & records["gap_sec"].notna()
                records["metric_input"] = records[
                    "winner_input" if source_metric == "winners" else f"{source_metric}_input"
                ]
                st.caption(t("contributing_record_count", count=len(records)))
                records = page_source_records(
                    records, "competitiveness_source_destination", scope=(source_scope, source_year, source_metric),
                )
                render_dataframe(records, hide_index=True, width="stretch")
                if not records.empty:
                    render_session_actions(records, "competitiveness_source_destination")

    # --- Season Dominance Index ---
    elif cross == t("cross_season_dominance"):
        st.subheader(t("season_dominance_index"))
        st.caption(t("season_dominance_caption"))

        champ = premier_q("""
            SELECT e.season_year, r.full_name AS rider,
                SUM(c.points) AS pts,
                COUNT(CASE WHEN c.position = 1 THEN 1 END) AS wins,
                COUNT(CASE WHEN c.position <= 3 THEN 1 END) AS podiums,
                COUNT(*) AS races
            FROM classifications c
            JOIN sessions s ON c.session_id = s.session_id
            JOIN events e ON s.event_id = e.event_id
            JOIN riders r ON c.rider_id = r.rider_id
            WHERE s.session_type = 'RAC' AND e.season_year>=1990
            GROUP BY e.season_year, r.full_name
            HAVING COUNT(c.points)=COUNT(*)
        """)
        if champ.empty:
            st.info(t("no_data")); st.stop()

        rows = []
        dominance_sources = {}
        for yr, grp in champ.groupby("season_year"):
            official = load_official_standings(int(yr), selected_category)
            if final_points_need_verification(official):
                st.caption(f"{t('season')} {int(yr)}")
                show_official_standings(official, int(yr))
                continue
            if not official.empty and official["is_final"].all():
                top2 = official.head(2).rename(columns={"points": "pts"}).merge(
                    grp.drop(columns=["pts"]), on="rider", how="left"
                )
            else:
                continue
            if len(top2) < 2:
                continue
            p1, p2 = top2.iloc[0], top2.iloc[1]
            dominance_sources[int(yr)] = {
                "standings": official.head(2).assign(season_year=int(yr)),
                "champion": p1["rider"],
            }
            rows.append({
                "Year": str(int(yr)),
                "Champion": p1["rider"],
                "Points": p1["pts"],
                "Runner-up": p2["rider"],
                "Runner-up Pts": p2["pts"],
                "Margin": p1["pts"] - p2["pts"],
                "Wins": p1["wins"],
                "Win Rate %": round(p1["wins"] / p1["races"] * 100, 1) if p1["races"] > 0 else np.nan,
                "Podium Rate %": round(p1["podiums"] / p1["races"] * 100, 1) if p1["races"] > 0 else np.nan,
                "Races": p1["races"],
            })
        dom = pd.DataFrame(rows)

        if dom.empty:
            st.info(t("no_data")); st.stop()

        # Margin over runner-up
        dom["_standing_source"] = [json.dumps([int(year), "standings"]) for year in dom["Year"]]
        dom["_rate_source"] = [json.dumps([int(year), "rates"]) for year in dom["Year"]]
        fig = px.bar(dom, x="Year", y="Margin", text="Champion",
                     custom_data=["_standing_source"],
                     title=t("champion_margin_title"),
                     color="Margin", color_continuous_scale="RdYlGn")
        fig.update_layout(height=420, coloraxis_showscale=False)
        fig.update_traces(textposition="outside", textfont_size=10)
        margin_selection = st.plotly_chart(
            fig, width="stretch", key=f"dominance_margin_{selected_category}_{tuple(dom['Year'])}",
            on_select="rerun", selection_mode="points",
        )

        # Win rate + podium rate
        fig2 = go.Figure()
        fig2.add_trace(go.Bar(x=dom["Year"], y=dom["Win Rate %"], name=t("ranking_win_rate"),
                              customdata=dom[["_rate_source"]].values,
                              marker_color="#FFD700", text=dom["Win Rate %"].astype(str) + "%",
                              textposition="outside"))
        fig2.add_trace(go.Bar(x=dom["Year"], y=dom["Podium Rate %"], name=t("ranking_podium_rate"),
                              customdata=dom[["_rate_source"]].values,
                              marker_color="#C0C0C0", text=dom["Podium Rate %"].astype(str) + "%",
                              textposition="outside"))
        fig2.update_layout(height=420, title=t("champion_rates_title"),
                           barmode="group", yaxis_title="%")
        rate_selection = st.plotly_chart(
            fig2, width="stretch", key=f"dominance_rates_{selected_category}_{tuple(dom['Year'])}",
            on_select="rerun", selection_mode="points",
        )

        render_dataframe(with_season_category(dom.drop(columns=["_standing_source", "_rate_source"]),
                                        "Year", selected_category), width="stretch", hide_index=True)
        render_dominance_sources(champ, dominance_sources, selected_category,
                                 [("margin", margin_selection), ("rates", rate_selection)])

    # --- Nationality Trends ---
    elif cross == t("cross_nationality_trends"):
        st.subheader(t("nationality_trends"))
        st.caption(t("nationality_trends_caption"))

        nat = premier_q("""
            SELECT e.season_year, r.nationality AS country,
                COUNT(DISTINCT r.rider_id) AS riders,
                SUM(c.points) AS pts,
                COUNT(CASE WHEN c.position = 1 THEN 1 END) AS wins, COUNT(*) AS source_count
            FROM classifications c
            JOIN sessions s ON c.session_id = s.session_id
            JOIN events e ON s.event_id = e.event_id
            JOIN riders r ON c.rider_id = r.rider_id
            WHERE s.session_type = 'RAC' AND r.nationality IS NOT NULL
            GROUP BY e.season_year, r.nationality
        """)
        if nat.empty:
            st.info(t("no_data")); st.stop()

        nat["Year"] = nat["season_year"].astype(str)
        nat["source_group_id"] = year_group_source_ids(nat, "nationality", "country")
        nat["source_label"] = nat["country"]

        # Points by nationality stacked
        top_nations = nat.groupby("country")["pts"].sum().nlargest(8).index.tolist()
        nat_top = nat[nat["country"].isin(top_nations)]

        fig = px.bar(nat_top, x="Year", y="pts", color="country", barmode="stack",
                     custom_data=["source_group_id"],
                     title=t("race_pts_by_nationality"),
                     labels={"pts": t("points"), "country": t("nationality")})
        fig.update_layout(height=450)
        points_selection = st.plotly_chart(
            fig, width="stretch", key=f"nationality_points_{selected_category}_{tuple(nat['source_group_id'])}",
            on_select="rerun", selection_mode="points",
        )
        channels = [("points", points_selection)]

        # Wins by nationality
        nat_wins = nat_top[nat_top["wins"] > 0]
        if not nat_wins.empty:
            fig2 = px.bar(nat_wins, x="Year", y="wins", color="country", barmode="stack",
                          custom_data=["source_group_id"],
                          title=t("race_wins_by_nationality"),
                          labels={"wins": t("wins")})
            fig2.update_layout(height=400)
            channels.append(("wins", st.plotly_chart(
                fig2, width="stretch", key=f"nationality_wins_{selected_category}_{tuple(nat['source_group_id'])}",
                on_select="rerun", selection_mode="points",
            )))

        # Grid diversity — unique nationalities per season
        diversity = nat.groupby("Year")["country"].nunique().reset_index()
        diversity.columns = ["Year", "Nationalities"]
        diversity["_source_group"] = "year:" + diversity["Year"]
        fig3 = px.line(diversity, x="Year", y="Nationalities", markers=True,
                       custom_data=["_source_group"],
                       title=t("grid_nationality_diversity"),
                       labels={"Nationalities": t("unique_nationalities")})
        fig3.update_layout(height=350)
        channels.append(("diversity", st.plotly_chart(
            fig3, width="stretch", key=f"nationality_diversity_{selected_category}_{tuple(nat['source_group_id'])}",
            on_select="rerun", selection_mode="points",
        )))
        render_year_group_sources(nat, channels, "nationality", selected_category, "nationality_source")

    # --- Circuit Pace Evolution ---
    elif cross == t("cross_circuit_pace"):
        st.subheader(t("circuit_pace_evolution"))
        st.caption(t("circuit_recorded_pace_method"))

        pace = premier_q("""
            SELECT e.season_year, e.date_end, e.circuit_name, e.circuit_place,
                s.session_id, r.full_name AS rider, c.best_lap_time, l.lap_time,
                e.event_id, e.short_name, s.category, s.session_type, s.session_label,
                s.status AS session_status, c.rider_id, c.position, c.points, c.status, c.source_kind,
                l.lap_number, l.t1, l.t2, l.t3, l.t4, l.speed_kmh, l.is_pit, l.front_tyre, l.rear_tyre
            FROM classifications c JOIN sessions s ON c.session_id = s.session_id
            JOIN events e ON s.event_id = e.event_id
            JOIN riders r ON c.rider_id = r.rider_id
            LEFT JOIN laps l ON l.session_id=s.session_id AND l.rider_id=c.rider_id AND l.is_pit=0
            WHERE s.session_type = 'RAC' AND c.position = 1""")
        if not pace.empty:
            raw_pace = pace.copy()
            pace["sec"] = pd.concat([
                pd.to_numeric(pace["best_lap_time"].apply(lap_to_sec)),
                pd.to_numeric(pace["lap_time"].apply(lap_to_sec)),
            ], axis=1).min(axis=1)
            pace = pace[
                pace["sec"].gt(0) & np.isfinite(pace["sec"]) & pace["circuit_name"].notna()
            ].copy()
        if pace.empty:
            st.info(t("no_lap_data")); st.stop()
        pace["circuit"] = pace.apply(
            lambda row: circuit_key(row["circuit_name"], "" if pd.isna(row["circuit_place"]) else row["circuit_place"]), axis=1
        )
        pace = pace.groupby(
            ["session_id", "season_year", "date_end", "circuit", "circuit_name", "rider"],
            dropna=False, as_index=False,
        )["sec"].min().sort_values(["date_end", "session_id"])
        pace["_source_group"] = [
            json.dumps([row.session_id, int(row.season_year),
                        None if pd.isna(row.date_end) else str(row.date_end), row.circuit,
                        None if pd.isna(row.rider) else row.rider])
            for row in pace.itertuples()
        ]
        circuit_names = pace.drop_duplicates("circuit").set_index("circuit")["circuit_name"].to_dict()
        circuits = sorted(circuit_names, key=lambda key: circuit_names[key])
        sc = st.multiselect(t("circuits_multiselect"), circuits,
                            default=None if "pc" in st.session_state else circuits[:5],
                            format_func=circuit_names.get, key="pc")
        if sc:
            for circuit in sc:
                details = circuit_details(circuit_names[circuit])
                if details is not None and details.get("outline"):
                    with st.expander(circuit_names[circuit], expanded=len(sc) == 1):
                        render_circuit_outline(circuit_names[circuit], key=f"pace_circuit_outline_{circuit}")
            selected_pace = pace[pace["circuit"].isin(sc)].copy()
            selected_pace["circuit"] = selected_pace["circuit"].map(circuit_names)
            fig = px.scatter(selected_pace, x="season_year", y="sec",
                             color="circuit", hover_data=["rider", "date_end"], custom_data=["_source_group"],
                             title=t("winner_best_lap_by_year"),
                             labels={"season_year": t("year"), "sec": t("lap_s"),
                                     "circuit": t("circuit")})
            fig.update_layout(height=500, xaxis_tickformat="d")
            source_scope = (selected_category, tuple(sc), tuple(selected_pace["_source_group"]))
            if st.session_state.get("_cross_pace_source_scope") != source_scope:
                st.session_state.update(cross_pace_source_group=None, _cross_pace_source_scope=source_scope,
                                        _cross_pace_source_chart=None)
            selection = st.plotly_chart(
                fig, width="stretch", key=f"cross_pace_points_{source_scope}",
                on_select="rerun", selection_mode="points",
            )
            groups = {row["_source_group"]: row for _, row in pace[pace["circuit"].isin(sc)].iterrows()}
            try:
                chosen = selected_chart_group(selection["selection"]["points"], groups)
            except ValueError as error:
                st.error(t("navigation_error", reason=str(error)))
                st.stop()
            if chosen is None:
                st.session_state.pop("_cross_pace_source_chart", None)
            elif st.session_state.get("_cross_pace_source_chart") != chosen:
                st.session_state["cross_pace_source_group"] = chosen
                st.session_state["_cross_pace_source_chart"] = chosen
            if st.session_state.get("cross_pace_source_group") not in groups:
                st.session_state["cross_pace_source_group"] = None
            with st.expander(t("contributing_records"), expanded=True):
                st.caption(t("cross_pace_source_method"))
                chosen = st.selectbox(
                    t("metric"), list(groups), index=None, key="cross_pace_source_group",
                    format_func=lambda value: (
                        f"{groups[value]['season_year']} · {groups[value]['circuit_name']} · "
                        f"{groups[value]['rider']} · {groups[value]['session_id']}"
                    ),
                )
                if chosen is not None:
                    point = groups[chosen]
                    records = raw_pace[
                        raw_pace["session_id"].eq(point["session_id"])
                        & raw_pace["season_year"].eq(point["season_year"])
                        & raw_pace["date_end"].fillna("").astype(str).eq(
                            "" if pd.isna(point["date_end"]) else str(point["date_end"]))
                        & (raw_pace["rider"].eq(point["rider"]) | (raw_pace["rider"].isna() & pd.isna(point["rider"])))
                    ].copy()
                    records["classification_best_sec"] = pd.to_numeric(records["best_lap_time"].apply(lap_to_sec))
                    records["lap_sec"] = pd.to_numeric(records["lap_time"].apply(lap_to_sec))
                    records["classification_minimum_input"] = records["classification_best_sec"].eq(point["sec"])
                    records["lap_minimum_input"] = records["lap_sec"].eq(point["sec"])
                    classifications = records.drop(columns=[
                        "lap_number", "lap_time", "lap_sec", "t1", "t2", "t3", "t4",
                        "speed_kmh", "is_pit", "front_tyre", "rear_tyre", "lap_minimum_input",
                    ]).drop_duplicates(["session_id", "rider_id"])
                    classifications = page_source_records(
                        classifications, "cross_pace_source_destination", scope=(source_scope, chosen),
                    )
                    render_dataframe(classifications, hide_index=True, width="stretch")
                    if not classifications.empty:
                        render_session_actions(classifications, "cross_pace_source_destination")
                    lap_inputs = records[records["lap_number"].notna()].copy()
                    if not lap_inputs.empty:
                        render_lap_sources(
                            lap_inputs, "cross_pace_source_lap", scope=(source_scope, chosen),
                            caption=t("cross_pace_source_method"), expanded=True,
                        )

render_number_artwork_credits()
