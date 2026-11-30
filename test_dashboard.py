import ast
import base64
import json
import io
import logging
import math
import sqlite3
import unittest
from contextlib import closing, nullcontext
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

import pandas as pd
import numpy as np
import streamlit as st
from PIL import Image
from streamlit.testing.v1 import AppTest
from translations import get_translator
from category_scope import CATEGORY_FAMILIES, category_sql
from circuit_catalog import circuit_details, circuit_key, normalized_name, projected_outline


DASHBOARD = Path(__file__).with_name("dashboard.py")


def displayed_years(values):
    return values.map(lambda value: int(parse_qs(urlsplit(value).query)["season"][0])
                      if isinstance(value, str) and value.startswith("?")
                      and parse_qs(urlsplit(value).query).get("view") == ["championship"] else value)


def sample_query(sql, conn=None, params=None):
    """Supply explicit test data; never open a database connection."""
    sql = " ".join(sql.split())
    if sql == "SELECT rider_id, full_name FROM riders":
        return pd.DataFrame({"rider_id": ["sample-rider", "sample-rider-2"],
                             "full_name": ["Sample Rider 1", "Sample Rider 2"]})
    if sql.startswith("SELECT DISTINCT circuit_name, circuit_place FROM events"):
        return pd.DataFrame({"circuit_name": ["Sample Circuit"], "circuit_place": ["Sample City"]})
    if "SELECT DISTINCT category FROM sessions WHERE event_id" in sql or "SELECT DISTINCT category FROM sessions WHERE 1=1" in sql:
        return pd.DataFrame({"category": [labels[0] for labels in CATEGORY_FAMILIES.values()]})
    if "SELECT DISTINCT category" in sql:
        return pd.DataFrame(columns=["category"])
    if "SELECT DISTINCT season_year" in sql:
        return pd.DataFrame({"season_year": [2026, 2025]})
    if "SELECT event_id, circuit_name, circuit_place, country_name" in sql:
        return pd.DataFrame([
            dict(event_id="jerez", circuit_name="Circuito de Jerez - Ángel Nieto", circuit_place="Jerez", country_name="Spain", season_year=2026),
            dict(event_id="montjuic", circuit_name="Montjuïc", circuit_place="Barcelona", country_name="Spain", season_year=2026),
        ])
    if "SELECT e.circuit_name, e.short_name" in sql:
        return pd.DataFrame([
            dict(circuit_name="Circuito de Jerez - Ángel Nieto" if params == ["jerez"] else "Montjuïc",
                 short_name="SPA", circuit_place="Sample City",
                 country_name="Spain", season_year=year, rider=f"Sample Rider {position}",
                 category="MotoGP",
                 constructor="Sample Bike", team_name="Sample Team",
                 position=position, points=26 - position, best_lap_time=None, top_speed=None,
                 event_id=params[0], session_id=f"{year}-race", rider_id=f"sample-rider-{position}",
                 session_label="Race", session_type="RAC", session_status="FINISHED", source_kind="official-api")
            for year in [2025, 2026] for position in [1, 2, 3]
        ])
    if "MIN(l.lap_time) AS best_lap" in sql:
        return pd.DataFrame(columns=["season_year", "rider", "best_lap"])
    if "MAX(l.speed_kmh) AS max_speed, AVG" in sql:
        return pd.DataFrame(columns=["season_year", "max_speed", "avg_speed"])
    if "COUNT(DISTINCT CASE WHEN s.session_type" in sql:
        return pd.DataFrame({"Year": [2025, 2026], "Sessions": [1, 2], "Races": [1, 2]})
    if "SELECT r.rider_id, r.full_name FROM riders r WHERE EXISTS" in sql:
        return pd.DataFrame({"rider_id": ["sample-rider", "sample-rider-2"],
                             "full_name": ["Sample Rider 1", "Sample Rider 2"]})
    if "SELECT DISTINCT full_name" in sql:
        return pd.DataFrame({"full_name": [name for name in ["Sample Rider 1", "Sample Rider 2"]
                                          if not params or name != params[0]]})
    if "SELECT e.season_year, e.short_name, e.date_end, s.session_type" in sql:
        return pd.DataFrame([
            dict(season_year=year, short_name="QAT", date_end=f"{year}-11-08",
                 session_type="RAC", session_label="Race", session_id=f"{year}-{category}",
                 category=category, rider_id="sample-rider", event_id=f"{year}-qat",
                 session_number=None, session_status="FINISHED", position=position, points=points, best_lap_time=None,
                 top_speed=None, status="INSTND", team_name="Sample Team",
                 constructor="Sample Bike", circuit_name="Sample Circuit", circuit_place="Sample City",
                 source_kind="official-api")
            for year, category, position, points in [
                (2025, "Moto3", 1, 25), (2026, "Moto2", 2, 20), (2026, "MotoGP", 3, 16)
            ]
        ])
    if "SELECT s.session_id, e.season_year" in sql:
        return pd.DataFrame({
            "session_id": ["2025-Moto3", "2026-Moto2", "2026-MotoGP"],
            "season_year": [2025, 2026, 2026], "short_name": ["QAT"] * 3,
            "date_end": ["2025-11-08", "2026-11-08", "2026-11-08"],
            "position": [2, 1, 4],
            "rider_id": ["sample-rider" if params == ["Sample Rider 1"] else "sample-rider-2"] * 3,
        })
    if "COUNT(*) AS standings" in sql:
        return pd.DataFrame([
            dict(season_year=2025, category="Moto3", standings=3, classifications=3, laps=0, sectors=0),
            dict(season_year=2026, category="MotoGP", standings=0, classifications=6, laps=9, sectors=8),
        ])
    if "SELECT cs.season_year, cs.category, cs.rider_id" in sql:
        return pd.DataFrame(columns=[
            "season_year", "category", "rider_id", "rider", "position", "points",
            "constructor", "is_final", "source_url",
        ])
    if "FROM championship_standings" in sql:
        return pd.DataFrame(columns=["position", "rider", "points", "constructor", "is_final", "source_url"])
    if "SUM(cl.points) AS race_pts" in sql:
        return pd.DataFrame([
            {"short_name": gp, "date_end": date, "rider": f"Sample Rider {rider}", "race_pts": points,
             "rider_id": "sample-rider" if rider == 1 else f"sample-rider-{rider}"}
            for gp, date, rider, points in [
                ("QAT", "2026-11-08", 1, 37), ("QAT", "2026-11-08", 2, 29),
                ("QAT", "2026-11-08", 3, 23), ("POR", "2026-11-22", 1, 29),
                ("POR", "2026-11-22", 2, 32), ("POR", "2026-11-22", 3, 23),
                ("POR", "2026-11-22", 4, 11),
            ]
        ])
    if "SELECT event_id, short_name" in sql:
        return pd.DataFrame([{
            "event_id": event_id, "short_name": event_id.upper(),
            "event_name": f"Sample {event_id.upper()} GP",
            "sponsored_name": f"Sample {event_id.upper()} GP",
            "circuit_name": "Sample Circuit", "circuit_place": "Sample City",
            "country_name": "Sample Country", "date_end": date, "season_year": 2026,
        } for event_id, date in [("qat", "2026-11-08"), ("por", "2026-11-22"), ("val", "2026-11-29")]])
    if "SELECT session_id, session_type" in sql:
        event_id = params[0]
        return pd.DataFrame([{
            "session_id": f"{event_id}-race", "session_type": "RAC",
            "session_number": None, "session_label": "Race",
            "session_date": "2026-11-22", "weather": "Dry",
            "air_temp": "22 C", "ground_temp": "30 C",
        }])
    if "SELECT c.position" in sql:
        return pd.DataFrame([{
            "position": position, "rider": f"Sample Rider {position}",
            "num": position * 10, "team_name": f"Sample Team {position}",
            "constructor": "Sample Bike", "total_laps": 3,
            "time_text": "5:03.000", "gap_first": "" if position == 1 else f"+{position}.000",
            "best_lap_time": None, "top_speed": None, "points": 26 - position,
            "status": "INSTND", "source_kind": "official-api",
        } for position in range(1, 4)])
    if "l.lap_number, l.lap_time" in sql:
        return pd.DataFrame([{
            "rider": f"Sample Rider {rider}", "num": rider * 10,
            "session_id": params[0] if params else "sample",
            "rider_id": f"rider-{rider}", "event_id": "por", "season_year": 2026,
            "season": 2026, "gp": "POR", "category": "MotoGP", "session": "Race",
            "session_type": "RAC", "track_condition": "Dry", "session_status": "FINISHED",
            "circuit_name": "Sample Circuit", "circuit_place": "Sample City",
            "lap_number": lap, "lap_time": f"1:{40 + rider + lap:02d}.000",
            "t1": "23.000", "t2": "30.000", "t3": "16.000", "t4": "34.000",
            "speed_kmh": 320.0 + rider, "is_pit": False, "run_number": 1,
            "front_tyre": "Slick-Medium", "rear_tyre": "Slick-Medium",
        } for rider in range(1, 4) for lap in range(1, 4)])
    if "AS n_events" in sql:
        return pd.DataFrame([dict(
            n_events=3, n_sessions=3, n_classifications=9, n_laps=27,
            n_riders=3, n_teams=3, n_seasons=2, min_year=2025, max_year=2026,
            n_circuits=2, n_countries=2,
        )])
    if "COUNT(*) AS Events FROM events" in sql:
        return pd.DataFrame({"Year": [2025, 2026], "Events": [1, 2]})
    if "AS With_Sectors" in sql:
        return pd.DataFrame({"Year": [2025, 2026], "Laps": [9, 18], "With_Sectors": [9, 18]})
    if "SELECT TOP 10 r.full_name AS Rider" in sql:
        return pd.DataFrame({"Rider": ["Sample Rider 1"], "Wins": [3]})
    if "AS Constructor, COUNT(*) AS Wins" in sql:
        return pd.DataFrame({"Constructor": ["Sample Bike"], "Wins": [3]})
    if "SELECT country_name AS Country" in sql:
        return pd.DataFrame({"Country": ["Sample Country"], "Year": [2026], "Races": [3]})
    if "COUNT(*) AS Count FROM sessions" in sql:
        return pd.DataFrame({"Type": ["RAC"], "Label": ["Race"], "Count": [3]})
    if "AS Sectors FROM events" in sql:
        return pd.DataFrame({
            "Year": [2025, 2026], "Events": [1, 2], "Sessions": [1, 2],
            "Classifications": [3, 6], "Laps": [9, 18], "Sectors": [9, 18],
        })
    raise AssertionError(f"Unmocked dashboard query: {sql}")


def sample_circuit_timing_query(sql, conn=None, params=None):
    pace = pd.DataFrame([
        dict(event_id="jerez", season=2026, season_year=2026, gp="SPA",
             session="Race", session_type="RAC", track_condition="Dry", category="MotoGP",
             session_status="FINISHED", circuit_name="Circuito de Jerez - Ángel Nieto",
             circuit_place="Jerez", source_kind="official-api",
             session_id=f"jerez-race{suffix}", rider_id=f"sample-rider-{rider}", rider="Shared Winner",
             num=rider, lap_number=lap, lap_time=None if lap == 2 else "1:40.000" if lap == 1 else "1:41.000",
             is_pit=False, speed_kmh=250.0, t1=None, t2=None, t3=None, t4=None,
             run_number=1, front_tyre=None, rear_tyre=None)
        for rider, suffix in [(1, ""), (2, "-2")] for lap in range(1, 27)
    ])
    speed = pd.concat([pace, pd.DataFrame([
        {**pace.iloc[0].to_dict(), "lap_number": 27, "is_pit": True, "speed_kmh": 300.0},
        {**pace.iloc[26].to_dict(), "lap_number": 27, "rider": None,
         "rider_id": "orphan", "is_pit": True, "lap_time": None, "speed_kmh": 300.0},
    ])], ignore_index=True)
    if "AS source_best_lap" in sql:
        pace["source_best_lap"] = "1:40.000"
        pace["source_time_count"] = 50
        pace["minimum_input"] = pace["lap_number"].eq(1).astype(int)
        return pace
    if "AS source_max_speed" in sql:
        speed["source_max_speed"] = 300.0
        speed["source_avg_speed"] = speed["speed_kmh"].mean()
        speed["maximum_input"] = speed["speed_kmh"].eq(300).astype(int)
        return speed
    if "MIN(l.lap_time) AS best_lap" in sql:
        return pd.DataFrame([dict(season_year=2026, rider="Shared Winner", best_lap="1:40.000",
                                  source_count=52, time_count=50)])
    if "MAX(l.speed_kmh) AS max_speed, AVG" in sql:
        return pd.DataFrame([dict(season_year=2026, max_speed=300.0,
                                  avg_speed=speed["speed_kmh"].mean(), source_count=54)])
    rows = sample_query(sql, conn, params)
    if "SELECT event_id, short_name" in sql:
        rows = pd.concat([rows, pd.DataFrame([{
            **rows.iloc[0].to_dict(), "event_id": "jerez", "short_name": "SPA",
            "circuit_name": "Circuito de Jerez - Ángel Nieto", "circuit_place": "Jerez",
        }])], ignore_index=True)
    if "SELECT session_id, session_type" in sql:
        if params[0] == "jerez":
            rows = pd.concat([rows, pd.DataFrame([{
                **rows.iloc[0].to_dict(), "session_id": "jerez-race-2", "session_number": 2,
            }])], ignore_index=True)
    if "SELECT c.position" in sql:
        rows["rider_id"] = [f"sample-rider-{index}" for index in range(1, len(rows) + 1)]
        rows.loc[:1, "rider"] = "Shared Winner"
    return rows


def sample_archive_source_query(sql, conn=None, params=None):
    if "SELECT cs.season_year, cs.category, COUNT(*) AS standings" in sql:
        return pd.DataFrame([
            dict(season_year=2024, category="MotoGP", standings=0, classifications=0, laps=0, sectors=0),
            dict(season_year=2026, category="MotoGP", standings=52, classifications=2, laps=54, sectors=2),
        ])
    if "ORDER BY cs.category, cs.rider_id" in sql:
        rows = pd.DataFrame([
            dict(season_year=2026, category="MotoGP", rider_id=f"stored-{index:03d}", rider=f"Stored {index}",
                 position=index + 1, points=None if index == 51 else 25,
                 is_final=index != 51, source_url="https://example.org/standings", source_json="{}",
                 constructor_id=None, constructor_name=None)
            for index in range(52)
        ])
        return rows if params[0] == 2026 else rows.iloc[:0]
    if "FROM dbo.vw_effective_classifications c" in sql and "c.position, c.points, c.status" in sql:
        rows = pd.DataFrame([
            dict(event_id="por", season_year=2026, category="MotoGP", session_id="por-race",
                 session_type="RAC", session_label="Race", session_status="FINISHED",
                 rider_id=f"sample-rider-{index}", rider=f"Sample Rider {index}",
                 position=1 if index == 1 else None, points=25 if index == 1 else None,
                 status="INSTND" if index == 1 else "OUTSTND", source_kind="official-api",
                 short_name="POR", circuit_name="Sample Circuit", circuit_place="Sample City")
            for index in [1, 2]
        ])
        return rows if params[0] == 2026 else rows.iloc[:0]
    if "FROM laps l JOIN sessions" in sql and "WHERE e.season_year = ?" in sql:
        rows = sample_circuit_timing_query("AS source_max_speed")
        rows.loc[0, ["lap_time", "speed_kmh", "is_pit", "t1"]] = ["bad", 0.0, True, "0.000"]
        for column in ["t1", "t2", "t3", "t4"]:
            rows.loc[rows["maximum_input"].eq(1), column] = "0.000"
        if "l.t1 IS NOT NULL AND l.t2 IS NOT NULL" in sql:
            rows = rows[rows[["t1", "t2", "t3", "t4"]].notna().all(axis=1)]
        return rows if params[0] == 2026 else rows.iloc[:0]
    return sample_circuit_timing_query(sql, conn, params)


def sample_grid_query(sql, conn=None, params=None):
    if "s.category, s.session_number" in sql:
        return pd.DataFrame([
            dict(event_id="por", season_year=2026, category="MotoGP",
                 session_number=stage, rider_id=rider, position=position)
            for stage, riders in [(1, ["a", "b", "q1-only", "dns"]),
                                  (2, ["a", "b", *map(str, range(10))])]
            for position, rider in enumerate(riders, 1)
        ])
    if "c.position AS finish_pos, c.status" in sql:
        return pd.DataFrame([
            dict(event_id="por", season_year=2026, short_name="POR", category="MotoGP",
                 session_id=f"por-{suffix}", session_type=race_type, rider_id=rider,
                 rider="Shared Name" if rider in ("a", "b") else rider,
                 finish_pos=position, status=status, session_label=label,
                 session_status="FINISHED", source_kind="external" if position is None else "official-api",
                 points=None if position is None else 25 - position,
                 circuit_name="Sample Circuit", circuit_place="Sample City")
            for race_type, suffix, label, entries in [
                ("RAC", "race", "Race", [("a", 1, "INSTND"), ("b", None, "OUTSTND"),
                                       ("q1-only", 3, "INSTND"), ("dns", None, "NOTSTARTED")]),
                ("SPR", "sprint", "Sprint", [("a", 1, "INSTND"), ("b", 2, "INSTND")]),
            ]
            for rider, position, status in entries
        ])
    rows = sample_query(sql, conn, params)
    if "SELECT c.position" in sql:
        rows["rider_id"] = ["a", "b", "q1-only"]
        rows.loc[1, ["position", "points", "status", "source_kind"]] = [None, None, "OUTSTND", "external"]
    return rows


def sample_gain_query(sql, conn=None, params=None):
    rows = sample_grid_query(sql, conn, params)
    if "c.position AS finish_pos, c.status" in sql:
        race = rows[rows["session_type"].eq("RAC")]
        rows = pd.concat([
            race.assign(session_id="por-race" if index == 19 else f"aaa-{index:03d}")
            for index in range(20)
        ], ignore_index=True)
    return rows


def sample_pole_query(sql, conn=None, params=None):
    if "COUNT(*) AS poles" in sql:
        return pd.DataFrame([
            (2026, "Shared Name", "Ducati", 2), (2026, "Shared Name", "Honda", 1),
            (2026, "Other", "Ducati", 1), (2026, "Shared Name", None, 1),
        ], columns=["season_year", "rider", "constructor", "poles"])
    if "SELECT g.pole_group_id" in sql:
        bindings = {tuple(params[index + 1:index + 4]): params[index]
                    for index in range(0, len(params), 4)}
        return pd.DataFrame([
            dict(pole_group_id=bindings[(2026, parent, constructor)], season_year=2026, event_id="por",
                 session_id=session, session_type="Q", session_number=2, category="MotoGP",
                 rider_id=identity, rider=name, constructor=constructor, position=1, points=None,
                 status="INSTND", source_kind="official-api", session_label="Q2",
                 session_status="CANCELLED" if session == "q-null" else "FINISHED",
                 short_name="POR", circuit_name="Sample Circuit", circuit_place="Sample City")
            for parent, constructor, session, identity, name in [
                ("Shared Name", "Ducati", "por-q2", "a", "Shared Name"),
                ("Shared Name", "Ducati", "q-restart", "b", "SHARED NAME"),
                ("Shared Name", "Honda", "q-honda", "a", "Shared Name"),
                ("Other", "Ducati", "q-other", "c", "Other"),
                ("Shared Name", None, "q-null", "a", "Shared Name"),
            ] if (2026, parent, constructor) in bindings
        ])
    rows = sample_query(sql, conn, params)
    if "SELECT session_id, session_type" in sql:
        rows["session_id"] = "por-q2"
        rows["session_type"] = "Q"
        rows["session_number"] = 2
        rows["session_label"] = "Q2"
    if "SELECT c.position" in sql:
        rows["rider_id"] = ["a", "b", "c"]
    return rows


def sample_cross_pace_query(sql, conn=None, params=None):
    if "s.session_id, r.full_name AS rider, c.best_lap_time, l.lap_time" in sql:
        base = dict(
            season_year=2026, date_end="2026-11-22", circuit_name="Sample Circuit",
            circuit_place="Sample City", event_id="por", short_name="POR", category="MotoGP",
            session_type="RAC", session_label="Race", session_status="FINISHED", position=1,
            points=25, status="INSTND", source_kind="official-api", t1=None, t2=None, t3=None,
            t4=None, speed_kmh=None, is_pit=False, front_tyre="Slick-Medium", rear_tyre="Slick-Soft",
        )
        return pd.DataFrame([
            *[dict(base, session_id="por-race", rider_id="a", rider="Winner",
                   best_lap_time="1:40.000", lap_number=lap,
                   lap_time="1:39.000" if lap == 1 else None if lap == 54 else "1:41.000")
              for lap in range(1, 55)],
            dict(base, session_id="por-fallback", rider_id="b", rider="Fallback Winner",
                 best_lap_time="1:38.000", lap_number=None, lap_time=None, is_pit=None,
                 front_tyre=None, rear_tyre=None),
        ])
    if "SELECT event_id, circuit_name, circuit_place, country_name" in sql:
        return pd.DataFrame([dict(
            event_id="por", circuit_name="Sample Circuit", circuit_place="Sample City",
            country_name="Sample Country", season_year=2026,
        )])
    rows = sample_grid_query(sql, conn, params)
    if "SELECT e.circuit_name, e.short_name" in sql:
        rows = rows[rows["season_year"].eq(2026)].copy()
        rows["circuit_name"] = "Sample Circuit"
        rows["circuit_place"] = "Sample City"
        rows["session_id"] = "por-race"
    return rows


def sample_year_group_query(sql, conn=None, params=None):
    if "COALESCE(ta.canonical_name, t.team_name) AS Team" in sql and "AS total_pts" in sql:
        return pd.DataFrame([
            dict(season_year=2026, Team="Factory", total_pts=36, wins=1, podiums=2, riders=3, source_count=4),
            dict(season_year=2026, Team="Outside", total_pts=2, wins=0, podiums=0, riders=1, source_count=1),
        ])
    if "AS race_entries" in sql and "AS total_pts" in sql:
        return pd.DataFrame([
            dict(season_year=2026, constructor="Ducati", total_pts=None, wins=1, riders=3, race_entries=3, source_count=4),
            dict(season_year=2026, constructor="Outside Bike", total_pts=2, wins=0, riders=1, race_entries=1, source_count=1),
        ])
    if "r.nationality AS country" in sql:
        return pd.DataFrame([
            dict(season_year=2026, country="ESP", riders=3, pts=24, wins=1, source_count=3),
            *[dict(season_year=2026, country=f"NAT-{index}", riders=1, pts=2, wins=0, source_count=1)
              for index in range(9)],
        ])
    if "SELECT g.source_group_id" in sql:
        bindings = {(params[index + 1], params[index + 2]): params[index]
                    for index in range(0, len(params), 3)}
        kind = "nationality" if "r.nationality AS source_label" in sql else (
            "team" if "ta.canonical_name" in sql else "constructor")
        members = [
            ("por-race", "a", "RAC", 25, 1, "FINISHED"),
            ("por-sprint", "a", "SPR", 12, 1, "FINISHED"),
            ("por-race", "b", "RAC", -1, None, "FINISHED"),
            ("q-cancelled", "c", "RAC", None, 3, "CANCELLED"),
        ]
        rows = []
        labels = ("Factory", "Outside") if kind == "team" else (
            ("Ducati", "Outside Bike") if kind == "constructor" else ("ESP", *[f"NAT-{index}" for index in range(9)]))
        for index, label in enumerate(labels):
            if (2026, label) not in bindings:
                continue
            group_members = members if index == 0 else [(f"other-{index}", f"other-rider-{index}", "RAC", 2, 5, "FINISHED")]
            for session, identity, session_type, points, position, status in group_members:
                if kind == "nationality" and session_type != "RAC":
                    continue
                rows.append(dict(
                    source_group_id=bindings[(2026, label)], source_label=label.lower() + " ",
                    season_year=2026, event_id="por", session_id=session, session_type=session_type,
                    category="MotoGP", rider_id=identity, rider=identity, position=position, points=points,
                    status="INSTND", source_kind="official-api", session_label="Race" if session_type == "RAC" else "Sprint",
                    session_status=status, short_name="POR", circuit_name="Sample Circuit", circuit_place="Sample City",
                ))
        return pd.DataFrame(rows)
    return sample_grid_query(sql, conn, params)


def sample_reliability_query(sql, conn=None, params=None):
    if "SELECT e.season_year, r.full_name AS rider, cl.status" in sql:
        rows = pd.DataFrame([
            dict(season_year=2025 if index == 0 else 2026, rider=group, status=status,
                 event_id="por", session_id="por-race" if index == 1 else f"rel-{index}",
                 session_type="RAC", category=" MotoGP™ ", rider_id=f"identity-{'a' if index % 2 == 0 else 'b'}",
                 session_label="Race", session_status="CANCELLED" if index == 0 else "FINISHED",
                 points=None, source_kind="external", short_name="POR",
                 circuit_name="Sample Circuit", circuit_place="Sample City")
            for index, (group, status) in enumerate([
                ("Shared Name", status) for status in
                ["INSTND", "OUTSTND", "NOTFINISHFIRST", "NOTSTARTED", "FINISHEDTHRUPITS", "DISQUALIFIED", None]
            ] + [("Other Only", status) for status in ["FINISHEDTHRUPITS", "DISQUALIFIED", None]])
        ])
        rows = rows[rows["season_year"].isin(params)]
        if "COUNT(*) AS cnt" in sql:
            return rows.groupby(["season_year", "rider", "status"], dropna=False).size().reset_index(name="cnt")
        return rows
    rows = sample_query(sql, conn, params)
    if "SELECT c.position" in sql:
        rows["rider_id"] = ["identity-a", "identity-b", "third"]
        rows.loc[:1, "rider"] = "Shared Name"
    return rows


def sample_championship_query(sql, conn=None, params=None):
    groups = [
        ("POR", "2026-03-01", "Shared Name", "a", 25.0, 2),
        ("POR", "2026-03-01", "Shared Name", "b", 12.0, 1),
        ("POR", "2026-03-01", "Other", "c", 19.0, 2),
        ("USA", "2026-04-01", "Shared Name", "a", 4.0, 2),
        ("USA", "2026-04-01", "Other", "c", 15.0, 1),
    ]
    if "SUM(cl.points) AS race_pts" in sql:
        return pd.DataFrame(groups, columns=["short_name", "date_end", "rider", "rider_id",
                                            "race_pts", "source_count"])
    if "g.championship_input_group_id" in sql:
        count = sql.count("CAST(? AS nvarchar(max))") // 5
        bindings = {tuple(params[index + 1:index + 5]): params[index] for index in range(0, count * 5, 5)}
        members = [
            ("POR", "2026-03-01", "Shared Name", "a", "por-race", "RAC", 25),
            ("POR", "2026-03-01", "Shared Name", "a", "por-sprint", "SPR", 0),
            ("POR", "2026-03-01", "Shared Name", "b", "por-race", "RAC", 12),
            ("POR", "2026-03-01", "Other", "c", "por-race", "RAC", 20),
            ("POR", "2026-03-01", "Other", "c", "por-sprint", "SPR", -1),
            ("USA", "2026-04-01", "Shared Name", "a", "usa-race-1", "RAC", 3),
            ("USA", "2026-04-01", "Shared Name", "a", "usa-race-2", "RAC", 1),
            ("USA", "2026-04-01", "Other", "c", "usa-race-2", "RAC", 15),
        ]
        return pd.DataFrame([
            dict(championship_input_group_id=bindings[(gp, date, name, identity)], short_name=gp,
                 date_end=date, event_id="por" if gp == "POR" else "usa", season_year=2026,
                 category="MotoGP", session_id=session, session_type=kind, session_number=2,
                 rider_id=identity, rider=name, points=points, position=3, status="INSTND",
                 session_label="Race", session_status="FINISHED", source_kind="official-api",
                 circuit_name="Sample Circuit", circuit_place="Sample City")
            for gp, date, name, identity, session, kind, points in members
            if (gp, date, name, identity) in bindings
        ])
    rows = sample_query(sql, conn, params)
    if "SELECT event_id, short_name" in sql:
        rows.loc[0, "event_id"] = "usa"
    if "SELECT session_id, session_type" in sql:
        rows["session_id"] = "usa-race-2"
        rows["session_number"] = 2
    if "SELECT c.position" in sql:
        rows["rider_id"] = ["a", "b", "c"]
        rows.loc[0, ["rider", "points"]] = ["Shared Name", 1]
    return rows


def sample_competitiveness_query(sql, conn=None, params=None):
    if "c.position, c.gap_first, e.event_id" in sql:
        return pd.DataFrame([
            dict(season_year=2026, short_name="USA", rider=name, position=position,
                 gap_first=gap, event_id="usa", session_id=session, rider_id=identity,
                 category="MotoGP", session_type="RAC", session_label="Race",
                 session_status="FINISHED", status="INSTND", points=None,
                 source_kind="official-api", circuit_name="Sample Circuit", circuit_place="Sample City")
            for session, identity, name, position, gap in [
                ("usa-race-1", "a", "Shared Name", 1, None),
                ("usa-race-2", "b", "Shared Name", 1, None),
                ("usa-race-1", "c", "Runner", 2, "0.000"),
                ("usa-race-2", "c", "Runner", 2, "1.000"),
                ("usa-race-1", "d", "Third", 3, None),
                ("usa-race-1", "e", "Fifth", 5, "3.000"),
            ]
        ])
    if "SELECT event_id, circuit_name, circuit_place, country_name" in sql:
        return pd.DataFrame([dict(
            event_id="usa", circuit_name="Sample Circuit", circuit_place="Sample City",
            country_name="Sample Country", season_year=2026,
        )])
    rows = sample_championship_query(sql, conn, params)
    if "SELECT e.circuit_name, e.short_name" in sql:
        rows = rows[rows["season_year"].eq(2026)].copy()
        rows["circuit_name"] = "Sample Circuit"
        rows["circuit_place"] = "Sample City"
        rows["session_id"] = "usa-race-2"
    return rows


def sample_team_query(sql, conn=None, params=None):
    if "SELECT t.team_name AS Team, r.full_name AS Rider" in sql:
        return pd.DataFrame([
            ("Factory", "Alice", 37.0, 2), ("Factory", "Bob", 51.0, 51),
            ("FACTORY", "Cara", 9.0, 1), (None, "Unassigned", 3.0, 1),
        ], columns=["Team", "Rider", "Points", "source_count"])
    if "g.team_rider_group_id" in sql:
        bindings = {(params[index + 1], params[index + 2]): params[index]
                    for index in range(0, len(params) - 1, 3)}
        members = [
            (("Factory", "Alice"), "aaa-race", "RAC", "a", "Alice", 25, "Factory"),
            (("Factory", "Alice"), "aaa-sprint", "SPR", "b", "ALICE ", 12, "factory "),
            *[(("Factory", "Bob"), f"bob-{index:03d}", "RAC", "c", "BOB " if index % 2 else "Bob",
               1, "Factory") for index in range(51)],
            (("FACTORY", "Cara"), "cara-race", "RAC", "d", "Cara", 9, "FACTORY"),
            ((None, "Unassigned"), "unassigned-race", "RAC", "unknown", "Unassigned", 3, None),
        ]
        return pd.DataFrame([
            dict(team_rider_group_id=bindings[parent], event_id="por", season_year=2026,
                 category=" MotoGP™ ", session_id=session, session_type=race_type,
                 rider_id=identity, rider=name, points=points, position=2, status="INSTND",
                 source_kind="official-api", session_status="FINISHED", session_label="Race",
                 short_name="POR", circuit_name="Sample Circuit", circuit_place="Sample City",
                 team_id="team-id", team_name=team)
            for parent, session, race_type, identity, name, points, team in members
        ])
    if "SUM(c.points) AS pts" in sql and "AS Team" in sql:
        return pd.DataFrame(columns=["short_name", "date_end", "Team", "pts"])
    rows = sample_query(sql, conn, params)
    if "SELECT session_id, session_type" in sql:
        rows["session_id"] = "bob-048"
    if "SELECT c.position" in sql:
        rows["rider_id"] = ["c", "b", "a"]
        rows.loc[0, ["rider", "points"]] = ["Bob", 1]
    return rows


def sample_team_progression_query(sql, conn=None, params=None):
    if "SELECT t.team_name AS Team, r.full_name AS Rider" in sql:
        return pd.DataFrame([
            ("Factory", "Alice", 42, 3), ("Factory", "Bob", 51, 51),
            ("FACTORY", "Cara", 9, 1), (None, "Unassigned", 3, 1),
        ], columns=["Team", "Rider", "Points", "source_count"])
    if "SELECT e.short_name, e.date_end, t.team_name AS Team" in sql:
        return pd.DataFrame([
            ("EMPTY", "2026-11-01", None, 3, 1),
            ("QAT", "2026-11-08", "Factory", 37, 2),
            ("QAT", "2026-11-09", "Factory", 5, 1),
            ("USA", "2026-11-15", "FACTORY", 9, 1),
            ("POR", "2026-11-22", "Factory", 51, 51),
        ], columns=["short_name", "date_end", "Team", "pts", "source_count"])
    if "g.team_progression_group_id" in sql:
        bindings = {(params[index + 1], params[index + 2], params[index + 3]): params[index]
                    for index in range(0, len(params) - 1, 4)}
        members = [
            (("QAT", "2026-11-08", "Factory"), "q-race", "RAC", "a", 25, "Factory"),
            (("QAT", "2026-11-08", "Factory"), "q-sprint", "SPR", "b", 12, "factory "),
            (("QAT", "2026-11-09", "Factory"), "q-restart", "RAC", "c", 5, "FACTORY"),
            (("USA", "2026-11-15", "FACTORY"), "usa-race", "RAC", "alias-only", 9, "FACTORY"),
            *[(("POR", "2026-11-22", "Factory"), "por-race", "RAC", f"rider-{index:03d}", 1, "Factory")
              for index in range(51)],
        ]
        return pd.DataFrame([
            dict(team_progression_group_id=bindings[group], season_year=2026, category=" MotoGP™ ",
                 event_id="por" if group[0] == "POR" else "qat-restart" if group[1] == "2026-11-09" else group[0].lower(),
                 session_id=session, session_type=kind, rider_id=identity, rider="Alice" if identity == "a" else "Alias ",
                 points=points, position=1, status="INSTND", source_kind="official-api",
                 session_status="FINISHED", session_label="Race" if kind == "RAC" else "Sprint",
                 short_name=group[0], date_end=group[1], circuit_name="Sample Circuit", circuit_place="Sample City",
                 team_id="raw-team", team_name=raw_team)
            for group, session, kind, identity, points, raw_team in members if group in bindings
        ])
    rows = sample_query(sql, conn, params)
    if "SELECT c.position" in sql:
        rows["rider_id"] = ["rider-050", "b", "c"]
        rows.loc[0, ["rider", "points"]] = ["Alias ", 1]
    return rows


def sample_constructor_query(sql, conn=None, params=None):
    if "SELECT COALESCE(c.constructor_name, t.constructor) AS Constructor, r.full_name AS Rider" in sql:
        return pd.DataFrame([
            ("Maker", "Alice", 37.0, 3), ("Maker", None, 0.0, 1),
            ("MAKER", "Bob", 5.0, 1), ("Broken", "Unknown", None, 1),
        ], columns=["Constructor", "Rider", "Points", "source_count"])
    if "g.rider_name_group_id" in sql:
        bindings = {(params[index + 1], params[index + 2]): params[index]
                    for index in range(0, len(params) - 1, 3)}
        return pd.DataFrame([
            dict(rider_name_group_id=bindings[parent], event_id="por", season_year=2026,
                 category=" MotoGP™ ", session_id=session, session_type=race_type,
                 rider_id=identity, rider=name, points=points, position=1, status="INSTND",
                 source_kind="external" if points is None else "official-api",
                 session_status="CANCELLED" if points is None else "FINISHED", session_label="Race",
                 short_name="POR", circuit_name="Sample Circuit", circuit_place="Sample City",
                 constructor_name=constructor, team_constructor="fallback")
            for parent, session, race_type, identity, name, points, constructor in [
                (("Maker", "Alice"), "por-race", "RAC", "a", "Alice", 25, "Maker"),
                (("Maker", "Alice"), "por-sprint", "SPR", "b", "ALICE ", 12, "maker "),
                (("Maker", "Alice"), "zero-race", "RAC", "b", "alice", 0, "maker "),
                (("Maker", None), "null-name-race", "RAC", "null-name", None, 0, "Maker"),
                (("MAKER", "Bob"), "bob-race", "RAC", "bob", "Bob", 5, "MAKER"),
                (("Broken", "Unknown"), "missing-race", "RAC", "missing", "Unknown", None, "Broken"),
            ]
        ])
    if "SELECT sub.season_year AS Year" in sql or "SUM(c.points) AS pts" in sql and "AS Team" in sql:
        return pd.DataFrame()
    if "t.team_name AS Team" in sql:
        return pd.DataFrame({"Team": ["Sample Team"], "Rider": ["Alice"], "Points": [37]})
    rows = sample_query(sql, conn, params)
    if "SELECT c.position" in sql:
        rows["rider_id"] = ["a", "b", "third"]
    return rows


def sample_efficiency_query(sql, conn=None, params=None):
    if "SELECT cs.position" in sql:
        return pd.DataFrame([
            dict(position=position, rider=name, rider_id=identity, points=points,
                 constructor="Bike", category=" MotoGP™ ", is_final=True, source_url=None)
            for position, name, identity, points in [
                (1, "Alice", "champion-id", 400), (2, "Cara", "d", 350),
                (3, "Bob", "c", 300), (4, "Other", "e", 250),
            ]
        ])
    if "SUM(c.points) AS pts" in sql:
        return pd.DataFrame([
            (2026, "Alice", 37, 1, 1, 2, 2), (2026, "Bob", 0, 1, 0, 1, 1),
            (2026, "Cara", 20, 1, 0, 1, 1), (2026, "Other", 10, 1, 0, 1, 1),
        ], columns=["season_year", "rider", "pts", "races", "sprints", "source_count", "point_count"])
    if "g.rider_season_group_id" in sql:
        bindings = {params[index + 1]: params[index] for index in range(0, len(params) - 1, 2)}
        return pd.DataFrame([
            dict(rider_season_group_id=bindings[group], event_id="por", season_year=2026,
                 category=" MotoGP™ ", session_id=session, session_type=race_type,
                 rider_id=identity, rider=name, points=points, status=status, position=1,
                 source_kind="external", session_status="FINISHED", session_label="Race",
                 short_name="POR", circuit_name="Sample Circuit", circuit_place="Sample City")
            for group, session, race_type, identity, name, points, status in [
                ("Alice", "por-race", "RAC", "a", "Alice", 25, "INSTND"),
                ("Alice", "por-sprint", "SPR", "b", "ALICE ", 12, "NOTSTARTED"),
                ("Bob", "zero-race", "RAC", "c", "Bob", 0, "OUTSTND"),
                ("Cara", "cara-race", "RAC", "d", "Cara", 20, "INSTND"),
                ("Other", "other-race", "RAC", "e", "Other", 10, "INSTND"),
            ]
        ])
    rows = sample_query(sql, conn, params)
    if "SELECT c.position" in sql:
        rows["rider_id"] = ["a", "b", "third"]
    return rows


def sample_top_rider_query(sql, conn=None, params=None):
    if "AS total_pts" in sql and "r.full_name AS rider" in sql:
        return pd.DataFrame([
            dict(season_year=2026, rider=name, total_pts=points, race_pts=points,
                 races=1, sprints=sprints, wins=1, podiums=1,
                 source_count=count, point_count=count)
            for name, points, sprints, count in [
                ("Alice", 37, 1, 2), ("Bob", 0, 0, 1),
                ("Cara", 20, 0, 1), ("Other", 10, 0, 1),
            ]
        ])
    if "g.rider_season_group_id" in sql:
        bindings = [value for name in ("Alice", "Bob", "Cara", "Other")
                    for value in (name, name)]
        rows = sample_efficiency_query(sql, params=[*bindings, 2026])
        rows = rows[rows["rider_season_group_id"].eq(params[1])].copy()
        rows["rider_season_group_id"] = params[0]
        return rows
    return sample_efficiency_query(sql, conn, params)


def sample_pilot_ranking_query(sql, conn=None, params=None, *, padded=False, title_count=1):
    if "AS race_starts" in sql:
        return pd.DataFrame([
            dict(rider="Alice", nationality="ES", source_count=55 if padded else 8,
                 point_count=52 if padded else 5, race_starts=51 if padded else 4, sprint_starts=1,
                 race_wins=1, sprint_wins=1, race_podiums=2, sprint_podiums=1, poles=1,
                 qualifying_entries=2, race_finishes=1, dnfs=1, total_pts=67,
                 seasons=3, first_year=2024, last_year=2026),
            dict(rider="Alice", nationality="IT", source_count=1, point_count=1, race_starts=1,
                 sprint_starts=0, race_wins=1, sprint_wins=0, race_podiums=1, sprint_podiums=0,
                 poles=0, qualifying_entries=0, race_finishes=1, dnfs=0, total_pts=25,
                 seasons=1, first_year=2026, last_year=2026),
            dict(rider="Alice", nationality=None, source_count=1, point_count=1, race_starts=1,
                 sprint_starts=0, race_wins=1, sprint_wins=0, race_podiums=1, sprint_podiums=0,
                 poles=0, qualifying_entries=0, race_finishes=1, dnfs=0, total_pts=25,
                 seasons=1, first_year=2026, last_year=2026),
        ])
    if "COUNT(*) AS championships" in sql:
        return pd.DataFrame([dict(rider="Alice", championships=title_count)])
    if "g.rider_group_id" in sql and "FROM championship_standings cs" in sql:
        return pd.DataFrame([
            dict(rider_group_id=params[0], season_year=year,
                 category="500cc" if year < 2002 else "MotoGP", rider_id="title-only",
                 rider="ALICE", nationality="IT", position=1, points=300,
                 constructor="Sample Bike", is_final=True, source_url="https://example.org/standings")
            for year in ([2026] if title_count == 1 else range(2027 - title_count, 2027))
        ])
    if "g.rider_group_id" in sql:
        members = [
            ("fp", "fp-only", 2024, "FP", None, 1, 1000, "INSTND"),
            ("por-race", "a", 2026, "RAC", None, 1, 25, "INSTND"),
            ("dnf", "b", 2025, "RAC", None, 5, 10, "OUTSTND"),
            ("dns", "a", 2026, "RAC", None, None, 0, "NOTSTARTED"),
            ("other", "a", 2026, "RAC", None, 2, 20, "UNMAPPED"),
            ("por-sprint", "b", 2026, "SPR", None, 1, 12, "INSTND"),
            ("q-win", "q-only", 2026, "Q", 2, 1, 999, "INSTND"),
            ("q-other", "q-other", 2026, "Q", 2, 2, None, "INSTND"),
        ]
        if padded:
            members.extend((f"pad-{index:03d}", "a", 2026, "RAC", None, None, 0, "NOTSTARTED")
                           for index in range(47))
        if params[2] == "IT":
            members = [("it-race", "it-only", 2026, "RAC", None, 1, 25, "INSTND")]
        elif params[2] is None:
            members = [("null-race", "null-only", 2026, "RAC", None, 1, 25, "INSTND")]
        return pd.DataFrame([
            dict(rider_group_id=params[0], event_id="por", season_year=year, category=" MotoGP™ ",
                 session_id=session, session_type=kind, session_number=number, rider_id=identity,
                 rider="ALICE " if identity != "a" else "Alice", nationality=params[2],
                 position=position, points=points, status=status, source_kind="official-api",
                 session_status="FINISHED", session_label="Race" if kind == "RAC" else kind,
                 short_name="POR", circuit_name="Sample Circuit", circuit_place="Sample City")
            for session, identity, year, kind, number, position, points, status in members
        ])
    rows = sample_query(sql, conn, params)
    if "SELECT c.position" in sql:
        rows["rider_id"] = ["a", "b", "c"]
        rows.loc[0, "rider"] = "Alice"
    return rows


def sample_career_comparison_query(sql, conn=None, params=None):
    if "HAVING COUNT(DISTINCT e.season_year) >= 2" in sql:
        return pd.DataFrame({"full_name": ["Alice", "Bob"], "seasons": [2, 2], "wins": [2, 0]})
    if "AS qualifying_entries" in sql and "AS pts" in sql:
        return pd.DataFrame([
            (2024, "Bob", None, 0, 0, 0, 0, 0, 0, 1, 0),
            (2025, "Alice", 25, 1, 1, 2, 0, 1, 2, 5, 2),
            (2025, "Bob", 5, 0, 1, 1, 0, 0, 0, 1, 1),
            (2026, "Alice", 37, 1, 1, 1, 1, 1, 1, 3, 2),
            (2026, "Bob", None, 0, 0, 1, 0, 0, 0, 1, 0),
        ], columns=["season_year", "rider", "pts", "wins", "podiums", "races", "sprints",
                    "poles", "qualifying_entries", "source_count", "point_count"])
    if "g.rider_season_group_id" in sql:
        group_id, name, year = params
        return pd.DataFrame([
            dict(rider_season_group_id=group_id, event_id="por", season_year=year,
                 category=" MotoGP™ ", session_id=session, session_type=session_type,
                 session_number=number, rider_id=identity, rider=alias, points=points,
                 status=status, position=position, source_kind="external", session_status="FINISHED",
                 session_label="Race" if session_type == "RAC" else "Sprint" if session_type == "SPR" else "Q",
                 short_name="POR", circuit_name="Sample Circuit", circuit_place="Sample City")
            for row_year, group, session, session_type, number, identity, alias, points, position, status in [
                (2024, "Bob", "q-only", "Q", 1, "q-b", "BOB", 999, 1, "INSTND"),
                (2025, "Alice", "2025-race", "RAC", None, "a", "Alice", 25, 1, "INSTND"),
                (2025, "Alice", "2025-dns", "RAC", None, "b", "ALICE ", 0, None, "NOTSTARTED"),
                (2025, "Alice", "2025-q2", "Q", 2, "q-a", "ALICE ", 999, 1, "INSTND"),
                (2025, "Alice", "2025-q2-loser", "Q", 2, "q-b", "Alice", None, 2, "INSTND"),
                (2025, "Alice", "2025-q1", "Q", 1, "q-first", "Alice", 200, 1, "INSTND"),
                (2025, "Bob", "2025-bob", "RAC", None, "c", "Bob", 5, 2, "INSTND"),
                (2026, "Alice", "por-race", "RAC", None, "a", "Alice", 25, 1, "INSTND"),
                (2026, "Alice", "por-sprint", "SPR", None, "b", "ALICE ", 12, 1, "INSTND"),
                (2026, "Alice", "2026-q2", "Q", 2, "q-a", "Alice", 999, 1, "INSTND"),
                (2026, "Bob", "2026-bob", "RAC", None, "c", "Bob", None, None, "NOTSTARTED"),
            ] if row_year == year and group == name
        ])
    return sample_efficiency_query(sql, conn, params)


def sample_tyre_score_query(sql, conn=None, params=None):
    if "SELECT e.short_name AS gp" in sql and "l.is_pit = 0" in sql:
        groups = [
            ("POR", "rider-1", 1, [100, 100, 102, 102, 106, 106, 150, None]),
            ("POR", "rider-2", 2, [100] * 6),
            ("POR", "rider-3", 3, [101] * 5),
            ("USA", "rider-1", 1, [100, 100, 101, 101, 102, 102]),
            ("QAT", "rider-1", 1, [100] * 6),
        ]
        return pd.DataFrame([
            dict(gp=gp, short_name=gp, date_end=f"2026-0{5 + ['POR', 'USA', 'QAT'].index(gp)}-01",
                 session_id=f"{gp.lower()}-race", rider=f"Sample Rider {number}", rider_id=identity,
                 event_id=gp.lower(), season_year=2026, season=2026, category="MotoGP",
                 session="Race", session_label="Race", session_type="RAC", session_status="FINISHED",
                 circuit_name="Circuito de Jerez - Ángel Nieto", circuit_place="Jerez",
                 lap_number=lap, lap_time="invalid" if seconds is None else f"0:{seconds:.3f}",
                 speed_kmh=320, is_pit=False, t1="23.000", t2="30.000", t3="16.000", t4="34.000",
                 run_number=1, front_tyre=None, rear_tyre=None)
            for gp, identity, number, times in groups for lap, seconds in enumerate(times, 1)
        ])
    rows = sample_query(sql, conn, params)
    if "SELECT c.position" in sql:
        rows["rider_id"] = ["rider-1", "rider-2", "rider-3"]
    return rows


class DashboardTests(unittest.TestCase):
    def test_tyre_split_race_ties_keep_physical_boundaries_under_permutation(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        branch = next(node for node in ast.walk(tree)
                      if isinstance(node, ast.If) and isinstance(node.test, ast.Compare)
                      and isinstance(node.test.left, ast.Name) and node.test.left.id == "viz"
                      and any(isinstance(value, ast.Constant) and isinstance(value.value, str)
                              and value.value.endswith("Tyre Whisperers")
                              for value in node.test.comparators))
        start = next(index for index, node in enumerate(branch.body)
                     if isinstance(node, ast.Assign)
                     and any(isinstance(target, ast.Name) and target.id == "race_laps"
                             for target in node.targets))
        end = next(index for index in range(start + 1, len(branch.body))
                   if isinstance(branch.body[index], ast.Expr)
                   and isinstance(branch.body[index].value, ast.Call)
                   and isinstance(branch.body[index].value.func, ast.Attribute)
                   and branch.body[index].value.func.attr == "subheader")
        parent = compile(ast.Module(body=branch.body[start:end], type_ignores=[]),
                         str(DASHBOARD), "exec")
        parser = next(node for node in tree.body
                      if isinstance(node, ast.FunctionDef) and node.name == "lap_to_sec")
        rows = pd.DataFrame([
            dict(gp=gp, date_end=f"2026-0{number}-01", session_id=session,
                 rider=name, rider_id=identity, lap_number=lap,
                 lap_time=f"1:{30 + lap + part * 2 + rider_offset:.3f}", is_pit=False)
            for number, gp in enumerate(("CAT", "POR", "VAL"), 1)
            for part, session in enumerate(("race-a", "race-b"))
            for name, identity, rider_offset in (
                ("Same Name", "rider-a", 0), ("Same Name", "rider-b", 1),
                ("Comparator", "rider-c", 3))
            for lap in range(1, 5)
        ])
        outputs = []
        for seed in (None, 11, 29):
            incoming = rows if seed is None else rows.sample(frac=1, random_state=seed)
            namespace = {
                "pd": pd, "st": Mock(), "t": lambda key, **kwargs: key,
                "selected_year": 2026, "premier_q": Mock(return_value=incoming.reset_index(drop=True).copy()),
            }
            exec(compile(ast.Module(body=[parser], type_ignores=[]), str(DASHBOARD), "exec"), namespace)
            exec(parent, namespace)
            source = namespace["source_laps"]
            physical_keys = ["gp", "session_id", "rider_id", "lap_number"]
            outputs.append((
                source.sort_values(physical_keys).reset_index(drop=True),
                namespace["scores_df"].sort_values(["gp", "rider"]).reset_index(drop=True),
                namespace["season_score"].sort_values("rider").reset_index(drop=True),
            ))
            for _, group in source.groupby(["gp", "rider"]):
                ordered = group.sort_values(["lap_number", "session_id", "rider_id"], kind="stable")
                third = len(ordered) // 3
                for column, expected in (
                    ("first_third_input", ordered.head(third)),
                    ("last_third_input", ordered.tail(third)),
                ):
                    actual = group[group[column]]
                    self.assertEqual(set(map(tuple, actual[physical_keys].to_numpy())),
                                     set(map(tuple, expected[physical_keys].to_numpy())))
            sql = namespace["premier_q"].call_args.args[0]
            self.assertIn("ORDER BY e.date_end, r.full_name, l.lap_number, s.session_id, l.rider_id", sql)
            self.assertNotIn("FINISHED", sql)
        for output in outputs[1:]:
            for baseline, actual in zip(outputs[0], output):
                pd.testing.assert_frame_equal(baseline, actual)
        self.assertEqual(len(outputs[0][0]), 72)
        self.assertTrue(outputs[0][0]["score_input"].all())
        self.assertEqual(outputs[0][2]["races"].tolist(), [3, 3])

    def test_tyre_score_sources_keep_unplotted_field_comparators_cutoff_and_thirds(self):
        self.read_sql.side_effect = sample_tyre_score_query
        app = self.start_app()
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        native_plotly = st.plotly_chart

        def selected_chart(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if kwargs.get("key", "").startswith("tyre_whisperer_scores_"):
                self.assertEqual(figure.data[0].x.tolist(), ["Sample Rider 1"])
                self.assertEqual(figure.data[0].y.tolist(), [-1])
                self.assertEqual(figure.data[0].customdata.tolist(), [["Sample Rider 1"]])
                return {"selection": {"points": [{"customdata": ["Sample Rider 1"]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=selected_chart):
            app.radio(key="view_nav_riders").set_value("viz_tyrewhisp").run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertEqual(app.selectbox(key="tyre_score_source_rider").value, "Sample Rider 1")
            self.assertEqual(app.selectbox(key="tyre_score_source_gp").value, "__all_contributing_gps__")
            groups = next(table.value for table in app.dataframe if "field_avg_deg" in table.value)
            self.assertEqual(len(groups), 4)
            self.assertIn("Sample Rider 2", groups["rider"].tolist())
            inputs = next(table.value for table in app.dataframe if "median_input" in table.value)
            self.assertEqual(len(inputs), 31)
            self.assertEqual(inputs["median_input"].sum(), 30)
            self.assertEqual(inputs["score_input"].sum(), 24)
            self.assertEqual(inputs["first_third_input"].sum(), 8)
            self.assertEqual(inputs["last_third_input"].sum(), 8)
            app.selectbox(key="tyre_score_source_gp").set_value("POR").run()
            groups = next(table.value for table in app.dataframe if "field_avg_deg" in table.value)
            self.assertEqual(groups["field_avg_deg"].tolist(), [3, 3])
            self.assertEqual(groups["degradation"].tolist(), [6, 0])
            inputs = next(table.value for table in app.dataframe if "median_input" in table.value)
            self.assertEqual(len(inputs), 19)
            slow = inputs[inputs["rider_id"].eq("rider-1") & inputs["lap_number"].eq(7)].iloc[0]
            self.assertTrue(slow["median_input"])
            self.assertFalse(slow["score_input"])
            self.assertAlmostEqual(slow["cutoff_sec"], 112.2)
            short = inputs[inputs["rider_id"].eq("rider-3")]
            self.assertFalse(short["eligible_rider_gp"].any())
            self.assertFalse(short["score_input"].any())
            record = ("por-race", "rider-1", 8)
            app.selectbox(key="tyre_score_lap_source_destination").set_value(record).run()
            details = [table.value for table in app.dataframe if "median_input" in table.value]
            self.assertEqual(details[-1]["lap_time"].tolist(), ["invalid"])
            self.assertFalse(details[-1]["median_input"].any())
            app.button(key="tyre_score_lap_source_destination_record_open").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["rider-1"])
            app.button(key="return_to_report").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="tyre_score_source_gp").value, "POR")
            self.assertEqual(app.selectbox(key="tyre_score_lap_source_destination").value, record)
            self.assertEqual(app.selectbox(key="tyre_score_source_rider").value, "Sample Rider 1")

    def test_tyre_score_full_eligibility_inputs_keep_bounded_page_two_circuit_return(self):
        def query(sql, conn=None, params=None):
            rows = sample_tyre_score_query(sql, conn, params)
            if "SELECT e.short_name AS gp" in sql and "l.is_pit = 0" in sql:
                original = rows[rows["rider_id"].eq("rider-3")].iloc[0].to_dict()
                rows = pd.concat([rows, pd.DataFrame([
                    dict(original, rider_id=f"short-{identity}", rider=f"Short {identity}", lap_number=lap)
                    for identity in range(1, 8) for lap in range(1, 6)
                ])], ignore_index=True)
            return rows

        self.read_sql.side_effect = query
        all_gps = "__all_contributing_gps__"
        for gp in (all_gps, "POR"):
            with self.subTest(gp=gp):
                app = self.start_app()
                app.selectbox(key="nav_group").set_value("nav_riders").run()
                app.radio(key="view_nav_riders").set_value("viz_tyrewhisp").run()
                app.selectbox(key="tyre_score_source_rider").set_value("Sample Rider 1").run()
                app.selectbox(key="tyre_score_source_gp").set_value(gp).run()
                self.assertFalse(app.exception)
                self.assertEqual(app.selectbox(key="tyre_score_source_gp").value, gp)
                inputs = next(table.value for table in app.dataframe if "median_input" in table.value)
                self.assertEqual(len(inputs), 50)
                app.number_input(key="tyre_score_lap_source_destination_page").set_value(2).run()
                inputs = next(table.value for table in app.dataframe if "median_input" in table.value)
                self.assertEqual(len(inputs), 16 if gp == all_gps else 4)
                self.assertEqual(len(inputs[inputs["gp"].eq("POR")]), 4)
                self.assertFalse(inputs.loc[inputs["gp"].eq("POR"), "eligible_rider_gp"].any())
                record = ("por-race", "short-7", 5)
                app.selectbox(key="tyre_score_lap_source_destination").set_value(record).run()
                for action in ("open", "circuit"):
                    app.button(key=f"tyre_score_lap_source_destination_record_{action}").click().run()
                    self.assertFalse(app.exception)
                    if action == "open":
                        history = list(app.session_state["_report_history"])
                        history[-1]["filters"].pop("_tyre_score_source_scope", None)
                        if gp == all_gps:
                            history[-1]["filters"]["tyre_score_source_gp"] = None
                        app.session_state["_report_history"] = history
                    app.button(key="return_to_report").click().run()
                    self.assertFalse(app.exception)
                    self.assertEqual(app.number_input(key="tyre_score_lap_source_destination_page").value, 2)
                    self.assertEqual(app.selectbox(key="tyre_score_lap_source_destination").value, record)
                    self.assertEqual(app.selectbox(key="tyre_score_source_gp").value, gp)
                    self.assertEqual(app.selectbox(key="tyre_score_source_rider").value, "Sample Rider 1")
                    returned = next(table.value for table in app.dataframe if "median_input" in table.value)
                    pd.testing.assert_frame_equal(returned, inputs)
                if gp == "POR":
                    app.selectbox(key="tyre_score_source_rider").set_value(None).run()
                    app.selectbox(key="tyre_score_source_rider").set_value("Sample Rider 1").run()
                    self.assertEqual(app.selectbox(key="tyre_score_source_gp").value, all_gps)

    def test_pilot_ranking_sources_keep_nationality_groups_denominators_and_qualifying_inputs(self):
        self.read_sql.side_effect = sample_pilot_ranking_query
        app = self.start_app()
        app.session_state["selected_view_nav_riders"] = "viz_rankings"
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        figure = json.loads(app.get("plotly_chart")[0].proto.spec)
        es = "pilot-group:" + json.dumps(["Alice", "ES"])
        it = "pilot-group:" + json.dumps(["Alice", "IT"])
        unknown = "pilot-group:" + json.dumps(["Alice", None])
        self.assertEqual({row[0] for trace in figure["data"] for row in trace["customdata"]}, {es, it, unknown})
        app.selectbox(key="pilot_source_group").set_value(es).run()
        translator = get_translator("en")
        for metric, count, types in (
            ("ranking_total_points", 5, {"RAC", "SPR"}),
            ("ranking_finish_rate", 4, {"RAC"}),
            ("ranking_pole_positions", 2, {"Q"}),
            ("ranking_points_efficiency", 8, {"FP", "RAC", "SPR", "Q"}),
        ):
            app.selectbox(key="pilot_ranking").set_value(translator(metric)).run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            records = next(table.value for table in app.dataframe if "session_id" in table.value)
            self.assertEqual(len(records), count)
            self.assertEqual(set(records["session_type"]), types)
        app.selectbox(key="pilot_ranking").set_value(translator("ranking_finish_rate")).run()
        app.selectbox(key="pilot_source_records").set_value("membership").run()
        records = next(table.value for table in app.dataframe if "session_id" in table.value)
        self.assertEqual(len(records), 8)
        self.assertEqual(int(records["metric_input"].sum()), 4)
        self.assertEqual(int(records["points_input"].sum()), 5)
        self.assertEqual(records.loc[records["first_year_input"], "rider_id"].tolist(), ["fp-only"])
        app.selectbox(key="pilot_source_group").set_value(it).run()
        self.assertFalse(app.error)
        records = next(table.value for table in app.dataframe if "session_id" in table.value)
        self.assertEqual(records["rider_id"].tolist(), ["it-only"])
        app.selectbox(key="pilot_source_group").set_value(unknown).run()
        self.assertFalse(app.error)
        records = next(table.value for table in app.dataframe if "session_id" in table.value)
        self.assertEqual(records["rider_id"].tolist(), ["null-only"])
        source_call = next(call for call in reversed(self.read_sql.call_args_list)
                           if "g.rider_group_id" in call.args[0] and "FROM classifications c" in call.args[0])
        self.assertEqual(source_call.kwargs["params"], [unknown, "Alice", None])
        self.assertIn("r.nationality IS NULL AND g.nationality IS NULL", source_call.args[0])

    def test_pilot_ranking_source_page_two_keeps_metric_group_and_exact_classification_return(self):
        self.read_sql.side_effect = lambda sql, conn=None, params=None: sample_pilot_ranking_query(
            sql, conn, params, padded=True)
        app = self.start_app()
        app.session_state["selected_view_nav_riders"] = "viz_rankings"
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        ranking = get_translator("en")("ranking_total_points")
        app.selectbox(key="pilot_ranking").set_value(ranking).run()
        group = "pilot-group:" + json.dumps(["Alice", "ES"])
        app.selectbox(key="pilot_source_group").set_value(group).run()
        self.assertFalse(app.error)
        self.assertEqual(len(next(table.value for table in app.dataframe if "session_id" in table.value)), 50)
        app.number_input(key="pilot_source_destination_page").set_value(2).run()
        records = next(table.value for table in app.dataframe if "session_id" in table.value)
        self.assertEqual(len(records), 2)
        record = ("por-race", "a")
        app.selectbox(key="pilot_source_destination").set_value(record).run()
        app.button(key="pilot_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["a"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="pilot_ranking").value, ranking)
        self.assertEqual(app.selectbox(key="pilot_source_group").value, group)
        self.assertEqual(app.selectbox(key="pilot_source_records").value, "metric")
        self.assertEqual(app.number_input(key="pilot_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="pilot_source_destination").value, record)

    def test_pilot_ranking_title_inputs_have_independent_pages_and_edition_return(self):
        self.read_sql.side_effect = lambda sql, conn=None, params=None: sample_pilot_ranking_query(
            sql, conn, params, title_count=51)
        app = self.start_app()
        app.session_state["selected_view_nav_riders"] = "viz_rankings"
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        group = "pilot-group:" + json.dumps(["Alice", "ES"])
        app.selectbox(key="pilot_source_group").set_value(group).run()
        self.assertFalse(app.error)
        titles = next(table.value for table in app.dataframe if "source_url" in table.value)
        self.assertEqual(len(titles), 50)
        self.assertEqual(set(titles["nationality"]), {"IT"})
        app.number_input(key="pilot_title_source_destination_page").set_value(2).run()
        titles = next(table.value for table in app.dataframe if "source_url" in table.value)
        self.assertEqual(displayed_years(titles["season_year"]).tolist(), [2026])
        record = (2026, "MotoGP", "title-only")
        number = next(item for item in app.number_input
                      if item.key.startswith("pilot_title_source_destination_row_lookup_"))
        number.set_value(51).run()
        next(item for item in app.button
             if item.key.startswith("pilot_title_source_destination_row_lookup_open_")).click().run()
        self.assertEqual(app.selectbox(key="pilot_title_source_destination").value, record)
        app.button(key="pilot_title_source_open").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["_championship_class"], "MotoGP")
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="pilot_source_group").value, group)
        self.assertEqual(app.number_input(key="pilot_title_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="pilot_title_source_destination").value, record)

    def test_pilot_ranking_chart_selection_keeps_manual_group_and_rejects_partial_membership(self):
        self.read_sql.side_effect = sample_pilot_ranking_query
        app = self.start_app()
        app.session_state["selected_view_nav_riders"] = "viz_rankings"
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        es = "pilot-group:" + json.dumps(["Alice", "ES"])
        it = "pilot-group:" + json.dumps(["Alice", "IT"])
        with patch("streamlit.plotly_chart", return_value={"selection": {"points": [{"customdata": [es]}]}}):
            app.run()
            self.assertFalse(app.error)
            self.assertEqual(app.selectbox(key="pilot_source_group").value, es)
            app.selectbox(key="pilot_source_group").set_value(it).run()
            self.assertEqual(app.selectbox(key="pilot_source_group").value, it)

        def partial(sql, conn=None, params=None):
            rows = sample_pilot_ranking_query(sql, conn, params)
            return rows.iloc[1:] if "g.rider_group_id" in sql and "FROM classifications c" in sql else rows

        self.read_sql.side_effect = partial
        app.selectbox(key="pilot_source_group").set_value(es).run()
        self.assertFalse(app.exception)
        self.assertTrue(app.error)
        self.assertIn("membership count", app.error[0].value)
        self.assertFalse(any(button.key == "pilot_source_destination_open" for button in app.button))

    def test_career_comparison_annual_inputs_preserve_qualifying_denominators_and_return(self):
        self.read_sql.side_effect = sample_career_comparison_query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.session_state["_view_filters"] = {
            "viz_crossyear": {"cross_analysis": get_translator("en")("cross_rider_career")}
        }
        app.selectbox(key="nav_group").set_value("nav_history").run()
        group = "career-season:" + json.dumps([2025, "Alice"])
        app.selectbox(key="career_source_group").set_value(group).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        records = next(table.value for table in app.dataframe if "session_id" in table.value)
        self.assertEqual(set(records["points"]), {25, 0})
        self.assertEqual(set(records["session_type"]), {"RAC"})
        self.assertTrue(any("q-a" in caption.value and "q-b" in caption.value for caption in app.caption))
        t = get_translator("en")
        for metric, count, types in [
            ("points_pct", 2, {"RAC"}), ("wins", 1, {"RAC"}),
            ("ranking_win_rate", 2, {"RAC"}), ("podiums", 1, {"RAC"}), ("poles", 2, {"Q"}),
        ]:
            app.selectbox(key="career_metric").set_value(t(metric)).run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            records = next(table.value for table in app.dataframe if "session_id" in table.value)
            self.assertEqual(len(records), count)
            self.assertEqual(set(records["session_type"]), types)
            if metric == "poles":
                self.assertEqual(records["session_number"].tolist(), [2, 2])
                self.assertEqual(records["points"].dropna().tolist(), [999])
                self.assertEqual(records["position"].tolist(), [1, 2])
            if metric == "ranking_win_rate":
                self.assertIn("NOTSTARTED", records["status"].tolist())
        q_only = "career-season:" + json.dumps([2024, "Bob"])
        app.selectbox(key="career_metric").set_value(t("points")).run()
        app.selectbox(key="career_source_group").set_value(q_only).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        records = next(table.value for table in app.dataframe if "session_id" in table.value)
        self.assertTrue(records.empty)
        self.assertTrue(any("q-b" in caption.value for caption in app.caption))
        app.selectbox(key="career_source_records").set_value("membership").run()
        records = next(table.value for table in app.dataframe if "session_id" in table.value)
        self.assertEqual(records["session_id"].tolist(), ["q-only"])
        self.assertEqual(records["points"].tolist(), [999])
        self.assertFalse(records["metric_input"].any())
        app.selectbox(key="career_source_records").set_value("metric").run()
        missing = "career-season:" + json.dumps([2026, "Bob"])
        app.selectbox(key="career_source_group").set_value(missing).run()
        records = next(table.value for table in app.dataframe if "session_id" in table.value)
        self.assertTrue(records["points"].isna().all())
        group = "career-season:" + json.dumps([2026, "Alice"])
        app.selectbox(key="career_source_group").set_value(group).run()
        app.selectbox(key="cum_m").set_value(t("points")).run()
        app.selectbox(key="career_source_destination").set_value(("por-race", "a")).run()
        app.button(key="career_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["a"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.warning)
        self.assertEqual(app.multiselect(key="career_riders").value, ["Alice", "Bob"])
        self.assertEqual(app.selectbox(key="career_metric").value, t("points"))
        self.assertEqual(app.selectbox(key="cum_m").value, t("points"))
        self.assertEqual(app.selectbox(key="career_source_mode").value, "annual")
        self.assertEqual(app.selectbox(key="career_source_group").value, group)
        self.assertEqual(app.selectbox(key="career_source_destination").value, ("por-race", "a"))
        calls = [call for call in self.read_sql.call_args_list if "g.rider_season_group_id" in call.args[0]]
        self.assertTrue(all("IN ('RAC','SPR','Q')" in call.args[0] for call in calls))
        self.assertTrue(all("s.session_number" in call.args[0] for call in calls))
        self.assertIn([group, "Alice", 2026], [call.kwargs["params"] for call in calls])

    def test_career_comparison_cumulative_markers_keep_complete_prefix_pages_and_missing_totals(self):
        def query(sql, conn=None, params=None):
            rows = sample_career_comparison_query(sql, conn, params)
            if "AS qualifying_entries" in sql and "AS pts" in sql:
                alice = rows["rider"].eq("Alice") & rows["season_year"].eq(2025)
                rows.loc[alice, ["races", "source_count", "point_count"]] = [52, 55, 52]
            if "g.rider_season_group_id" in sql and params[1:] == ["Alice", 2025]:
                original = rows[rows["session_id"].eq("2025-dns")].iloc[0].to_dict()
                rows = pd.concat([rows, pd.DataFrame([
                    dict(original, session_id=f"early-{index:03d}") for index in range(1, 51)
                ])], ignore_index=True)
            return rows

        self.read_sql.side_effect = query
        native_plotly = st.plotly_chart
        group = "career-season:" + json.dumps([2026, "Alice"])

        def selected_chart(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if kwargs.get("key", "").startswith("career_cumulative_"):
                if kwargs["key"].endswith("cum_pts"):
                    alice = next(trace for trace in figure.data if trace.name == "Alice")
                    self.assertEqual(list(alice.y), [25, 62])
                    bob = next(trace for trace in figure.data if trace.name == "Bob")
                    self.assertTrue(pd.isna(bob.y).all())
                return {"selection": {"points": [{"customdata": [group]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=selected_chart):
            app = self.start_app()
            app.session_state["selected_view_nav_history"] = "viz_crossyear"
            app.session_state["_view_filters"] = {
                "viz_crossyear": {"cross_analysis": get_translator("en")("cross_rider_career")}
            }
            app.selectbox(key="nav_group").set_value("nav_history").run()
            t = get_translator("en")
            app.selectbox(key="cum_m").set_value(t("points")).run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertEqual(app.selectbox(key="career_source_group").value, group)
            self.assertEqual(app.selectbox(key="career_source_mode").value, "cumulative")
            records = next(table.value for table in app.dataframe if "session_id" in table.value)
            self.assertEqual(len(records), 50)
            self.assertEqual(set(displayed_years(records["season_year"])), {2025})
            app.number_input(key="career_source_destination_page").set_value(2).run()
            records = next(table.value for table in app.dataframe if "session_id" in table.value)
            self.assertEqual(len(records), 4)
            self.assertEqual(records["points"].sum(), 37)
            self.assertEqual(set(displayed_years(records["season_year"])), {2025, 2026})
            app.selectbox(key="career_source_destination").set_value(("por-race", "a")).run()
            app.button(key="career_source_destination_open").click().run()
            self.assertFalse(app.exception)
            app.button(key="return_to_report").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.number_input(key="career_source_destination_page").value, 2)
            self.assertEqual(app.selectbox(key="career_source_destination").value, ("por-race", "a"))
            self.assertEqual(app.selectbox(key="career_source_mode").value, "cumulative")
            self.assertEqual(app.selectbox(key="career_source_group").value, group)
            bob = "career-season:" + json.dumps([2026, "Bob"])
            app.selectbox(key="career_source_group").set_value(bob).run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertEqual(app.selectbox(key="career_source_group").value, bob)
            records = next(table.value for table in app.dataframe if "session_id" in table.value)
            self.assertEqual(len(records), 2)
            self.assertEqual(records["points"].isna().sum(), 1)
            self.assertTrue(any("q-b" in caption.value for caption in app.caption))
            app.selectbox(key="career_source_records").set_value("membership").run()
            records = next(table.value for table in app.dataframe if "session_id" in table.value)
            self.assertEqual(len(records), 3)
            q_only = records[records["session_id"].eq("q-only")]
            self.assertEqual(displayed_years(q_only["season_year"]).tolist(), [2024])
            self.assertFalse(q_only["metric_input"].any())
            self.assertEqual(records["metric_input"].sum(), 2)

    def test_top_rider_sources_preserve_sql_alias_membership_metrics_and_exact_return(self):
        self.read_sql.side_effect = sample_top_rider_query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.session_state["_view_filters"] = {
            "viz_crossyear": {"cross_analysis": get_translator("en")("cross_top_riders")}
        }
        app.selectbox(key="nav_group").set_value("nav_history").run()
        group = "rider-season:" + json.dumps([2026, "Alice"])
        app.selectbox(key="top_source_group").set_value(group).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        records = next(table.value for table in app.dataframe if "session_id" in table.value)
        self.assertEqual(records["points"].tolist(), [25, 12])
        self.assertEqual(set(records["rider_id"]), {"a", "b"})
        self.assertEqual(set(records["rider"]), {"Alice", "ALICE "})
        call = next(call for call in self.read_sql.call_args_list if "g.rider_season_group_id" in call.args[0])
        self.assertEqual(call.kwargs["params"], [group, "Alice", 2026])
        self.assertIn("JOIN (VALUES", call.args[0])
        self.assertNotIn("c.points > 0", call.args[0])
        for metric in ("wins", "podiums"):
            app.selectbox(key="top_source_metric").set_value(metric).run()
            self.assertFalse(app.exception)
            records = next(table.value for table in app.dataframe if "session_id" in table.value)
            self.assertEqual(records["session_type"].tolist(), ["RAC"])
            self.assertEqual(records["rider_id"].tolist(), ["a"])
        app.selectbox(key="top_source_metric").set_value("efficiency").run()
        app.selectbox(key="top_source_destination").set_value(("por-race", "a")).run()
        app.button(key="top_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["a"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="top_source_group").value, group)
        self.assertEqual(app.selectbox(key="top_source_metric").value, "efficiency")
        self.assertEqual(app.selectbox(key="top_source_destination").value, ("por-race", "a"))

    def test_top_rider_chart_group_selection_keeps_manual_choice_and_rejects_partial_sources(self):
        incomplete = False

        def query(sql, conn=None, params=None):
            rows = sample_top_rider_query(sql, conn, params)
            if "g.rider_season_group_id" in sql and incomplete:
                rows = rows[rows["session_type"].ne("SPR")]
            return rows

        self.read_sql.side_effect = query
        native_plotly = st.plotly_chart
        group = "rider-season:" + json.dumps([2026, "Alice"])

        def selected_chart(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if kwargs.get("key", "").startswith("top_efficiency_"):
                self.assertTrue(any(group in list(trace.customdata[:, 0]) for trace in figure.data))
                return {"selection": {"points": [{"customdata": [group]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=selected_chart):
            app = self.start_app()
            app.session_state["selected_view_nav_history"] = "viz_crossyear"
            app.session_state["_view_filters"] = {
                "viz_crossyear": {"cross_analysis": get_translator("en")("cross_top_riders")}
            }
            app.selectbox(key="nav_group").set_value("nav_history").run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertEqual(app.selectbox(key="top_source_group").value, group)
            bob = "rider-season:" + json.dumps([2026, "Bob"])
            app.selectbox(key="top_source_group").set_value(bob).run()
            self.assertEqual(app.selectbox(key="top_source_group").value, bob)
            records = next(table.value for table in app.dataframe if "session_id" in table.value)
            self.assertEqual(records["points"].tolist(), [0])
            app.selectbox(key="top_source_group").set_value(group).run()
            incomplete = True
            st.cache_data.clear()
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(any("COUNT" in error.value for error in app.error))
            self.assertFalse(any(widget.key == "top_source_destination" for widget in app.selectbox))

    def test_top_rider_source_pages_keep_full_entry_counts_and_page_two_return(self):
        def query(sql, conn=None, params=None):
            rows = sample_top_rider_query(sql, conn, params)
            if "AS total_pts" in sql and "r.full_name AS rider" in sql:
                alice = rows["rider"].eq("Alice")
                rows.loc[alice, ["total_pts", "race_pts", "races", "wins", "podiums",
                                 "source_count", "point_count"]] = [1287, 1275, 51, 51, 51, 52, 52]
            if "g.rider_season_group_id" in sql and params[1] == "Alice":
                original = rows[rows["session_type"].eq("RAC")].iloc[0].to_dict()
                rows = pd.concat([rows, pd.DataFrame([
                    dict(original, session_id=f"early-{index:03d}") for index in range(1, 51)
                ])], ignore_index=True)
            return rows

        self.read_sql.side_effect = query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.session_state["_view_filters"] = {
            "viz_crossyear": {"cross_analysis": get_translator("en")("cross_top_riders")}
        }
        app.selectbox(key="nav_group").set_value("nav_history").run()
        group = "rider-season:" + json.dumps([2026, "Alice"])
        app.selectbox(key="top_source_group").set_value(group).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        records = next(table.value for table in app.dataframe if "session_id" in table.value)
        self.assertEqual(len(records), 50)
        self.assertEqual(records["points"].sum(), 1250)
        app.number_input(key="top_source_destination_page").set_value(2).run()
        records = next(table.value for table in app.dataframe if "session_id" in table.value)
        self.assertEqual(records["points"].tolist(), [25, 12])
        app.selectbox(key="top_source_destination").set_value(("por-race", "a")).run()
        app.button(key="top_source_destination_open").click().run()
        self.assertFalse(app.exception)
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.number_input(key="top_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="top_source_group").value, group)
        self.assertEqual(app.selectbox(key="top_source_destination").value, ("por-race", "a"))
        self.assertEqual(len(next(table.value for table in app.dataframe if "session_id" in table.value)), 2)

    def test_home_title_point_uses_complete_prefix_and_retains_exact_return(self):
        self.read_sql.side_effect = sample_championship_query
        native_plotly = st.plotly_chart

        def select_home_point(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if str(kwargs.get("key", "")).startswith("home_championship_progress_"):
                return {"selection": {"points": [{"customdata": [
                    json.dumps(["Shared Name", json.dumps("USA")]),
                ]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=select_home_point):
            app = self.start_app()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertEqual(app.selectbox(key="home_championship_source_rider").value, "Shared Name")
            records = next(table.value for table in app.dataframe if "championship_input_group_id" in table.value)
            self.assertEqual(len(records), 5)
            self.assertEqual(set(records["rider_id"]), {"a", "b"})
            self.assertIn(0, records["points"].tolist())
            app.selectbox(key="home_championship_source_gp").set_value(json.dumps("POR")).run()
            self.assertEqual(app.selectbox(key="home_championship_source_gp").value, json.dumps("POR"))
            app.selectbox(key="home_championship_source_gp").set_value(json.dumps("USA")).run()
            record = ("usa-race-2", "a")
            app.selectbox(key="home_championship_source_destination").set_value(record).run()
            app.button(key="home_championship_source_destination_open").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.dataframe[0].value["points"].tolist(), [1])
            app.button(key="return_to_report").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.radio(key="home_view").value, "home_championship")
            self.assertEqual(app.selectbox(key="home_championship_source_gp").value, json.dumps("USA"))
            self.assertEqual(app.selectbox(key="home_championship_source_destination").value, record)

    def test_archive_standing_sources_keep_nonfinal_nulls_and_page_two_season_return(self):
        self.read_sql.side_effect = sample_archive_source_query
        app = self.start_app()
        app.radio(key="home_view").set_value("home_coverage").run()
        app.selectbox(key="archive_source_class").set_value("MotoGP").run()
        app.selectbox(key="archive_source_year").set_value(2026).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        records = next(table.value for table in app.dataframe if "source_json" in table.value)
        self.assertEqual(len(records), 50)
        app.number_input(key="archive_source_destination_page").set_value(2).run()
        records = next(table.value for table in app.dataframe if "source_json" in table.value)
        self.assertEqual(len(records), 2)
        self.assertFalse(records.iloc[-1]["is_final"])
        self.assertTrue(pd.isna(records.iloc[-1]["points"]))
        identity = (2026, "MotoGP", "stored-051")
        app.selectbox(key="archive_source_destination").set_value(identity).run()
        app.button(key="archive_source_open_season").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="view_nav_season").value, "viz_championship")
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="home_view").value, "home_coverage")
        self.assertEqual(app.number_input(key="archive_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="archive_source_destination").value, identity)

    def test_archive_lap_and_sector_cells_preserve_raw_filters_and_empty_year(self):
        self.read_sql.side_effect = sample_archive_source_query
        app = self.start_app()
        app.radio(key="home_view").set_value("home_coverage").run()
        app.selectbox(key="archive_source_class").set_value("MotoGP").run()
        app.selectbox(key="archive_source_year").set_value(2026).run()
        app.radio(key="archive_availability_metric").set_value("laps").run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        rows = next(table.value for table in app.dataframe if "lap_number" in table.value)
        self.assertEqual(len(rows), 50)
        self.assertIn("bad", rows["lap_time"].tolist())
        self.assertIn(0.0, rows["speed_kmh"].tolist())
        app.radio(key="archive_availability_metric").set_value("sectors").run()
        rows = next(table.value for table in app.dataframe if "lap_number" in table.value)
        self.assertEqual(len(rows), 2)
        self.assertTrue(rows["is_pit"].all())
        self.assertTrue(rows[["t1", "t2", "t3", "t4"]].notna().all(axis=None))
        self.assertEqual(rows["lap_time"].isna().sum(), 1)
        app.selectbox(key="archive_source_year").set_value(2025).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertTrue(next(table.value for table in app.dataframe if "lap_number" in table.value).empty)

    def test_archive_sector_lap_actions_return_to_exact_cell_and_raw_identity(self):
        self.read_sql.side_effect = sample_archive_source_query
        app = self.start_app()
        app.radio(key="home_view").set_value("home_coverage").run()
        app.radio(key="archive_availability_metric").set_value("sectors").run()
        app.selectbox(key="archive_source_class").set_value("MotoGP").run()
        app.selectbox(key="archive_source_year").set_value(2026).run()
        identity = ("jerez-race", "sample-rider-1", 27)
        app.selectbox(key="archive_source_lap").set_value(identity).run()
        app.button(key="archive_source_lap_record_open").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["sample-rider-1"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="archive_availability_metric").value, "sectors")
        self.assertEqual(app.selectbox(key="archive_source_class").value, "MotoGP")
        self.assertEqual(app.selectbox(key="archive_source_year").value, 2026)
        self.assertEqual(app.selectbox(key="archive_source_lap").value, identity)
        app.button(key="archive_source_lap_record_circuit").click().run()
        self.assertFalse(app.exception)
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="home_view").value, "home_coverage")
        self.assertEqual(app.selectbox(key="archive_source_lap").value, identity)

    def test_archive_classification_sources_open_exact_missing_point_row(self):
        self.read_sql.side_effect = sample_archive_source_query
        app = self.start_app()
        app.radio(key="home_view").set_value("home_coverage").run()
        app.radio(key="archive_availability_metric").set_value("classifications").run()
        app.selectbox(key="archive_source_class").set_value("MotoGP").run()
        app.selectbox(key="archive_source_year").set_value(2026).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        record = ("por-race", "sample-rider-2")
        app.selectbox(key="archive_source_destination").set_value(record).run()
        app.button(key="archive_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["sample-rider-2"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="archive_source_destination").value, record)
        self.assertEqual(app.radio(key="archive_availability_metric").value, "classifications")

    def test_championship_sources_preserve_prefix_rider_ids_restarted_sessions_and_top_n_return(self):
        self.read_sql.side_effect = sample_championship_query
        app = self.start_app()
        app.button(key="home_open_championship").click().run()
        app.slider(key="championship_top_n").set_value(5).run()
        app.selectbox(key="championship_source_rider").set_value("Shared Name").run()
        app.selectbox(key="championship_source_gp").set_value(json.dumps("USA")).run()
        self.assertFalse(app.exception)
        records = next(table.value for table in app.dataframe
                       if "championship_input_group_id" in table.value.columns)
        self.assertEqual(len(records), 5)
        self.assertEqual(set(records["rider_id"]), {"a", "b"})
        self.assertEqual(set(records["session_id"]),
                         {"por-race", "por-sprint", "usa-race-1", "usa-race-2"})
        self.assertIn(0, records["points"].tolist())
        points = next(table.value for table in app.dataframe if "rider_ids" in table.value.columns)
        self.assertEqual(points["points"].tolist(), [41])
        app.selectbox(key="championship_source_destination").set_value(("usa-race-2", "a")).run()
        app.button(key="championship_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["points"].tolist(), [1])
        self.assertTrue(any(
            "SELECT c.position" in call.args[0] and call.kwargs["params"] == [2026, "usa-race-2"]
            for call in self.read_sql.call_args_list
        ))
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.slider(key="championship_top_n").value, 5)
        self.assertFalse(app.warning)
        self.assertEqual(app.selectbox(key="championship_source_gp").value, json.dumps("USA"))
        self.assertEqual(app.selectbox(key="championship_source_rider").value, "Shared Name")
        self.assertEqual(app.selectbox(key="championship_source_destination").value, ("usa-race-2", "a"))

    def test_championship_rank_selection_uses_all_name_groups_and_validates_complete_zero_inputs(self):
        incomplete = False
        def query(sql, conn=None, params=None):
            rows = sample_championship_query(sql, conn, params)
            if incomplete and "g.championship_input_group_id" in sql:
                rows = rows[rows["points"].ne(0)]
            return rows
        self.read_sql.side_effect = query
        native_plotly = st.plotly_chart
        def selected_chart(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if kwargs.get("key", "").startswith("championship_positions_"):
                return {"selection": {"points": [{"customdata": [
                    json.dumps(["Shared Name", json.dumps("USA")]),
                ]}]}}
            return result
        with patch("streamlit.plotly_chart", side_effect=selected_chart):
            app = self.start_app()
            app.button(key="home_open_championship").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="championship_source_metric").value, "rank_comparison")
            records = next(table.value for table in app.dataframe
                           if "championship_input_group_id" in table.value.columns)
            self.assertEqual(len(records), 8)
            self.assertEqual(set(records["rider_id"]), {"a", "b", "c"})
            incomplete = True
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(any("COUNT" in error.value for error in app.error))
            self.assertFalse(any(widget.key == "championship_source_destination" for widget in app.selectbox))

    def test_cross_bump_rank_sources_keep_all_groups_and_allow_manual_prefix_browsing(self):
        self.read_sql.side_effect = sample_championship_query
        native_plotly = st.plotly_chart

        def select_rank(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if str(kwargs.get("key", "")).startswith("cross_bump_positions_"):
                return {"selection": {"points": [{"customdata": [
                    json.dumps(["Shared Name", json.dumps("USA")]),
                ]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=select_rank):
            app = self.start_app()
            app.session_state["selected_view_nav_history"] = "viz_crossyear"
            app.session_state["_view_filters"] = {
                "viz_crossyear": {"cross_analysis": get_translator("en")("cross_bump_chart")},
            }
            app.selectbox(key="nav_group").set_value("nav_history").run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertEqual(app.selectbox(key="bump_source_metric").value, "rank_comparison")
            records = next(table.value for table in app.dataframe if "championship_input_group_id" in table.value)
            self.assertEqual(len(records), 8)
            self.assertEqual(set(records["rider_id"]), {"a", "b", "c"})
            self.assertIn(-1, records["points"].tolist())
            self.assertIn(0, records["points"].tolist())
            app.selectbox(key="bump_source_metric").set_value("rider_points").run()
            self.assertEqual(app.selectbox(key="bump_source_metric").value, "rider_points")
            records = next(table.value for table in app.dataframe if "championship_input_group_id" in table.value)
            self.assertEqual(len(records), 5)
            self.assertEqual(set(records["rider_id"]), {"a", "b"})
            app.selectbox(key="bump_source_gp").set_value(json.dumps("POR")).run()
            self.assertEqual(app.selectbox(key="bump_source_gp").value, json.dumps("POR"))
            records = next(table.value for table in app.dataframe if "championship_input_group_id" in table.value)
            self.assertEqual(len(records), 3)

    def test_cross_bump_rank_page_two_actions_preserve_top_n_and_exact_return(self):
        def query(sql, conn=None, params=None):
            rows = sample_championship_query(sql, conn, params)
            if "SELECT event_id, circuit_name, circuit_place, country_name" in sql:
                return pd.DataFrame([dict(
                    event_id="usa", circuit_name="Sample Circuit", circuit_place="Sample City",
                    country_name="Sample Country", season_year=2026,
                )])
            if "SELECT e.circuit_name, e.short_name" in sql:
                rows = rows[rows["season_year"].eq(2026)].copy()
                rows["circuit_name"] = "Sample Circuit"
                rows["circuit_place"] = "Sample City"
                rows["session_id"] = "usa-race-2"
            if "SUM(cl.points) AS race_pts" in sql:
                rows.loc[rows["rider_id"].eq("a") & rows["short_name"].eq("USA"), "source_count"] += 51
            if "g.championship_input_group_id" in sql:
                group = rows[rows["rider_id"].eq("a") & rows["short_name"].eq("USA")]
                if not group.empty:
                    template = group.iloc[0].to_dict()
                    rows = pd.concat([rows, pd.DataFrame([
                        {**template, "session_id": f"usa-extra-{index:03d}", "points": 0}
                        for index in range(51)
                    ])], ignore_index=True)
            return rows

        self.read_sql.side_effect = query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.session_state["_view_filters"] = {
            "viz_crossyear": {"cross_analysis": get_translator("en")("cross_bump_chart")},
        }
        app.selectbox(key="nav_group").set_value("nav_history").run()
        app.slider(key="bump_n").set_value(5).run()
        app.selectbox(key="bump_source_rider").set_value("Shared Name").run()
        app.selectbox(key="bump_source_gp").set_value(json.dumps("USA")).run()
        app.selectbox(key="bump_source_metric").set_value("rank_comparison").run()
        app.number_input(key="bump_source_destination_page").set_value(2).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        records = next(table.value for table in app.dataframe if "championship_input_group_id" in table.value)
        self.assertEqual(len(records), 9)
        record = ("usa-race-2", "a")
        app.selectbox(key="bump_source_destination").set_value(record).run()
        app.button(key="bump_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.dataframe[0].value["points"].tolist(), [1])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.slider(key="bump_n").value, 5)
        self.assertEqual(app.selectbox(key="bump_source_metric").value, "rank_comparison")
        self.assertEqual(app.number_input(key="bump_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="bump_source_destination").value, record)
        app.button(key="bump_source_destination_circuit").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error, [error.value for error in app.error])
        self.assertEqual(app.selectbox(key="circuit_selection").value, circuit_key("Sample Circuit", "Sample City"))
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.number_input(key="bump_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="bump_source_destination").value, record)

    def test_competitiveness_sources_preserve_name_counts_and_full_gap_inputs(self):
        self.read_sql.side_effect = sample_competitiveness_query
        native_plotly = st.plotly_chart

        def select_gap(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if str(kwargs.get("key", "")).startswith("cross_competitiveness_gaps_"):
                return {"selection": {"points": [{"customdata": [json.dumps(["2026", "gap_p2"])]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=select_gap):
            app = self.start_app()
            app.session_state["selected_view_nav_history"] = "viz_crossyear"
            app.session_state["_view_filters"] = {
                "viz_crossyear": {"cross_analysis": get_translator("en")("cross_race_competitiveness")},
            }
            app.selectbox(key="nav_group").set_value("nav_history").run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            summary = app.dataframe[0].value
            self.assertEqual(summary["Races"].tolist(), [2])
            self.assertEqual(summary["Different Winners"].tolist(), [1])
            self.assertEqual(summary["Avg Gap to P2 (s)"].tolist(), [0.5])
            records = app.dataframe[1].value
            self.assertEqual(len(records), 6)
            self.assertEqual(records["winner_input"].sum(), 2)
            self.assertEqual(records["metric_input"].sum(), 2)
            self.assertEqual(records.loc[records["metric_input"], "gap_sec"].tolist(), [0, 1])
            self.assertTrue(records["points"].isna().all())
            self.assertEqual(records["gap_p3_input"].sum(), 0)
            app.selectbox(key="competitiveness_source_metric").set_value("winners").run()
            self.assertEqual(app.selectbox(key="competitiveness_source_metric").value, "winners")
            self.assertEqual(app.dataframe[1].value["metric_input"].sum(), 2)
            self.assertEqual(len(app.dataframe[1].value), 6)

    def test_competitiveness_page_two_exact_classification_and_circuit_return(self):
        def query(sql, conn=None, params=None):
            rows = sample_competitiveness_query(sql, conn, params)
            if "c.position, c.gap_first, e.event_id" in sql:
                template = rows.iloc[0].to_dict()
                rows = pd.concat([rows, pd.DataFrame([
                    {**template, "session_id": f"early-{index:03d}"} for index in range(51)
                ])], ignore_index=True)
            return rows

        self.read_sql.side_effect = query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.session_state["_view_filters"] = {
            "viz_crossyear": {"cross_analysis": get_translator("en")("cross_race_competitiveness")},
        }
        app.selectbox(key="nav_group").set_value("nav_history").run()
        app.selectbox(key="competitiveness_source_year").set_value(2026).run()
        app.selectbox(key="competitiveness_source_metric").set_value("gap_p5").run()
        app.number_input(key="competitiveness_source_destination_page").set_value(2).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(len(app.dataframe[1].value), 7)
        record = ("usa-race-2", "c")
        app.selectbox(key="competitiveness_source_destination").set_value(record).run()
        app.button(key="competitiveness_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="competitiveness_source_metric").value, "gap_p5")
        self.assertEqual(app.number_input(key="competitiveness_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="competitiveness_source_destination").value, record)
        app.button(key="competitiveness_source_destination_circuit").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.selectbox(key="circuit_selection").value, circuit_key("Sample Circuit", "Sample City"))
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.number_input(key="competitiveness_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="competitiveness_source_destination").value, record)

    def test_gain_sources_keep_full_eligibility_missing_finishes_and_annual_mean_inputs(self):
        self.read_sql.side_effect = sample_gain_query
        native_plotly = st.plotly_chart

        def select_rider(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if str(kwargs.get("key", "")).startswith("cross_gain_riders_"):
                return {"selection": {"points": [{"customdata": [json.dumps(["rider", "Shared Name"])]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=select_rider):
            app = self.start_app()
            app.session_state["selected_view_nav_history"] = "viz_crossyear"
            app.session_state["_view_filters"] = {
                "viz_crossyear": {"cross_analysis": get_translator("en")("cross_qualifying_race")},
            }
            app.selectbox(key="nav_group").set_value("nav_history").run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            records = app.dataframe[0].value
            self.assertEqual(len(records), 40)
            self.assertEqual(set(records["rider_id"]), {"a", "b"})
            self.assertEqual(records["gain_input"].sum(), 20)
            self.assertEqual(records["density_input"].sum(), 20)
            self.assertEqual(records["finish_pos"].isna().sum(), 20)
            self.assertTrue(records["eligible_rider_input"].all())
            app.selectbox(key="gain_source_group").set_value(
                json.dumps(["year", "2026", "Shared Name"]),
            ).run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.dataframe[0].value), 40)
            app.selectbox(key="gain_source_group").set_value("all").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="gain_source_group").value, "all")
            self.assertEqual(len(app.dataframe[0].value), 50)
            self.assertTrue(any("60" in item.value for item in app.caption))

    def test_gain_all_inputs_keep_page_two_and_exact_missing_finish_record_return(self):
        self.read_sql.side_effect = sample_gain_query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.session_state["_view_filters"] = {
            "viz_crossyear": {"cross_analysis": get_translator("en")("cross_qualifying_race")},
        }
        app.selectbox(key="nav_group").set_value("nav_history").run()
        app.selectbox(key="gain_source_group").set_value("all").run()
        app.number_input(key="gain_source_destination_page").set_value(2).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(len(app.dataframe[0].value), 10)
        record = ("por-race", "b")
        app.selectbox(key="gain_source_destination").set_value(record).run()
        app.button(key="gain_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["b"])
        self.assertTrue(app.dataframe[0].value["points"].isna().all())
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="gain_source_group").value, "all")
        self.assertEqual(app.number_input(key="gain_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="gain_source_destination").value, record)

    def test_pole_sources_keep_sql_name_constructor_groups_and_unfinished_inputs(self):
        self.read_sql.side_effect = sample_pole_query
        native_plotly = st.plotly_chart

        def select_constructor(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if str(kwargs.get("key", "")).startswith("cross_pole_constructors_"):
                return {"selection": {"points": [{"customdata": [
                    "constructor:" + json.dumps(["2026", "Ducati"]),
                ]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=select_constructor):
            app = self.start_app()
            app.session_state["selected_view_nav_history"] = "viz_crossyear"
            app.session_state["_view_filters"] = {
                "viz_crossyear": {"cross_analysis": get_translator("en")("cross_pole_stats")},
            }
            app.selectbox(key="nav_group").set_value("nav_history").run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            records = app.dataframe[1].value
            self.assertEqual(len(records), 3)
            self.assertEqual(set(records["rider_id"]), {"a", "b", "c"})
            self.assertIn("SHARED NAME", records["rider"].tolist())
            app.selectbox(key="pole_source_group").set_value(json.dumps([2026, "Shared Name", None])).run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.dataframe[1].value), 1)
            app.selectbox(key="pole_source_destination").set_value(("q-null", "a")).run()
            self.assertTrue(app.button(key="pole_source_destination_open").disabled)
            app.selectbox(key="pole_source_group").set_value("all").run()
            self.assertEqual(len(app.dataframe[1].value), 5)
            self.assertEqual(app.selectbox(key="pole_source_group").value, "all")

    def test_pole_sources_page_two_exact_q2_return_and_partial_count_rejection(self):
        incomplete = False

        def query(sql, conn=None, params=None):
            rows = sample_pole_query(sql, conn, params)
            if "COUNT(*) AS poles" in sql:
                rows.loc[rows["rider"].eq("Shared Name") & rows["constructor"].eq("Ducati"), "poles"] += 51
            if "SELECT g.pole_group_id" in sql:
                members = rows[rows["rider_id"].eq("a") & rows["constructor"].eq("Ducati")]
                if not members.empty:
                    template = members.iloc[0].to_dict()
                    rows = pd.concat([rows, pd.DataFrame([
                        {**template, "session_id": f"aaa-{index:03d}"} for index in range(51)
                    ])], ignore_index=True)
                if incomplete:
                    rows = rows[rows["session_id"].ne("q-restart")]
            return rows

        self.read_sql.side_effect = query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.session_state["_view_filters"] = {
            "viz_crossyear": {"cross_analysis": get_translator("en")("cross_pole_stats")},
        }
        app.selectbox(key="nav_group").set_value("nav_history").run()
        group = "constructor:" + json.dumps(["2026", "Ducati"])
        app.selectbox(key="pole_source_group").set_value(group).run()
        app.number_input(key="pole_source_destination_page").set_value(2).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(len(app.dataframe[1].value), 4)
        record = ("por-q2", "a")
        app.selectbox(key="pole_source_destination").set_value(record).run()
        app.button(key="pole_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.selectbox(key="sb_sess").value, "Q2")
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="pole_source_group").value, group)
        self.assertEqual(app.number_input(key="pole_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="pole_source_destination").value, record)
        incomplete = True
        app.run()
        self.assertFalse(app.exception)
        self.assertTrue(any("SQL group counts" in item.value for item in app.error))
        self.assertFalse(any(item.key == "pole_source_destination" for item in app.selectbox))

    def test_pole_source_sql_batches_keep_original_predicates_and_parameter_bound(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        helper = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                      and node.name == "load_pole_source_rows")
        calls = []

        def query(sql, params, family):
            calls.append((sql, params, family))
            return pd.DataFrame({"pole_group_id": params[::4]})

        namespace = {"pd": pd, "premier_q": query, "QUALIFYING_START": {"premier": 2013}}
        exec(compile(ast.Module(body=[helper], type_ignores=[]), "pole-helper", "exec"), namespace)
        groups = pd.DataFrame([
            dict(pole_group_id=f"group-{index}", season_year=2026, rider=f"Rider {index}",
                 constructor=None if index == 0 else "Ducati")
            for index in range(801)
        ])
        rows = namespace["load_pole_source_rows"](groups, "premier")
        self.assertEqual(len(rows), 801)
        self.assertEqual([len(params) for _, params, _ in calls], [1600, 1600, 4])
        for sql, params, family in calls:
            self.assertEqual(family, "premier")
            self.assertIn("s.session_number=2", sql)
            self.assertIn("e.season_year >= 2013", sql)
            self.assertNotIn("s.status='FINISHED'", sql)
            self.assertNotIn("c.points >", sql)
        self.assertIsNone(calls[0][1][3])

    def test_cross_pace_candidate_sql_executes_with_real_front_and_rear_tyre_columns(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        sql = next(node.value for node in ast.walk(tree) if isinstance(node, ast.Constant)
                   and isinstance(node.value, str)
                   and "s.session_id, r.full_name AS rider, c.best_lap_time, l.lap_time" in node.value)
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript("""
                CREATE TABLE events(event_id TEXT,season_year INT,date_end TEXT,circuit_name TEXT,
                    circuit_place TEXT,short_name TEXT);
                CREATE TABLE sessions(session_id TEXT,event_id TEXT,session_type TEXT,
                    session_label TEXT,status TEXT,category TEXT);
                CREATE TABLE riders(rider_id TEXT,full_name TEXT);
                CREATE TABLE classifications(session_id TEXT,rider_id TEXT,best_lap_time TEXT,
                    position INT,points REAL,status TEXT,source_kind TEXT);
                CREATE TABLE laps(session_id TEXT,rider_id TEXT,lap_number INT,lap_time TEXT,
                    t1 TEXT,t2 TEXT,t3 TEXT,t4 TEXT,speed_kmh REAL,is_pit INT,
                    front_tyre TEXT,rear_tyre TEXT);
                INSERT INTO events VALUES ('por',2026,'2026-11-22','Sample Circuit','Sample City','POR');
                INSERT INTO sessions VALUES ('race','por','RAC','Race','FINISHED','MotoGP');
                INSERT INTO riders VALUES ('a','Winner'),('b','Fallback Winner');
                INSERT INTO classifications VALUES
                    ('race','a','1:40.000',1,25,'INSTND','api'),
                    ('race','b','1:38.000',1,25,'INSTND','api');
                INSERT INTO laps VALUES
                    ('race','a',1,'1:39.000',NULL,NULL,NULL,NULL,300,0,'Slick-Medium','Slick-Soft'),
                    ('race','a',2,'1:30.000',NULL,NULL,NULL,NULL,300,1,'Slick-Soft','Slick-Soft');
            """)
            records = pd.read_sql_query(sql, db)
        self.assertEqual(len(records), 2)
        winner = records[records["rider_id"].eq("a")].iloc[0]
        self.assertEqual(winner[["front_tyre", "rear_tyre", "lap_time"]].tolist(),
                         ["Slick-Medium", "Slick-Soft", "1:39.000"])
        self.assertTrue(records.loc[records["rider_id"].eq("b"), "lap_number"].isna().all())

    def test_cross_pace_sources_keep_classification_only_fallback_without_fake_lap(self):
        self.read_sql.side_effect = sample_cross_pace_query
        native_plotly = st.plotly_chart
        group = json.dumps([
            "por-fallback", 2026, "2026-11-22", circuit_key("Sample Circuit", "Sample City"), "Fallback Winner",
        ])

        def select_fallback(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if str(kwargs.get("key", "")).startswith("cross_pace_points_"):
                self.assertEqual(sorted(float(value) for trace in figure.data for value in trace.y), [98, 99])
                return {"selection": {"points": [{"customdata": [group]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=select_fallback):
            app = self.start_app()
            app.session_state["selected_view_nav_history"] = "viz_crossyear"
            app.session_state["_view_filters"] = {
                "viz_crossyear": {"cross_analysis": get_translator("en")("cross_circuit_pace")},
            }
            app.selectbox(key="nav_group").set_value("nav_history").run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertEqual(app.selectbox(key="cross_pace_source_group").value, group)
            records = app.dataframe[0].value
            self.assertEqual(records["rider_id"].tolist(), ["b"])
            self.assertTrue(records["classification_minimum_input"].all())
            self.assertFalse(any(item.key == "cross_pace_source_lap" for item in app.selectbox))
            self.assertFalse(any("lap_number" in item.value for item in app.dataframe))

    def test_cross_pace_raw_lap_page_two_navigation_retains_exact_raw_inputs(self):
        self.read_sql.side_effect = sample_cross_pace_query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.session_state["_view_filters"] = {
            "viz_crossyear": {"cross_analysis": get_translator("en")("cross_circuit_pace")},
        }
        app.selectbox(key="nav_group").set_value("nav_history").run()
        group = json.dumps([
            "por-race", 2026, "2026-11-22", circuit_key("Sample Circuit", "Sample City"), "Winner",
        ])
        app.selectbox(key="cross_pace_source_group").set_value(group).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        laps = next(item.value for item in app.dataframe if "lap_number" in item.value)
        self.assertEqual(len(laps), 50)
        self.assertEqual(laps["lap_minimum_input"].sum(), 1)
        self.assertFalse(laps["classification_minimum_input"].any())
        app.number_input(key="cross_pace_source_lap_page").set_value(2).run()
        laps = next(item.value for item in app.dataframe if "lap_number" in item.value)
        self.assertEqual(len(laps), 4)
        self.assertTrue(laps["lap_time"].isna().any())
        self.assertEqual(laps["front_tyre"].tolist(), ["Slick-Medium"] * 4)
        self.assertEqual(laps["rear_tyre"].tolist(), ["Slick-Soft"] * 4)
        self.assertNotIn("tyre", laps)
        record = ("por-race", "a", 54)
        app.selectbox(key="cross_pace_source_lap").set_value(record).run()
        app.button(key="cross_pace_source_lap_record_open").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["a"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.number_input(key="cross_pace_source_lap_page").value, 2)
        self.assertEqual(app.selectbox(key="cross_pace_source_lap").value, record)
        app.button(key="cross_pace_source_lap_record_circuit").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.multiselect(key="pc").value, [circuit_key("Sample Circuit", "Sample City")])
        self.assertEqual(app.number_input(key="cross_pace_source_lap_page").value, 2)
        self.assertEqual(app.selectbox(key="cross_pace_source_lap").value, record)

    def test_evolution_and_nationality_sources_preserve_original_groups_points_and_full_diversity(self):
        native_plotly = st.plotly_chart
        self.read_sql.side_effect = sample_year_group_query
        cases = [
            ("cross_team_evolution", "team_evolution_source", "team", "Factory", "team_evolution_points_"),
            ("cross_constructor_evolution", "constructor_evolution_source", "constructor", "Ducati", "constructor_evolution_wins_"),
            ("cross_nationality_trends", "nationality_source", "nationality", "ESP", "nationality_diversity_"),
        ]
        for chart, key, kind, label, chart_key in cases:
            with self.subTest(chart=chart):
                selected = "year:2026" if kind == "nationality" else json.dumps([kind, 2026, label])

                def select_group(figure, **kwargs):
                    result = native_plotly(figure, **kwargs)
                    if str(kwargs.get("key", "")).startswith(chart_key):
                        return {"selection": {"points": [{"customdata": [selected]}]}}
                    return result

                with patch("streamlit.plotly_chart", side_effect=select_group):
                    app = self.start_app()
                    app.session_state["selected_view_nav_history"] = "viz_crossyear"
                    app.session_state["_view_filters"] = {
                        "viz_crossyear": {"cross_analysis": get_translator("en")(chart)},
                    }
                    app.selectbox(key="nav_group").set_value("nav_history").run()
                    self.assertFalse(app.exception)
                    self.assertFalse(app.error)
                    self.assertEqual(app.selectbox(key=f"{key}_group").value, selected)
                    records = next(item.value for item in app.dataframe if "win_input" in item.value)
                    if kind == "nationality":
                        self.assertEqual(records["source_group_id"].nunique(), 10)
                        self.assertEqual(len(records), 12)
                        self.assertTrue(records["session_type"].eq("RAC").all())
                    else:
                        self.assertEqual(len(records), 4)
                        self.assertIn(-1, records["points"].tolist())
                        self.assertEqual(records["point_input"].sum(), 3)
                        self.assertEqual(records["win_input"].sum(), 1)
                        self.assertTrue(records["source_label"].str.endswith(" ").all())
                        if kind == "team":
                            self.assertEqual(records["podium_input"].sum(), 2)
                        else:
                            self.assertEqual(records["race_entry_input"].sum(), 3)
                    app.selectbox(key=f"{key}_group").set_value("all").run()
                    self.assertEqual(app.selectbox(key=f"{key}_group").value, "all")
                    self.assertFalse(app.error)

    def test_team_evolution_source_page_two_exact_return_and_partial_group_rejection(self):
        incomplete = False

        def query(sql, conn=None, params=None):
            rows = sample_year_group_query(sql, conn, params)
            if "COALESCE(ta.canonical_name, t.team_name) AS Team" in sql and "AS total_pts" in sql:
                rows.loc[rows["Team"].eq("Factory"), "source_count"] += 51
            if "SELECT g.source_group_id" in sql:
                factory = rows[rows["source_group_id"].eq(json.dumps(["team", 2026, "Factory"]))]
                if not factory.empty:
                    template = factory.iloc[0].to_dict()
                    rows = pd.concat([rows, pd.DataFrame([
                        {**template, "session_id": f"aaa-{index:03d}", "points": 0, "position": 5}
                        for index in range(51)
                    ])], ignore_index=True)
                if incomplete:
                    rows = rows[rows["session_id"].ne("q-cancelled")]
            return rows

        self.read_sql.side_effect = query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.session_state["_view_filters"] = {
            "viz_crossyear": {"cross_analysis": get_translator("en")("cross_team_evolution")},
        }
        app.selectbox(key="nav_group").set_value("nav_history").run()
        group = json.dumps(["team", 2026, "Factory"])
        app.selectbox(key="team_evolution_source_group").set_value(group).run()
        app.number_input(key="team_evolution_source_destination_page").set_value(2).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        records = next(item.value for item in app.dataframe if "win_input" in item.value)
        self.assertEqual(len(records), 5)
        record = ("por-race", "a")
        app.selectbox(key="team_evolution_source_destination").set_value(record).run()
        app.button(key="team_evolution_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.number_input(key="team_evolution_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="team_evolution_source_destination").value, record)
        incomplete = True
        app.run()
        self.assertFalse(app.exception)
        self.assertTrue(any("SQL group counts" in item.value for item in app.error))
        self.assertFalse(any(item.key == "team_evolution_source_destination" for item in app.selectbox))

    def test_year_group_helpers_preserve_distinct_joins_partial_sum_and_complete_constructor_points(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        names = {"load_year_group_source_rows", "validate_year_group_sources"}
        helpers = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
        calls = []

        def query(sql, params, family):
            calls.append((sql, params, family))
            return pd.DataFrame({"source_group_id": params[::3]})

        namespace = {"pd": pd, "np": np, "math": __import__("math"), "premier_q": query}
        exec(compile(ast.Module(body=helpers, type_ignores=[]), "year-group-helpers", "exec"), namespace)
        parents = pd.DataFrame([
            dict(source_group_id=f"group-{index}", season_year=2026, source_label="ESP") for index in range(801)
        ])
        namespace["load_year_group_source_rows"](parents, "nationality", "premier")
        self.assertEqual([len(params) for _, params, _ in calls], [1200, 1200, 3])
        self.assertTrue(all("JOIN teams" not in sql and "team_aliases" not in sql for sql, _, _ in calls))
        records = pd.DataFrame([
            dict(source_group_id="one", rider_id="a", session_type="RAC", position=1, points=25),
            dict(source_group_id="one", rider_id="a", session_type="SPR", position=1, points=None),
        ])
        parent = pd.DataFrame([dict(source_group_id="one", source_count=2, riders=1, wins=1, podiums=1,
                                   race_entries=1, total_pts=25)])
        namespace["validate_year_group_sources"](records, parent, "team")
        with self.assertRaisesRegex(ValueError, "SQL group total"):
            namespace["validate_year_group_sources"](records, parent, "constructor")
        namespace["validate_year_group_sources"](records, parent.assign(total_pts=np.nan), "constructor")

    def test_championship_source_sql_batches_preserve_nulls_class_and_parameter_budget(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        helper = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                      and node.name == "load_championship_source_rows")
        query = Mock(return_value=pd.DataFrame())
        from category_scope import canonical_category
        namespace = {"pd": pd, "premier_q": query, "CATEGORY_FAMILIES": CATEGORY_FAMILIES,
                     "canonical_category": canonical_category}
        exec(compile(ast.Module(body=[helper], type_ignores=[]), str(DASHBOARD), "exec"), namespace)
        groups = pd.DataFrame([
            dict(championship_input_group_id=f"group-{index}", short_name=None if index == 0 else "POR",
                 date_end=None if index == 0 else "2026-03-01", rider="Exact Name ", rider_id=f"rider-{index}")
            for index in range(301)
        ])
        namespace["load_championship_source_rows"](groups, 2026, "premier", "MotoGP")
        self.assertEqual(query.call_count, 2)
        self.assertEqual([len(call.args[1]) for call in query.call_args_list], [1502, 7])
        sql, bindings = query.call_args_list[0].args
        self.assertEqual(bindings[:5], ["group-0", None, None, "Exact Name ", "rider-0"])
        self.assertEqual(bindings[-2:], [2026, "MotoGP"])
        self.assertIn("e.date_end IS NULL AND g.date_end IS NULL", sql)
        self.assertIn("c.rider_id=g.rider_id", sql)
        self.assertNotIn("c.points > 0", sql)
        self.assertNotIn("s.status='FINISHED'", sql)

    def test_team_progression_complete_gp_prefix_preserves_dates_pages_and_exact_return(self):
        self.read_sql.side_effect = sample_team_progression_query
        app = self.start_app()
        app.session_state["selected_view_nav_season"] = "viz_teams"
        app.selectbox(key="nav_group").set_value("nav_season").run()
        first = "team-prefix:" + json.dumps(["Factory", "QAT"])
        last = "team-prefix:" + json.dumps(["Factory", "POR"])
        app.selectbox(key="team_progression_source_point").set_value(first).run()
        self.assertFalse(app.error)
        records = next(table.value for table in app.dataframe if "session_id" in table.value)
        self.assertEqual(len(records), 3)
        self.assertEqual(records["points"].sum(), 42)
        self.assertEqual(set(records["session_id"]), {"q-race", "q-sprint", "q-restart"})
        groups = next(table.value for table in app.dataframe if "team_progression_group_id" in table.value
                      and "source_count" in table.value)
        self.assertEqual(groups["date_end"].tolist(), ["2026-11-08", "2026-11-09"])
        app.selectbox(key="team_progression_source_point").set_value(last).run()
        self.assertFalse(app.error)
        records = next(table.value for table in app.dataframe if "session_id" in table.value)
        self.assertEqual(len(records), 50)
        app.number_input(key="team_progression_source_destination_page").set_value(2).run()
        records = next(table.value for table in app.dataframe if "session_id" in table.value)
        self.assertEqual(len(records), 4)
        record = ("por-race", "rider-050")
        app.selectbox(key="team_progression_source_destination").set_value(record).run()
        app.button(key="team_progression_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["rider-050"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="tc_tab").value, "teams")
        self.assertEqual(app.selectbox(key="team_progression_source_point").value, last)
        self.assertEqual(app.number_input(key="team_progression_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="team_progression_source_destination").value, record)

    def test_team_progression_chart_prefix_keeps_manual_alias_group_and_rejects_partial_sources(self):
        self.read_sql.side_effect = sample_team_progression_query
        app = self.start_app()
        app.session_state["selected_view_nav_season"] = "viz_teams"
        app.selectbox(key="nav_group").set_value("nav_season").run()
        first = "team-prefix:" + json.dumps(["Factory", "QAT"])
        alias = "team-prefix:" + json.dumps(["FACTORY", "USA"])
        native_plotly = st.plotly_chart

        def select_progression(figure, *args, **kwargs):
            native_plotly(figure, *args, **kwargs)
            return {"selection": {"points": [{"customdata": [first]}]}} if str(kwargs.get("key", "")).startswith("team_progression_") else {"selection": {"points": []}}

        with patch("streamlit.plotly_chart", side_effect=select_progression):
            app.run()
            self.assertFalse(app.error)
            self.assertEqual(app.selectbox(key="team_progression_source_point").value, first)
            app.selectbox(key="team_progression_source_point").set_value(alias).run()
            self.assertFalse(app.error)
            self.assertEqual(app.selectbox(key="team_progression_source_point").value, alias)
            records = next(table.value for table in app.dataframe if "session_id" in table.value)
            self.assertEqual(records["rider_id"].tolist(), ["alias-only"])
            self.assertEqual(records["points"].tolist(), [9])

        def partial(sql, conn=None, params=None):
            rows = sample_team_progression_query(sql, conn, params)
            return rows.iloc[1:] if "g.team_progression_group_id" in sql else rows

        self.read_sql.side_effect = partial
        app.selectbox(key="team_progression_source_point").set_value(first).run()
        self.assertFalse(app.exception)
        self.assertTrue(app.error)
        self.assertFalse(any(button.key == "team_progression_source_destination_open" for button in app.button))

    def test_team_sources_preserve_sql_labels_full_membership_pages_and_exact_return(self):
        self.read_sql.side_effect = sample_team_query
        app = self.start_app()
        app.session_state["selected_view_nav_season"] = "viz_teams"
        app.selectbox(key="nav_group").set_value("nav_season").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="tc_tab").value, "teams")
        standings = next(table.value for table in app.dataframe
                         if list(table.value.columns) == ["Pos", "Team", "Points"])
        self.assertEqual(standings["Team"].tolist(), ["Factory", "FACTORY"])
        self.assertEqual(standings["Points"].tolist(), [88, 9])
        app.selectbox(key="team_source_group").set_value("team:" + json.dumps("Factory")).run()
        self.assertFalse(app.exception)
        group_rows = next(table.value for table in app.dataframe if "rider_ids" in table.value.columns)
        self.assertEqual([list(value) for value in group_rows["rider_ids"]], [["a", "b"], ["c"]])
        records = next(table.value for table in app.dataframe if "team_rider_group_id" in table.value.columns)
        self.assertEqual(len(records), 50)
        self.assertTrue(records["points"].gt(0).all())
        self.assertIsNone(app.selectbox(key="team_source_rider").value)
        app.selectbox(key="team_source_rider").set_value("__all_rider_name_groups__").run()
        pd.testing.assert_frame_equal(
            next(table.value for table in app.dataframe if "team_rider_group_id" in table.value.columns), records)
        self.assertEqual(len(app.selectbox(key="team_source_destination").options), 50)
        app.number_input(key="team_source_destination_page").set_value(2).run()
        records2 = next(table.value for table in app.dataframe if "team_rider_group_id" in table.value.columns)
        self.assertEqual(len(records2), 3)
        self.assertEqual(len(app.selectbox(key="team_source_destination").options), 3)
        self.assertEqual(records2["session_id"].tolist(), ["bob-048", "bob-049", "bob-050"])
        self.assertTrue(set(records["session_id"]).isdisjoint(records2["session_id"]))
        app.selectbox(key="team_source_destination").set_value(("bob-048", "c")).run()
        app.button(key="team_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["points"].tolist(), [1])
        self.assertTrue(any(
            "SELECT c.position" in call.args[0] and call.kwargs["params"] == [2026, "bob-048"]
            for call in self.read_sql.call_args_list
        ))
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="tc_tab").value, "teams")
        self.assertEqual(app.number_input(key="team_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="team_source_group").value, "team:" + json.dumps("Factory"))
        self.assertEqual(app.selectbox(key="team_source_destination").value, ("bob-048", "c"))
        self.assertEqual(app.selectbox(key="team_source_rider").value, "__all_rider_name_groups__")
        pd.testing.assert_frame_equal(
            next(table.value for table in app.dataframe if "team_rider_group_id" in table.value.columns), records2)
        app.button(key="team_source_destination_circuit").click().run()
        self.assertFalse(app.exception)
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="team_source_rider").value, "__all_rider_name_groups__")
        self.assertEqual(app.number_input(key="team_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="team_source_destination").value, ("bob-048", "c"))
        self.assertTrue(next(panel for panel in app.expander
                             if panel.label == get_translator("en")("contributing_records")).proto.expanded)

    def test_team_stack_selection_and_sql_binding_validate_missing_team_membership(self):
        incomplete = False
        def query(sql, conn=None, params=None):
            rows = sample_team_query(sql, conn, params)
            if incomplete and "g.team_rider_group_id" in sql:
                rows = rows[rows["team_name"].notna()]
            return rows
        self.read_sql.side_effect = query
        native_plotly = st.plotly_chart
        def selected_chart(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if kwargs.get("key", "").startswith("team_performance_"):
                return {"selection": {"points": [{"customdata": [
                    "team:" + json.dumps("Factory"), "team-rider:" + json.dumps(["Factory", "Alice"]),
                ]}]}}
            return result
        with patch("streamlit.plotly_chart", side_effect=selected_chart):
            app = self.start_app()
            app.session_state["selected_view_nav_season"] = "viz_teams"
            app.selectbox(key="nav_group").set_value("nav_season").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="team_source_rider").value,
                             "team-rider:" + json.dumps(["Factory", "Alice"]))
            records = next(table.value for table in app.dataframe if "team_rider_group_id" in table.value.columns)
            self.assertEqual(records["session_id"].tolist(), ["aaa-race", "aaa-sprint"])
            source_call = next(call for call in self.read_sql.call_args_list
                               if "g.team_rider_group_id" in call.args[0])
            self.assertIn("t.team_name IS NULL AND g.Team IS NULL", source_call.args[0])
            self.assertIn("r.full_name IS NULL AND g.Rider IS NULL", source_call.args[0])
            self.assertIn("c.points > 0", source_call.args[0])
            self.assertNotIn("s.status='FINISHED'", source_call.args[0])
            self.assertEqual(source_call.kwargs["params"][-1], 2026)
            self.assertEqual(source_call.kwargs["params"][1:-1:3],
                             ["Factory", "Factory", "FACTORY", None])
            incomplete = True
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(any("SQL groups do not match" in error.value for error in app.error))
            self.assertFalse(any(widget.key == "team_source_destination" for widget in app.selectbox))

    def test_efficiency_sources_preserve_official_points_name_groups_and_exact_return(self):
        self.read_sql.side_effect = sample_efficiency_query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.session_state["_view_filters"] = {
            "viz_crossyear": {"cross_analysis": get_translator("en")("cross_championship_concentration")}
        }
        app.selectbox(key="nav_group").set_value("nav_history").run()
        self.assertFalse(app.exception)
        table = next(table.value for table in app.dataframe if "Champion %" in table.value)
        self.assertEqual(table["Champion Pts"].tolist(), [400])
        self.assertEqual(table["Champion Max"].tolist(), [37])
        self.assertEqual(table["Champion %"].tolist(), [100])
        self.assertEqual(table["Top 3 Avg %"].tolist(), [60])
        app.selectbox(key="eff_source_year").set_value(2026).run()
        self.assertFalse(app.exception)
        calculations = next(table.value for table in app.dataframe if "efficiency_pct" in table.value)
        self.assertEqual([list(identities) for identities in calculations["name_group_rider_ids"]],
                         [["a", "b"], ["d"], ["c"]])
        self.assertEqual(calculations["rider_id"].iloc[0], "champion-id")
        records = next(table.value for table in app.dataframe if "session_id" in table.value)
        self.assertEqual(set(records["rider_id"]), {"a", "b", "c", "d"})
        self.assertTrue(records["points"].eq(0).any())
        app.selectbox(key="eff_source_metric").set_value("champion").run()
        self.assertEqual(len(app.selectbox(key="eff_source_destination").options), 2)
        app.selectbox(key="eff_source_destination").set_value(("por-race", "a")).run()
        app.button(key="eff_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["a"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="cross_analysis").value,
                         get_translator("en")("cross_championship_concentration"))
        self.assertEqual(app.selectbox(key="eff_source_year").value, 2026)
        self.assertEqual(app.selectbox(key="eff_source_metric").value, "champion")
        self.assertEqual(app.selectbox(key="eff_source_destination").value, ("por-race", "a"))

    def test_concentration_all_sources_keep_non_top_three_groups_and_exact_return(self):
        def query(sql, conn=None, params=None):
            rows = sample_efficiency_query(sql, conn, params)
            if "SELECT event_id, short_name" in sql:
                rows.loc[0, "event_id"] = "por"
            if "SELECT session_id, session_type" in sql:
                rows = rows.iloc[:1].copy()
                rows["session_id"], rows["session_type"] = "other-race", "RAC"
            if "SELECT c.position" in sql:
                rows["rider_id"] = ["e", "b", "third"]
                rows.loc[0, "points"] = 10
            return rows

        self.read_sql.side_effect = query
        app = self.start_app()
        app.session_state["_view_filters"] = {
            "viz_crossyear": {"cross_analysis": get_translator("en")("cross_championship_concentration")}
        }
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.selectbox(key="nav_group").set_value("nav_history").run()
        app.selectbox(key="eff_source_year").set_value(2026).run()
        app.selectbox(key="eff_source_metric").set_value("all").run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        parent = next(table.value for table in app.dataframe if "Champion %" in table.value)
        self.assertEqual(parent["Champion Pts"].tolist(), [400])
        self.assertEqual(parent["Champion %"].tolist(), [100])
        self.assertEqual(parent["Top 3 Avg %"].tolist(), [60])
        calculations = next(table.value for table in app.dataframe if "efficiency_pct" in table.value)
        self.assertEqual(set(calculations["rider"]), {"Alice", "Bob", "Cara", "Other"})
        self.assertEqual(calculations.loc[calculations["rider"].eq("Other"), "pts"].tolist(), [10])
        records = next(table.value for table in app.dataframe if "session_id" in table.value)
        self.assertEqual(len(records), 5)
        self.assertEqual(set(records["rider_id"]), {"a", "b", "c", "d", "e"})
        self.assertTrue(records["points"].eq(0).any())
        self.assertEqual(records["stored_category"].unique().tolist(), [" MotoGP™ "])
        number = next(item for item in app.number_input
                      if item.key.startswith("eff_source_destination_row_lookup_"))
        number.set_value(2).run()
        next(item for item in app.button
             if item.key.startswith("eff_source_destination_row_lookup_open_")).click().run()
        self.assertEqual(app.selectbox(key="eff_source_destination").value, ("other-race", "e"))
        app.button(key="eff_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["e"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="eff_source_metric").value, "all")
        self.assertEqual(app.selectbox(key="eff_source_year").value, 2026)
        self.assertEqual(app.selectbox(key="eff_source_destination").value, ("other-race", "e"))

    def test_concentration_standing_page_two_keeps_raw_scope_and_season_return(self):
        source_url = "https://example.test/concentration-standings"

        def query(sql, conn=None, params=None):
            rows = sample_efficiency_query(sql, conn, params)
            if "SELECT cs.position" in sql:
                rows = pd.concat([rows, pd.DataFrame([
                    dict(position=index + 5, rider=f"Standing {index}", rider_id=f"standing-{index:03d}",
                         points=200 - index, constructor="Bike", category=" MotoGP™ ",
                         is_final=True, source_url=source_url)
                    for index in range(49)
                ])], ignore_index=True)
            return rows

        self.read_sql.side_effect = query
        app = self.start_app()
        app.session_state["_view_filters"] = {
            "viz_crossyear": {"cross_analysis": get_translator("en")("cross_championship_concentration")}
        }
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.selectbox(key="nav_group").set_value("nav_history").run()
        app.selectbox(key="eff_source_year").set_value(2026).run()
        app.selectbox(key="eff_source_metric").set_value("all").run()
        app.number_input(key="eff_source_standing_destination_page").set_value(2).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        standings = next(table.value for table in app.dataframe if "source_url" in table.value)
        self.assertEqual(standings["source_row"].tolist(), [51, 52, 53])
        self.assertEqual(standings["category"].tolist(), [" MotoGP™ "] * 3)
        self.assertEqual(standings["points"].tolist(), [154, 153, 152])
        number = next(item for item in app.number_input
                      if item.key.startswith("eff_source_standing_destination_row_lookup_"))
        number.set_value(53).run()
        next(item for item in app.button
             if item.key.startswith("eff_source_standing_destination_row_lookup_open_")).click().run()
        selected = (2026, " MotoGP™ ", "standing-048")
        self.assertEqual(app.selectbox(key="eff_source_standing_destination").value, selected)
        self.assertTrue(any(button.url == source_url for button in app.link_button))
        app.button(key="eff_source_standing_open_season").click().run()
        self.assertFalse(app.exception)
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="eff_source_year").value, 2026)
        self.assertEqual(app.selectbox(key="eff_source_metric").value, "all")
        self.assertEqual(app.number_input(key="eff_source_standing_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="eff_source_standing_destination").value, selected)

    def test_efficiency_chart_selection_and_sql_bindings_reject_incomplete_membership(self):
        incomplete = False

        def query(sql, conn=None, params=None):
            rows = sample_efficiency_query(sql, conn, params)
            if incomplete and "g.rider_season_group_id" in sql:
                rows = rows[rows["session_id"].ne("por-sprint")]
            return rows

        self.read_sql.side_effect = query
        native_plotly = st.plotly_chart

        def selected_chart(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if kwargs.get("key", "").startswith("cross_efficiency_"):
                return {"selection": {"points": [{"customdata": ["champion:2026"]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=selected_chart):
            app = self.start_app()
            app.session_state["selected_view_nav_history"] = "viz_crossyear"
            app.session_state["_view_filters"] = {
                "viz_crossyear": {"cross_analysis": get_translator("en")("cross_championship_concentration")}
            }
            app.selectbox(key="nav_group").set_value("nav_history").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="eff_source_year").value, 2026)
            self.assertEqual(app.selectbox(key="eff_source_metric").value, "champion")
            call = next(call for call in self.read_sql.call_args_list if "g.rider_season_group_id" in call.args[0])
            self.assertIn("JOIN (VALUES", call.args[0])
            self.assertIn("r.full_name IS NULL AND g.Rider IS NULL", call.args[0])
            self.assertNotIn("c.points > 0", call.args[0])
            self.assertEqual(call.kwargs["params"][-1], 2026)
            self.assertEqual(call.kwargs["params"][1::2], ["Alice", "Bob", "Cara", "Other"])
            incomplete = True
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(any("COUNT" in error.value for error in app.error))
            self.assertFalse(any(widget.key == "eff_source_destination" for widget in app.selectbox))

    def test_constructor_sql_bindings_preserve_exact_parent_labels_and_null_membership(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        helper = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                      and node.name == "load_constructor_source_rows")
        query = Mock(return_value=pd.DataFrame())
        namespace = {"pd": pd, "premier_q": query}
        exec(compile(ast.Module(body=[helper], type_ignores=[]), str(DASHBOARD), "exec"), namespace)
        parents = pd.DataFrame([
            ("opaque-1", "Maker ", "ALICE "), ("opaque-2", "MAKER", None),
        ], columns=["rider_name_group_id", "Constructor", "Rider"])
        namespace["load_constructor_source_rows"](parents, 2026, "premier")
        sql, bindings = query.call_args.args
        self.assertEqual(bindings, ["opaque-1", "Maker ", "ALICE ", "opaque-2", "MAKER", None, 2026])
        self.assertEqual(query.call_args.kwargs, {"family": "premier"})
        self.assertIn("LEFT JOIN (VALUES", sql)
        self.assertIn("COALESCE(c.constructor_name, t.constructor) = g.Constructor", sql)
        self.assertIn("r.full_name IS NULL AND g.Rider IS NULL", sql)
        self.assertNotIn("c.points > 0", sql)
        self.assertNotIn("s.status='FINISHED'", sql)

    def test_constructor_sources_preserve_sql_name_buckets_nulls_and_exact_return(self):
        self.read_sql.side_effect = sample_constructor_query
        app = self.start_app()
        app.session_state["selected_view_nav_season"] = "viz_teams"
        app.selectbox(key="nav_group").set_value("nav_season").run()
        app.radio(key="tc_tab").set_value("constructors").run()
        self.assertFalse(app.exception)
        summary = app.dataframe[0].value.set_index("Constructor")
        self.assertEqual(summary.loc["Maker", "Total Points"], 37)
        self.assertEqual(summary.loc["Maker", "Avg Pts/Rider"], 18.5)
        self.assertEqual(summary.loc["Maker", "Riders"], 1)
        self.assertEqual(summary.loc["MAKER", "Total Points"], 5)
        app.selectbox(key="constructor_source_group").set_value("constructor:Maker").run()
        self.assertFalse(app.exception)
        records = next(table.value for table in app.dataframe
                       if "session_id" in table.value and "constructor_name" in table.value)
        self.assertEqual(len(records), 4)
        self.assertEqual(records["rider_id"].unique().tolist(), ["null-name", "a", "b"])
        self.assertTrue(records["rider"].isna().any())
        self.assertEqual(records["constructor_name"].unique().tolist(), ["Maker", "maker "])
        self.assertIsNone(app.selectbox(key="constructor_source_rider").value)
        app.selectbox(key="constructor_source_rider").set_value("__all_rider_name_groups__").run()
        pd.testing.assert_frame_equal(
            next(table.value for table in app.dataframe
                 if "session_id" in table.value and "constructor_name" in table.value), records)
        app.selectbox(key="constructor_source_destination").set_value(("por-race", "a")).run()
        app.button(key="constructor_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["a"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="tc_tab").value, "constructors")
        self.assertEqual(app.selectbox(key="constructor_source_group").value, "constructor:Maker")
        self.assertEqual(app.selectbox(key="constructor_source_destination").value, ("por-race", "a"))
        self.assertEqual(app.selectbox(key="constructor_source_rider").value, "__all_rider_name_groups__")
        pd.testing.assert_frame_equal(
            next(table.value for table in app.dataframe
                 if "session_id" in table.value and "constructor_name" in table.value), records)
        app.button(key="constructor_source_destination_circuit").click().run()
        self.assertFalse(app.exception)
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="constructor_source_rider").value, "__all_rider_name_groups__")
        self.assertEqual(app.selectbox(key="constructor_source_destination").value, ("por-race", "a"))
        self.assertTrue(next(element for element in app.get("expander")
                             if element.label == get_translator("en")("contributing_records")).proto.expanded)
        app.selectbox(key="constructor_source_group").set_value("constructor:Broken").run()
        self.assertFalse(app.exception)
        records = next(table.value for table in app.dataframe if "session_id" in table.value)
        self.assertTrue(records["points"].isna().all())
        app.selectbox(key="constructor_source_destination").set_value(("missing-race", "missing")).run()
        self.assertTrue(app.button(key="constructor_source_destination_open").disabled)

    def test_constructor_chart_groups_use_parent_membership_and_block_missing_zero_rows(self):
        missing_zero = False

        def source_query(sql, conn=None, params=None):
            rows = sample_constructor_query(sql, conn, params)
            if missing_zero and "g.rider_name_group_id" in sql:
                rows = rows[rows["session_id"].ne("zero-race")]
            return rows

        self.read_sql.side_effect = source_query
        native_plotly = st.plotly_chart
        points = {"average": [{"customdata": ["constructor:Maker"]}]}
        rider_group = "constructor-rider:" + json.dumps(["Maker", "Alice"])

        def selected_chart(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            for channel in ("average", "total", "riders"):
                if kwargs.get("key", "").startswith(f"constructor_{channel}_"):
                    self.assertTrue(all(len(row) == 1 for trace in figure.data for row in trace.customdata))
                    return {"selection": {"points": points.get(channel, [])}}
            return result

        with patch("streamlit.plotly_chart", side_effect=selected_chart):
            app = self.start_app()
            app.session_state["selected_view_nav_season"] = "viz_teams"
            app.selectbox(key="nav_group").set_value("nav_season").run()
            app.radio(key="tc_tab").set_value("constructors").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="constructor_source_group").value, "constructor:Maker")
            self.assertIsNone(app.selectbox(key="constructor_source_rider").value)
            self.assertEqual(len(app.selectbox(key="constructor_source_destination").options), 4)
            points["riders"] = [{"customdata": [rider_group]}]
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="constructor_source_rider").value, rider_group)
            self.assertEqual(len(app.selectbox(key="constructor_source_destination").options), 3)
            missing_zero = True
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(any("COUNT" in error.value for error in app.error))
            self.assertTrue(app.get("plotly_chart"))
            self.assertFalse(any(widget.key == "constructor_source_destination" for widget in app.selectbox))

    def test_source_pages_follow_scope_chart_selection_and_reselection(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        helper = next(node for node in tree.body
                      if isinstance(node, ast.FunctionDef) and node.name == "page_source_records")
        state = {}
        runtime = Mock()
        runtime.session_state = state
        runtime.number_input.side_effect = lambda label, **kwargs: state[kwargs["key"]]
        runtime.stop.side_effect = RuntimeError("Stopped invalid source")
        namespace = {"st": runtime, "t": get_translator("en"), "pd": pd}
        exec(compile(ast.Module(body=[helper], type_ignores=[]), str(DASHBOARD), "exec"), namespace)
        paginate = namespace["page_source_records"]
        records = pd.DataFrame({
            "season_year": [2026] * 121,
            "session_id": [f"source-{index:03d}" for index in range(121)],
            "rider_id": ["exact-rider"] * 121,
        })
        original = records.copy(deep=True)
        key = "profile_race_destination"
        first = paginate(records, key, scope=("rider", 2026))
        self.assertEqual(first["session_id"].tolist(), records["session_id"].iloc[:50].tolist())
        self.assertEqual(first["source_row"].tolist(), list(range(1, 51)))
        selected = records.iloc[-1]
        last = paginate(records, key, selected, scope=("rider", 2026))
        self.assertEqual(state[f"{key}_page"], 3)
        self.assertEqual(last["session_id"].tolist(), records["session_id"].iloc[100:].tolist())
        self.assertEqual(last["source_row"].tolist(), list(range(101, 122)))
        state[f"{key}_page"] = 2
        middle = paginate(records, key, selected, scope=("rider", 2026))
        self.assertEqual(middle["session_id"].tolist(), records["session_id"].iloc[50:100].tolist())
        paginate(records, key, scope=("rider", 2026))
        paginate(records, key, selected, scope=("rider", 2026))
        self.assertEqual(state[f"{key}_page"], 3)
        changed = paginate(records.iloc[:75], key, scope=("rider", 2025))
        self.assertEqual(state[f"{key}_page"], 1)
        self.assertEqual(len(changed), 50)
        state[f"{key}_page"] = 3
        paginate(records.iloc[:75], key, scope=("rider", 2025))
        self.assertEqual(state[f"{key}_page"], 1)
        pd.testing.assert_frame_equal(records, original)
        with self.assertRaisesRegex(RuntimeError, "Stopped invalid source"):
            paginate(pd.concat([records, records.iloc[:1]]), key, scope=("rider", 2026))
        self.assertIn("duplicate session/rider", runtime.error.call_args.args[0])

    def test_grid_source_pages_bound_table_and_chooser_and_restore_expanded_return(self):
        def many_events(sql, conn=None, params=None):
            rows = sample_grid_query(sql, conn, params)
            if ("s.category, s.session_number" in sql
                    or "c.position AS finish_pos, c.status" in sql):
                copies = []
                for index in range(60):
                    copy = rows.copy()
                    copy["event_id"] = f"event-{index:03d}"
                    if "session_id" in copy:
                        copy["session_id"] = [
                            f"event-{index:03d}-{'race' if race_type == 'RAC' else 'sprint'}"
                            for race_type in copy["session_type"]
                        ]
                    copies.append(copy)
                return pd.concat(copies, ignore_index=True)
            if "SELECT event_id, short_name" in sql:
                return pd.DataFrame([
                    {**rows.iloc[0].to_dict(), "event_id": f"event-{index:03d}"}
                    for index in range(60)
                ])
            return rows

        self.read_sql.side_effect = many_events
        app = self.start_app()
        app.session_state["selected_view_nav_season"] = "viz_grid"
        app.selectbox(key="nav_group").set_value("nav_season").run()
        app.slider(key="grid_start_top").set_value(3).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.dataframe[0].value), 50)
        self.assertEqual(len(app.selectbox(key="grid_source_destination").options), 50)
        self.assertIn(get_translator("en")("contributing_record_count", count=120),
                      [caption.value for caption in app.caption])
        self.assertIn("50.0%", " ".join(element.value for element in app.markdown))
        app.number_input(key="grid_source_destination_page").set_value(3).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.dataframe[0].value), 20)
        self.assertEqual(len(app.selectbox(key="grid_source_destination").options), 20)
        app.number_input(key="grid_source_destination_page").set_value(2).run()
        identity = ("event-025-race", "b")
        lookup = next(widget for widget in app.number_input
                      if widget.key.startswith("grid_source_destination_row_lookup_"))
        self.assertIsNone(lookup.value)
        lookup.set_value(52).run()
        next(widget for widget in app.button
             if widget.key.startswith("grid_source_destination_row_lookup_open_")).click().run()
        self.assertEqual(app.selectbox(key="grid_source_destination").value, identity)
        app.button(key="grid_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.selectbox(key="sb_gp").value, "event-025")
        self.assertTrue(any(
            "SELECT c.position" in call.args[0] and call.kwargs.get("params") == [2026, "event-025-race"]
            for call in self.read_sql.call_args_list
        ))
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["b"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.number_input(key="grid_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="grid_source_destination").value, identity)
        self.assertEqual(app.selectbox(key="grid_source_metric").value, "starters")
        self.assertEqual(app.selectbox(key="grid_source_threshold").value, 3)
        self.assertEqual(len(app.dataframe[0].value), 50)
        panel = next(element for element in app.get("expander")
                     if element.label == get_translator("en")("contributing_records"))
        self.assertTrue(panel.proto.expanded)
        app.selectbox(key="grid_source_metric").set_value("in_top").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.number_input(key="grid_source_destination_page").value, 1)
        self.assertIsNone(app.selectbox(key="grid_source_destination").value)
        self.assertIsNone(next(widget for widget in app.number_input
                               if widget.key.startswith("grid_source_destination_row_lookup_")).value)
        self.assertEqual(len(app.dataframe[0].value), 50)
        self.assertIn(get_translator("en")("contributing_record_count", count=60),
                      [caption.value for caption in app.caption])
        self.assertIn("50.0%", " ".join(element.value for element in app.markdown))
        app.selectbox(key="grid_extra_source_metric").set_value("conversion").run()
        app.selectbox(key="grid_extra_source_grid").set_value(2).run()
        app.selectbox(key="grid_extra_source_finish").set_value(1).run()
        app.number_input(key="grid_extra_source_destination_page").set_value(2).run()
        app.selectbox(key="grid_extra_source_destination").set_value(identity).run()
        app.button(key="grid_extra_source_destination_open").click().run()
        self.assertFalse(app.exception)
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="grid_extra_source_metric").value, "conversion")
        self.assertEqual(app.selectbox(key="grid_extra_source_grid").value, 2)
        self.assertEqual(app.selectbox(key="grid_extra_source_finish").value, 1)
        self.assertEqual(app.number_input(key="grid_extra_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="grid_extra_source_destination").value, identity)
        records = next(table.value for table in app.dataframe if "in_top_input" in table.value)
        self.assertEqual(len(records), 50)

    def test_profile_marker_jumps_to_source_page_without_locking_manual_browsing(self):
        def long_career(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT e.season_year, e.short_name, e.date_end, s.session_type" in sql:
                template = rows.iloc[-1].to_dict()
                return pd.DataFrame([
                    {**template, "event_id": f"event-{index:03d}", "session_id": f"source-{index:03d}",
                     "position": 1, "points": 25}
                    for index in range(121)
                ])
            return rows

        self.read_sql.side_effect = long_career
        native_plotly = st.plotly_chart
        points = [{"customdata": ["source-120", "sample-rider"]}]

        def selected_chart(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if kwargs.get("key") == "profile_race_positions":
                self.assertEqual(len(figure.data[0].customdata), 121)
                return {"selection": {"points": points}}
            return result

        with patch("streamlit.plotly_chart", side_effect=selected_chart):
            app = self.start_app()
            app.selectbox(key="nav_group").set_value("nav_riders").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.number_input(key="profile_race_destination_page").value, 3)
            self.assertEqual(len(app.selectbox(key="profile_race_destination").options), 21)
            self.assertEqual(app.selectbox(key="profile_race_destination").value, ("source-120", "sample-rider"))
            self.assertEqual(len(app.selectbox(key="profile_evidence_destination").options), 50)
            self.assertEqual(next(metric.value for metric in app.metric
                                  if metric.label == get_translator("en")("race_starts")), "121")
            app.number_input(key="profile_race_destination_page").set_value(2).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.number_input(key="profile_race_destination_page").value, 2)
            self.assertEqual(len(app.selectbox(key="profile_race_destination").options), 50)
            self.assertIsNone(app.selectbox(key="profile_race_destination").value)
            points = []
            app.run()
            points = [{"customdata": ["source-120", "sample-rider"]}]
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(app.number_input(key="profile_race_destination_page").value, 3)
            self.assertEqual(app.selectbox(key="profile_race_destination").value, ("source-120", "sample-rider"))

    def test_circuit_pace_sources_keep_sql_minimum_nulls_ties_and_bounded_raw_details(self):
        self.read_sql.side_effect = sample_circuit_timing_query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_circuits"
        app.selectbox(key="nav_group").set_value("nav_history").run()
        group = "circuit-pace:" + json.dumps([2026, "Shared Winner"])
        app.selectbox(key="circuit_pace_source_group").set_value(group).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        records = next(table.value for table in app.dataframe if "minimum_input" in table.value)
        self.assertEqual(len(records), 50)
        self.assertEqual(records["lap_time"].isna().sum(), 2)
        self.assertEqual(records["minimum_input"].sum(), 2)
        self.assertEqual(records["rider_id"].nunique(), 2)
        app.number_input(key="circuit_pace_source_lap_page").set_value(2).run()
        records = next(table.value for table in app.dataframe if "minimum_input" in table.value)
        self.assertEqual(len(records), 2)
        identity = ("jerez-race-2", "sample-rider-2", 26)
        app.selectbox(key="circuit_pace_source_lap").set_value(identity).run()
        detail = [table.value for table in app.dataframe if "minimum_input" in table.value][-1]
        self.assertEqual(detail["lap_number"].tolist(), [26])
        self.assertEqual(detail["session_id"].tolist(), ["jerez-race-2"])

    def test_circuit_pace_page_two_lap_actions_retain_exact_classification_and_circuit_return(self):
        self.read_sql.side_effect = sample_circuit_timing_query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_circuits"
        app.selectbox(key="nav_group").set_value("nav_history").run()
        group = "circuit-pace:" + json.dumps([2026, "Shared Winner"])
        app.selectbox(key="circuit_pace_source_group").set_value(group).run()
        app.number_input(key="circuit_pace_source_lap_page").set_value(2).run()
        identity = ("jerez-race-2", "sample-rider-2", 26)
        app.selectbox(key="circuit_pace_source_lap").set_value(identity).run()
        app.button(key="circuit_pace_source_lap_record_open").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["sample-rider-2"])
        self.assertTrue(any("SELECT c.position" in call.args[0] and call.kwargs.get("params") == [2026, "jerez-race-2"]
                            for call in self.read_sql.call_args_list))
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.number_input(key="circuit_pace_source_lap_page").value, 2)
        self.assertEqual(app.selectbox(key="circuit_pace_source_lap").value, identity)
        app.button(key="circuit_pace_source_lap_record_circuit").click().run()
        self.assertFalse(app.exception)
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="circuit_pace_source_group").value, group)
        self.assertEqual(app.number_input(key="circuit_pace_source_lap_page").value, 2)
        self.assertEqual(app.selectbox(key="circuit_pace_source_lap").value, identity)

    def test_circuit_speed_marker_keeps_pit_and_missing_metadata_samples(self):
        self.read_sql.side_effect = sample_circuit_timing_query
        native_plotly = st.plotly_chart

        def select_speed(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if str(kwargs.get("key", "")).startswith("circuit_speed_"):
                return {"selection": {"points": [{"customdata": ["2026"]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=select_speed):
            app = self.start_app()
            app.session_state["selected_view_nav_history"] = "viz_circuits"
            app.selectbox(key="nav_group").set_value("nav_history").run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertEqual(app.selectbox(key="circuit_speed_source_year").value, 2026)
            records = next(table.value for table in app.dataframe if "maximum_input" in table.value)
            self.assertEqual(len(records), 50)
            self.assertEqual(records["maximum_input"].sum(), 2)
            self.assertEqual(records["is_pit"].sum(), 2)
            self.assertTrue(records.loc[records["rider_id"].eq("orphan"), "rider"].isna().all())
            self.assertTrue(records.loc[records["rider_id"].eq("orphan"), "lap_time"].isna().all())
            app.number_input(key="circuit_speed_source_lap_page").set_value(2).run()
            self.assertEqual(len(next(table.value for table in app.dataframe if "maximum_input" in table.value)), 4)
            app.selectbox(key="circuit_speed_source_year").set_value(None).run()
            self.assertIsNone(app.selectbox(key="circuit_speed_source_year").value)

    def test_circuit_timing_sources_reject_changed_parent_minimum_or_average(self):
        mismatch = "pace"

        def drift(sql, conn=None, params=None):
            rows = sample_circuit_timing_query(sql, conn, params)
            if mismatch == "pace" and "AS source_best_lap" in sql:
                rows["source_best_lap"] = "1:39.000"
            if mismatch == "speed" and "AS source_avg_speed" in sql:
                rows["source_avg_speed"] += 1
            return rows

        self.read_sql.side_effect = drift
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_circuits"
        app.selectbox(key="nav_group").set_value("nav_history").run()
        app.selectbox(key="circuit_pace_source_group").set_value(
            "circuit-pace:" + json.dumps([2026, "Shared Winner"]),
        ).run()
        self.assertFalse(app.exception)
        self.assertTrue(any("do not match" in error.value for error in app.error))
        mismatch = "speed"
        app.selectbox(key="circuit_pace_source_group").set_value(None).run()
        app.selectbox(key="circuit_speed_source_year").set_value(2026).run()
        self.assertFalse(app.exception)
        self.assertTrue(any("do not match" in error.value for error in app.error))
        self.assertFalse(any("maximum_input" in table.value for table in app.dataframe))

    def test_circuit_contributors_preserve_name_groups_ids_nulls_and_exact_race_actions(self):
        def grouped_query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT event_id, short_name" in sql:
                rows.loc[0, "event_id"] = "jerez"
            if "SELECT session_id, session_type" in sql:
                rows["session_id"] = "2026-race"
            if "SELECT c.position" in sql:
                rows["rider_id"] = ["identity-modern", "other", "third"]
            if "SELECT e.circuit_name, e.short_name" in sql:
                historic = rows["position"].eq(1) & rows["season_year"].eq(2025)
                modern = rows["position"].eq(1) & rows["season_year"].eq(2026)
                rows.loc[historic, ["rider_id", "points", "session_status", "source_kind"]] = [
                    "identity-historic", None, "CANCELLED", "external",
                ]
                rows.loc[modern, "rider_id"] = "identity-modern"
            return rows
        self.read_sql.side_effect = grouped_query
        native_plotly = st.plotly_chart
        def selected_chart(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if kwargs.get("key", "").startswith("circuit_wins_"):
                return {"selection": {"points": [{"customdata": ["Sample Rider 1"]}]}}
            return result
        with patch("streamlit.plotly_chart", side_effect=selected_chart):
            app = self.start_app()
            app.selectbox(key="nav_group").set_value("nav_history").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="circuit_evidence_rider").value, "Sample Rider 1")
        self.assertEqual(next(metric.value for metric in app.metric
                              if metric.label == get_translator("en")("races_in_db")), "2")
        app.selectbox(key="circuit_evidence_rider").set_value("Sample Rider 1").run()
        evidence = next(table.value for table in app.dataframe
                        if set(["rider_id", "source_kind", "session_status"]).issubset(table.value.columns))
        self.assertEqual(evidence["rider_id"].tolist(), ["identity-historic", "identity-modern"])
        self.assertEqual(evidence["source_row"].tolist(), [1, 2])
        self.assertTrue(pd.isna(evidence["points"].iloc[0]))
        self.assertEqual(evidence["source_kind"].tolist(), ["external", "official-api"])
        self.assertTrue(any("contains 2 recorded rider identities" in caption.value for caption in app.caption))
        app.selectbox(key="circuit_evidence_destination").set_value(("2025-race", "identity-historic")).run()
        self.assertTrue(app.button(key="circuit_evidence_destination_open").disabled)
        app.selectbox(key="circuit_evidence_destination").set_value(("2026-race", "identity-modern")).run()
        app.button(key="circuit_evidence_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.selectbox(key="sb_gp").value, "jerez")
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["identity-modern"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="circuit_evidence_rider").value, "Sample Rider 1")
        app.selectbox(key="circuit_evidence_metric").set_value("classic_gp_podiums").run()
        app.selectbox(key="circuit_evidence_rider").set_value(None).run()
        evidence = next(table.value for table in app.dataframe
                        if set(["rider_id", "source_kind", "session_status"]).issubset(table.value.columns))
        self.assertEqual(len(evidence), 6)

    def test_circuit_chart_group_selection_is_scoped_without_resolving_a_rider_by_name(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        function = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                        and node.name == "selected_chart_group")
        namespace = {}
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(DASHBOARD), "exec"), namespace)
        select = namespace["selected_chart_group"]
        self.assertEqual(select([{"customdata": ["Shared Name"]}], ["Shared Name"]), "Shared Name")
        self.assertIsNone(select([], ["Shared Name"]))
        self.assertIsNone(select([{}, {}], ["Shared Name"]))
        with self.assertRaises(ValueError):
            select([{"customdata": ["Unrelated Name"]}], ["Shared Name"])

    def test_modified_lap_comparison_and_explicit_empty_selection_survive_circuit_return(self):
        def circuit_query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT event_id, short_name" in sql:
                rows["circuit_name"] = "Circuito de Jerez - Ángel Nieto"
                rows["circuit_place"] = "Jerez"
            return rows
        self.read_sql.side_effect = circuit_query
        app = self.start_race_analysis()
        defaults = app.multiselect(key="lap_r").value
        self.assertGreater(len(defaults), 1)
        modified = defaults[:-1]
        for selection in (modified, []):
            app.multiselect(key="lap_r").set_value(selection).run()
            source_event = app.selectbox(key="sb_gp").value
            source_session = app.selectbox(key="sb_sess").value
            app.button(key="race_open_circuit").click().run()
            self.assertFalse(app.exception)
            app.button(key="return_to_report").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.multiselect(key="lap_r").value, selection)
            self.assertEqual(app.selectbox(key="sb_gp").value, source_event)
            self.assertEqual(app.selectbox(key="sb_sess").value, source_session)
            figures = [json.loads(chart.proto.spec) for chart in app.get("plotly_chart")]
            lap_figures = [fig for fig in figures if fig["layout"].get("title", {}).get("text") ==
                           get_translator("en")("lap_time_per_lap")]
            if selection:
                self.assertEqual(len(lap_figures), 1)
                lap_chart = lap_figures[0]
                self.assertEqual({trace["name"] for trace in lap_chart["data"]}, set(selection))
                self.assertNotIn(defaults[-1], {trace["name"] for trace in lap_chart["data"]})
            else:
                self.assertFalse(lap_figures)

    def test_exact_lap_samples_preserve_cleaning_pages_raw_details_and_circuit_return(self):
        def lap_query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT c.position" in sql:
                rows["rider_id"] = rows["position"].map(lambda position: f"rider-{position}")
            if "SELECT event_id, short_name" in sql:
                rows["circuit_name"] = "Circuito de Jerez - Ángel Nieto"
                rows["circuit_place"] = "Jerez"
            if "l.lap_number, l.lap_time" in sql:
                template = rows.iloc[0].to_dict()
                template.update(circuit_name="Circuito de Jerez - Ángel Nieto", circuit_place="Jerez")
                rows = pd.DataFrame([
                    dict(template, lap_number=lap, lap_time="1:40.000",
                         t1=None if lap == 51 else "23.000")
                    for lap in range(1, 62)
                ] + [
                    dict(template, lap_number=62, lap_time="1:40.000", is_pit=True),
                    dict(template, lap_number=63, lap_time="invalid"),
                    dict(template, lap_number=64, lap_time="1:55.000"),
                    dict(template, lap_number=65, lap_time="1:40.000", is_pit=None),
                    dict(template, lap_number=66, lap_time="1:54.000"),
                    dict(template, lap_number=67, lap_time="0:00.000"),
                ])
            return rows

        self.read_sql.side_effect = lap_query
        app = self.start_race_analysis()
        self.assertFalse(app.error)
        source = next(table.value for table in app.dataframe if "lap_number" in table.value.columns)
        self.assertEqual(source["lap_number"].tolist(), list(range(1, 51)))
        self.assertEqual(len(app.selectbox(key="lap_source_destination").options), 50)
        app.number_input(key="lap_source_destination_page").set_value(2).run()
        source = next(table.value for table in app.dataframe if "lap_number" in table.value.columns)
        self.assertEqual(source["lap_number"].tolist(), list(range(51, 62)) + [66])
        self.assertEqual(len(app.selectbox(key="lap_source_destination").options), 12)
        identity = ("por-race", "rider-1", 51)
        lookup = next(widget for widget in app.number_input
                      if widget.key.startswith("lap_source_destination_row_lookup_"))
        self.assertIsNone(lookup.value)
        lookup.set_value(62).run()
        next(widget for widget in app.button
             if widget.key.startswith("lap_source_destination_row_lookup_open_")).click().run()
        self.assertEqual(app.selectbox(key="lap_source_destination").value, ("por-race", "rider-1", 66))
        app.number_input(key=lookup.key).set_value(51).run()
        next(widget for widget in app.button
             if widget.key.startswith("lap_source_destination_row_lookup_open_")).click().run()
        self.assertEqual(app.selectbox(key="lap_source_destination").value, identity)
        details = [table.value for table in app.dataframe if "lap_number" in table.value.columns][-1]
        self.assertEqual(details["lap_number"].tolist(), [51])
        self.assertTrue(pd.isna(details.iloc[0]["t1"]))
        self.assertEqual(details.iloc[0]["lap_time"], "1:40.000")
        self.assertEqual(details.iloc[0]["rear_tyre"], "Slick-Medium")
        self.assertEqual(details.iloc[0]["category"], "MotoGP")
        chart = next(json.loads(item.proto.spec) for item in app.get("plotly_chart")
                     if json.loads(item.proto.spec)["layout"].get("title", {}).get("text")
                     == get_translator("en")("lap_time_per_lap"))
        self.assertEqual(chart["data"][0]["customdata"][50], list(identity))
        link = next(item for item in app.get("link_button")
                    if item.proto.label == get_translator("en")("open_race_paddock"))
        query = parse_qs(urlsplit(link.proto.url).query)
        self.assertEqual(query["session"], ["por-race"])
        self.assertEqual(query["highlight"], ["rider-1"])
        app.button(key="lap_source_destination_record_open").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["rider-1"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.number_input(key="lap_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="lap_source_destination").value, identity)
        app.button(key="lap_source_destination_record_circuit").click().run()
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.number_input(key="lap_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="lap_source_destination").value, identity)
        self.assertTrue(next(item for item in app.expander if item.label ==
                             get_translator("en")("contributing_records")).proto.expanded)
        native_plotly = st.plotly_chart
        points = [{"customdata": list(identity)}]

        def selected_chart(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if kwargs.get("key", "").startswith("lap_time_samples_"):
                return {"selection": {"points": points}}
            return result

        with patch("streamlit.plotly_chart", side_effect=selected_chart):
            app.run()
            self.assertEqual(app.selectbox(key="lap_source_destination").value, identity)
            app.number_input(key="lap_source_destination_page").set_value(1).run()
            self.assertEqual(app.number_input(key="lap_source_destination_page").value, 1)
            self.assertIsNone(app.selectbox(key="lap_source_destination").value)
            self.assertIsNone(next(widget for widget in app.number_input
                                   if widget.key.startswith("lap_source_destination_row_lookup_")).value)
            points = []
            app.run()
            points = [{"customdata": list(identity)}]
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(app.number_input(key="lap_source_destination_page").value, 2)
            self.assertEqual(app.selectbox(key="lap_source_destination").value, identity)

    def test_multi_session_lap_actions_use_the_exact_row_and_disable_unfinished_classification(self):
        finished = True

        def query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT c.position" in sql:
                rows["rider_id"] = rows["position"].map(lambda position: f"rider-{position}")
            if "SELECT session_id, session_type" in sql:
                sprint = rows.iloc[0].to_dict()
                sprint.update(session_id="por-sprint", session_label="Sprint", session_type="SPR")
                rows = pd.concat([rows, pd.DataFrame([sprint])], ignore_index=True)
            if "l.lap_number, l.lap_time" in sql:
                template = rows.iloc[0].to_dict()
                rows = pd.DataFrame([
                    dict(template, session_id=f"por-{part}", session_type=session_type,
                         session=label, lap_number=lap, speed_kmh=350,
                         session_status="FINISHED" if finished or part == "race" else "CANCELLED",
                         lap_time="invalid" if part == "sprint" and lap == 24 else "1:40.000",
                         is_pit=part == "sprint" and lap == 24)
                    for part, session_type, label in [("race", "RAC", "Race"), ("sprint", "SPR", "Sprint")]
                    for lap in range(1, 33)
                ])
            return rows

        self.read_sql.side_effect = query
        app = self.start_race_analysis()
        app.radio(key="view_nav_race").set_value("viz_speed").run()
        app.selectbox(key="sb_sess").set_value("All").run()
        app.selectbox(key="speed_max_source_rider").set_value("Sample Rider 1").run()
        app.number_input(key="speed_max_source_destination_page").set_value(2).run()
        identity = ("por-sprint", "rider-1", 24)
        app.selectbox(key="speed_max_source_destination").set_value(identity).run()
        self.assertFalse(app.exception)
        details = next(table.value for table in app.dataframe
                       if "maximum_input" in table.value and len(table.value) == 1)
        self.assertEqual(details["session_id"].tolist(), ["por-sprint"])
        self.assertEqual(details["lap_time"].tolist(), ["invalid"])
        self.assertTrue(details["is_pit"].all())
        link = next(item for item in app.get("link_button")
                    if item.proto.label == get_translator("en")("open_race_paddock"))
        self.assertEqual(parse_qs(urlsplit(link.proto.url).query)["session"], ["por-sprint"])
        app.button(key="speed_max_source_destination_record_open").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="sb_sess").value, "Sprint")
        self.assertEqual(app.session_state["_linked_session_scope"], "por-sprint")
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["rider-1"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="sb_sess").value, "All")
        self.assertEqual(app.number_input(key="speed_max_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="speed_max_source_destination").value, identity)
        self.assertEqual(app.selectbox(key="speed_max_source_rider").value, "Sample Rider 1")
        finished = False
        st.cache_data.clear()
        app.run()
        self.assertFalse(app.exception)
        self.assertTrue(app.button(key="speed_max_source_destination_record_open").disabled)
        link = next(item for item in app.get("link_button")
                    if item.proto.label == get_translator("en")("open_race_paddock"))
        self.assertTrue(link.proto.disabled)
        self.assertEqual(app.selectbox(key="speed_max_source_destination").value, identity)

    def test_lap_selection_and_pager_require_exact_triples_across_name_collisions(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        helpers = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                   and node.name in {"selected_lap_record", "page_source_records", "clean_laps"}]
        runtime = Mock()
        runtime.session_state = {}
        runtime.number_input.side_effect = lambda label, **kwargs: runtime.session_state[kwargs["key"]]
        runtime.stop.side_effect = RuntimeError("Invalid source")
        namespace = {"st": runtime, "t": get_translator("en"), "pd": pd, "np": np}
        exec(compile(ast.Module(body=helpers, type_ignores=[]), str(DASHBOARD), "exec"), namespace)
        records = pd.DataFrame([
            dict(season_year=2026, session_id=session, rider_id=rider, rider="Shared Name",
                 lap_number=lap, lap_sec=seconds, is_pit=False)
            for session, rider, lap, seconds in [
                ("race", "a", 1, 110), ("race", "a", 2, 115),
                ("race", "b", 1, 100), ("race", "b", 2, 100), ("race", "b", 3, 100),
                ("restarted", "a", 1, 90),
            ]
        ])
        clean = namespace["clean_laps"](records)
        self.assertEqual(clean[clean["rider_id"].eq("a") & clean["session_id"].eq("race")]["lap_number"].tolist(), [1])
        select = namespace["selected_lap_record"]
        record = select([{"customdata": ["restarted", "a", 1]}], clean)
        self.assertEqual(record["lap_sec"], 90)
        self.assertEqual(select([{"customdata": ["race", "b", 1]}], clean)["lap_sec"], 100)
        self.assertIsNone(select([], clean))
        for points, scoped in [
            ([{"customdata": ["race", "a", 2]}], clean),
            ([{"customdata": ["race", "a"]}], clean),
            ([{"customdata": ["race", "a", 1]}], pd.concat([clean, clean.iloc[:1]])),
        ]:
            with self.assertRaises(ValueError):
                select(points, scoped)
        paginate = namespace["page_source_records"]
        page = paginate(clean, "laps", record, scope="fixture",
                        identity_columns=("session_id", "rider_id", "lap_number"))
        self.assertEqual(len(page), 5)
        with self.assertRaisesRegex(RuntimeError, "Invalid source"):
            paginate(clean, "classification", scope="fixture")
        invalid = clean.copy()
        invalid.loc[invalid.index[0], "rider_id"] = None
        with self.assertRaisesRegex(RuntimeError, "Invalid source"):
            paginate(invalid, "laps", scope="fixture",
                     identity_columns=("session_id", "rider_id", "lap_number"))

    def test_distribution_and_rhythm_controls_survive_circuit_return_and_language_change(self):
        def circuit_query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT event_id, short_name" in sql:
                rows["circuit_name"] = "Circuito de Jerez - Ángel Nieto"
                rows["circuit_place"] = "Jerez"
            return rows
        self.read_sql.side_effect = circuit_query
        app = self.start_race_analysis()
        app.radio(key="view_nav_race").set_value("viz_distribution").run()
        selection = app.multiselect(key="dist_r").value[:1]
        app.multiselect(key="dist_r").set_value(selection)
        app.radio(key="dist_chart_type").set_value("box_strip").run()
        app.selectbox(key="language").set_value("🇪🇸 Español").run()
        self.assertEqual(app.radio(key="dist_chart_type").value, "box_strip")
        app.button(key="race_open_circuit").click().run()
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.multiselect(key="dist_r").value, selection)
        self.assertEqual(app.radio(key="dist_chart_type").value, "box_strip")
        app.radio(key="view_nav_race").set_value("viz_rhythm").run()
        app.slider(key="rhythm_n").set_value(2).run()
        app.button(key="race_open_circuit").click().run()
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.slider(key="rhythm_n").value, 2)

    def test_rhythm_sources_keep_tie_membership_partial_means_delta_cohort_and_return(self):
        def rhythm_query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT event_id, short_name" in sql:
                rows["circuit_name"] = "Circuito de Jerez - Ángel Nieto"
                rows["circuit_place"] = "Jerez"
            if "l.lap_number, l.lap_time" in sql:
                template = rows.iloc[0].to_dict()
                rows = pd.DataFrame([
                    dict(template, rider=f"Sample Rider {rider}", rider_id=identity,
                         lap_number=lap, lap_time=f"1:{seconds - 60:02d}.000",
                         t2=None if identity == "c" and lap == 2 else "30.000")
                    for rider, identity, lap, seconds in [
                        (1, "a", 1, 100), (1, "a", 2, 101), (1, "a", 3, 101),
                        (1, "a", 4, 110), (1, "b", 1, 101), (1, "b", 2, 104),
                        (2, "c", 1, 102), (2, "c", 2, 103),
                    ]
                ])
            return rows

        self.read_sql.side_effect = rhythm_query
        app = self.start_app()
        app.session_state["selected_view_nav_race"] = "viz_rhythm"
        app.selectbox(key="nav_group").set_value("nav_race").run()
        app.selectbox(key="sb_gp").set_value("por").run()
        app.slider(key="rhythm_n").set_value(3).run()
        native_plotly = st.plotly_chart

        def selected_chart(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if kwargs.get("key") == "rhythm_best_laps":
                self.assertEqual(figure.data[0].customdata.tolist(),
                                 [["Sample Rider 1"], ["Sample Rider 2"]])
                self.assertAlmostEqual(figure.data[0].y[1], 102.5 - (100 + 101 + 101) / 3)
                return {"selection": {"points": [{"customdata": ["Sample Rider 2"]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=selected_chart):
            app.run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertEqual(app.selectbox(key="rhythm_source_group").value, "Sample Rider 2")
            self.assertEqual(app.selectbox(key="rhythm_source_metric").value, "rhythm_source_delta")
            rows = next(table.value for table in app.dataframe if "lap_number" in table.value.columns)
            self.assertEqual(list(zip(rows["rider_id"], rows["lap_number"])),
                             [("a", 1), ("a", 2), ("a", 3), ("c", 1), ("c", 2)])
            self.assertEqual(rows["lap_sec"].tolist(), [100, 101, 101, 102, 103])
            self.assertNotIn("b", rows["rider_id"].tolist())
            app.selectbox(key="rhythm_source_metric").set_value("rhythm_source_mean").run()
            rows = next(table.value for table in app.dataframe if "lap_number" in table.value.columns)
            self.assertEqual(rows["lap_sec"].tolist(), [102, 103])
            self.assertEqual(len(app.selectbox(key="rhythm_source_destination").options), 2)
            identity = ("por-race", "c", 2)
            app.selectbox(key="rhythm_source_destination").set_value(identity).run()
            details = [table.value for table in app.dataframe if "lap_number" in table.value.columns][-1]
            self.assertTrue(pd.isna(details.iloc[0]["t2"]))
            app.button(key="race_open_circuit").click().run()
            app.button(key="return_to_report").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.slider(key="rhythm_n").value, 3)
            self.assertEqual(app.selectbox(key="rhythm_source_group").value, "Sample Rider 2")
            self.assertEqual(app.selectbox(key="rhythm_source_metric").value, "rhythm_source_mean")
            self.assertEqual(app.selectbox(key="rhythm_source_destination").value, identity)
        app.selectbox(key="language").set_value("🇮🇹 Italiano").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="rhythm_source_metric").value, "rhythm_source_mean")

    def test_distribution_points_and_sector_inputs_preserve_nulls_zeroes_and_ridge_return(self):
        def distribution_query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT event_id, short_name" in sql:
                rows["circuit_name"] = "Circuito de Jerez - Ángel Nieto"
                rows["circuit_place"] = "Jerez"
            if "l.lap_number, l.lap_time" in sql:
                rows.loc[rows["rider_id"].eq("rider-1") & rows["lap_number"].eq(1), "t1"] = None
                rows.loc[rows["rider_id"].eq("rider-1") & rows["lap_number"].eq(2), "t1"] = "0:00.000"
                rows.loc[rows["rider_id"].eq("rider-2") & rows["lap_number"].eq(3), "t1"] = "invalid"
            return rows

        self.read_sql.side_effect = distribution_query
        app = self.start_race_analysis()
        app.radio(key="view_nav_race").set_value("viz_distribution").run()
        native_plotly = st.plotly_chart
        lap_identity = ("por-race", "rider-1", 1)
        sector_identity = ("por-race", "rider-1", 2)

        def selected_chart(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if kwargs.get("key", "").startswith("dist_lap_points_"):
                self.assertEqual(figure.data[0].customdata[0].tolist(), list(lap_identity))
                return {"selection": {"points": [{"customdata": list(lap_identity)}]}}
            if kwargs.get("key", "").startswith("dist_sector_points_"):
                self.assertEqual(figure.data[0].customdata[0].tolist(), list(sector_identity))
                self.assertEqual(figure.data[0].y[0], 0)
                return {"selection": {"points": [{"customdata": list(sector_identity)}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=selected_chart):
            for chart_type in ("violin", "box_strip"):
                app.radio(key="dist_chart_type").set_value(chart_type).run()
                self.assertFalse(app.exception)
                self.assertFalse(app.error)
                self.assertEqual(app.selectbox(key="dist_lap_source_destination").value, lap_identity)
                self.assertEqual(app.selectbox(key="dist_sector_source_destination").value, sector_identity)
                inputs = [table.value for table in app.dataframe if "lap_number" in table.value.columns]
                self.assertEqual([len(rows) for rows in inputs], [9, 1, 7, 1])
                self.assertTrue(pd.isna(inputs[1].iloc[0]["t1"]))
                self.assertTrue(inputs[2]["t1_sec"].notna().all())
                self.assertEqual(inputs[3].iloc[0]["t1"], "0:00.000")
                self.assertEqual(inputs[3].iloc[0]["t1_sec"], 0)
                stats = next(table.value for table in app.dataframe if "Median" in table.value.columns)
                self.assertEqual(stats["Laps"].sum(), 9)
                self.assertEqual(len(app.selectbox(key="dist_lap_source_destination").options), 9)
                self.assertEqual(len(app.selectbox(key="dist_sector_source_destination").options), 7)
        app.radio(key="dist_chart_type").set_value("ridge").run()
        self.assertFalse(app.exception)
        ridge_identity = ("por-race", "rider-1", 3)
        app.selectbox(key="dist_lap_source_destination").set_value(ridge_identity).run()
        app.button(key="race_open_circuit").click().run()
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="dist_chart_type").value, "ridge")
        self.assertEqual(app.selectbox(key="dist_lap_source_destination").value, ridge_identity)
        self.assertEqual(app.selectbox(key="dist_sector_source_destination").value, sector_identity)
        app.selectbox(key="dist_sector").set_value("T2").run()
        self.assertFalse(app.exception)
        self.assertIsNone(app.selectbox(key="dist_sector_source_destination").value)
        self.assertEqual(len(app.selectbox(key="dist_sector_source_destination").options), 9)
        inputs = [table.value for table in app.dataframe if "lap_number" in table.value.columns]
        self.assertEqual(len(inputs[-1]), 9)

    def test_sector_minimum_sources_keep_all_delta_comparators_and_incomplete_ideal_return(self):
        def query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT event_id, short_name" in sql:
                rows["circuit_name"] = "Circuito de Jerez - Ángel Nieto"
                rows["circuit_place"] = "Jerez"
            if "l.lap_number, l.lap_time" in sql:
                rows.loc[rows["rider_id"].eq("rider-1") & rows["lap_number"].eq(1), "t1"] = None
                rows.loc[rows["rider_id"].eq("rider-1") & rows["lap_number"].eq(2), "t1"] = "0:00.000"
                rows.loc[rows["rider_id"].eq("rider-2") & rows["lap_number"].eq(3), "t1"] = "invalid"
                rows.loc[rows["rider_id"].eq("rider-2"), "t4"] = None
            return rows

        self.read_sql.side_effect = query
        app = self.start_race_analysis()
        native_plotly = st.plotly_chart

        def inspect_heatmap(figure, **kwargs):
            if figure.data and figure.data[0].type == "heatmap":
                trace = figure.data[0]
                index = list(trace.y).index("Sample Rider 2")
                self.assertEqual(trace.z[index][0], 23)
                self.assertEqual(trace.text[index][0], 23)
            return native_plotly(figure, **kwargs)

        with patch("streamlit.plotly_chart", side_effect=inspect_heatmap):
            app.radio(key="view_nav_race").set_value("viz_sectors").run()
            app.selectbox(key="sector_min_source_rider").set_value("Sample Rider 2").run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            inputs = next(table.value for table in app.dataframe if "lap_number" in table.value)
            self.assertEqual(len(inputs), 7)
            self.assertEqual(set(inputs["rider_id"]), {"rider-1", "rider-2", "rider-3"})
            self.assertEqual(inputs["selected_rider_input"].sum(), 2)
            self.assertEqual(inputs["selected_minimum_input"].sum(), 2)
            baseline = inputs[inputs["global_minimum_input"]]
            self.assertEqual(baseline["lap_number"].tolist(), [2])
            self.assertEqual(baseline["rider_id"].tolist(), ["rider-1"])
            self.assertEqual(baseline["t1_sec"].tolist(), [0])
        app.selectbox(key="sector_min_source_metric").set_value("Ideal").run()
        self.assertFalse(app.exception)
        inputs = next(table.value for table in app.dataframe if "lap_number" in table.value)
        self.assertEqual(len(inputs), 3)
        self.assertEqual(set(inputs["rider_id"]), {"rider-2"})
        self.assertTrue(inputs["t4"].isna().all())
        self.assertIn("invalid", inputs["t1"].tolist())
        self.assertFalse(inputs["T4_minimum_input"].any())
        self.assertEqual(inputs["Best_minimum_input"].sum(), 1)
        comparison = app.dataframe[0].value.set_index("rider")
        self.assertEqual(comparison.loc["Sample Rider 2", "Ideal"], "")
        self.assertTrue(pd.isna(comparison.loc["Sample Rider 2", "Gap"]))
        record = ("por-race", "rider-2", 3)
        app.selectbox(key="sector_min_source_destination").set_value(record).run()
        app.button(key="race_open_circuit").click().run()
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="sector_min_source_rider").value, "Sample Rider 2")
        self.assertEqual(app.selectbox(key="sector_min_source_metric").value, "Ideal")
        self.assertEqual(app.selectbox(key="sector_min_source_destination").value, record)

    def test_sector_minimum_tied_records_keep_manual_pages_and_exact_lap_return(self):
        def query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT event_id, short_name" in sql:
                rows["circuit_name"] = "Circuito de Jerez - Ángel Nieto"
                rows["circuit_place"] = "Jerez"
            if "l.lap_number, l.lap_time" in sql:
                original = rows.iloc[0].to_dict()
                rows = pd.DataFrame([
                    dict(original, lap_number=lap, lap_time="1:40.000",
                         t1="20.000" if lap in (1, 62) else "23.000",
                         t3=None if lap == 62 else "16.000")
                    for lap in range(1, 63)
                ])
            return rows

        self.read_sql.side_effect = query
        app = self.start_race_analysis()
        app.radio(key="view_nav_race").set_value("viz_sectors").run()
        app.selectbox(key="sector_min_source_rider").set_value("Sample Rider 1").run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        inputs = next(table.value for table in app.dataframe if "lap_number" in table.value)
        self.assertEqual(len(inputs), 50)
        self.assertEqual(inputs[inputs["selected_minimum_input"]]["lap_number"].tolist(), [1])
        app.number_input(key="sector_min_source_destination_page").set_value(2).run()
        inputs = next(table.value for table in app.dataframe if "lap_number" in table.value)
        self.assertEqual(len(inputs), 12)
        self.assertEqual(inputs[inputs["selected_minimum_input"]]["lap_number"].tolist(), [62])
        record = ("por-race", "rider-1", 62)
        app.selectbox(key="sector_min_source_destination").set_value(record).run()
        detail = [table.value for table in app.dataframe if "lap_number" in table.value][-1]
        self.assertEqual(detail["t1"].tolist(), ["20.000"])
        self.assertTrue(detail["t3"].isna().all())
        app.button(key="race_open_circuit").click().run()
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.number_input(key="sector_min_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="sector_min_source_destination").value, record)
        app.selectbox(key="sector_min_source_metric").set_value("Ideal").run()
        self.assertEqual(app.number_input(key="sector_min_source_destination_page").value, 1)
        self.assertIsNone(app.selectbox(key="sector_min_source_destination").value)
        inputs = next(table.value for table in app.dataframe if "lap_number" in table.value)
        self.assertTrue(inputs["Best_minimum_input"].all())
        self.assertEqual(inputs["T1_minimum_input"].sum(), 1)

    def test_speed_sources_keep_raw_pit_invalid_time_ties_exact_points_and_empty_scope(self):
        def query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT event_id, short_name" in sql:
                rows["circuit_name"] = "Circuito de Jerez - Ángel Nieto"
                rows["circuit_place"] = "Jerez"
            if "l.lap_number, l.lap_time" in sql:
                first = rows["rider_id"].eq("rider-1")
                rows.loc[first & rows["lap_number"].eq(1), "speed_kmh"] = 0
                rows.loc[first & rows["lap_number"].isin([2, 3]), "speed_kmh"] = 350
                rows.loc[first & rows["lap_number"].eq(3), ["lap_time", "is_pit"]] = ["invalid", True]
                rows.loc[rows["rider_id"].eq("rider-2") & rows["lap_number"].eq(3), "speed_kmh"] = -1
            return rows

        self.read_sql.side_effect = query
        app = self.start_race_analysis()
        native_plotly = st.plotly_chart
        record = ("por-race", "rider-1", 3)

        def selected_chart(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if kwargs.get("key", "").startswith("speed_maxima_"):
                self.assertIn("Sample Rider 1", figure.data[0].customdata[:, 0].tolist())
                self.assertIn(350, figure.data[0].y.tolist())
                return {"selection": {"points": [{"customdata": ["Sample Rider 1"]}]}}
            if kwargs.get("key", "").startswith("speed_samples_"):
                trace = next(trace for trace in figure.data if trace.name == "Sample Rider 1")
                self.assertEqual([row[:3] for row in trace.customdata.tolist()], [
                    ["por-race", "rider-1", 2], list(record),
                ])
                return {"selection": {"points": [{"customdata": list(record)}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=selected_chart):
            app.radio(key="view_nav_race").set_value("viz_speed").run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            maximum = next(table.value for table in app.dataframe if "maximum_input" in table.value)
            self.assertEqual(maximum["lap_number"].tolist(), [2, 3])
            self.assertTrue(maximum["maximum_input"].all())
            self.assertEqual(maximum["is_pit"].tolist(), [False, True])
            self.assertEqual(app.selectbox(key="speed_sample_source_destination").value, record)
            inputs = [table.value for table in app.dataframe if "lap_number" in table.value]
            self.assertEqual([len(rows) for rows in inputs], [2, 7, 1])
            self.assertEqual(inputs[-1]["lap_time"].tolist(), ["invalid"])
            app.button(key="race_open_circuit").click().run()
            app.button(key="return_to_report").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="speed_max_source_rider").value, "Sample Rider 1")
            self.assertEqual(app.selectbox(key="speed_sample_source_destination").value, record)
            app.multiselect(key="spd_r").set_value([]).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.multiselect(key="spd_r").value, [])
            self.assertEqual(app.selectbox(key="speed_max_source_rider").value, "Sample Rider 1")
            self.assertFalse(any(widget.key == "speed_sample_source_destination" for widget in app.selectbox))
            maximum = next(table.value for table in app.dataframe if "maximum_input" in table.value)
            self.assertEqual(len(maximum), 2)
            app.selectbox(key="speed_max_source_rider").set_value("Sample Rider 2").run()
            self.assertEqual(app.selectbox(key="speed_max_source_rider").value, "Sample Rider 2")

    def test_speed_context_sources_keep_original_first_idxmax_row_and_all_session_ties(self):
        def query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "l.lap_number, l.lap_time" in sql:
                rows["session_id"] = "por-race"
                rows.loc[rows["rider_id"].eq("rider-1"), "speed_kmh"] = 400
                if "WHERE s.event_id = ?" in sql:
                    sprint = rows[rows["rider_id"].eq("rider-1")].copy()
                    sprint["session_id"] = "por-sprint"
                    sprint["session"] = "Sprint"
                    sprint["session_type"] = "SPR"
                    rows = pd.concat([rows, sprint], ignore_index=True)
            return rows

        self.read_sql.side_effect = query
        app = self.start_race_analysis()
        app.radio(key="view_nav_race").set_value("viz_speed").run()
        app.selectbox(key="sb_sess").set_value("All").run()
        app.selectbox(key="speed_max_source_rider").set_value("Sample Rider 1").run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        inputs = next(table.value for table in app.dataframe if "maximum_input" in table.value)
        self.assertEqual(len(inputs), 6)
        self.assertTrue(inputs["maximum_input"].all())
        context = inputs[inputs["parent_context_input"]]
        self.assertEqual(context["session_id"].tolist(), ["por-race"])
        self.assertEqual(context["lap_number"].tolist(), [1])
        self.assertEqual(context["session"].tolist(), ["Race"])
        self.assertEqual(set(inputs["session_id"]), {"por-race", "por-sprint"})

    def test_degradation_sources_identify_dots_preserve_raw_labels_and_known_order_return(self):
        missing_run = False

        def degradation_query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT event_id, short_name" in sql:
                rows["circuit_name"] = "Circuito de Jerez - Ángel Nieto"
                rows["circuit_place"] = "Jerez"
            if "l.lap_number, l.lap_time" in sql:
                rows.loc[rows["rider_id"].eq("rider-1"), "rear_tyre"] = None
                if missing_run:
                    rows.loc[rows["rider_id"].eq("rider-3"), "run_number"] = None
            return rows

        self.read_sql.side_effect = degradation_query
        app = self.start_race_analysis()
        app.radio(key="view_nav_race").set_value("viz_tyredeg").run()
        native_plotly = st.plotly_chart
        identity = ("por-race", "rider-1", 3)

        def selected_chart(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if kwargs.get("key", "").startswith("degradation_samples_"):
                self.assertEqual(figure.data[0].customdata[-1].tolist(), list(identity))
                self.assertEqual(figure.data[0].x.tolist(), [1, 2])
                self.assertIn("?", figure.data[0].name)
                return {"selection": {"points": [{"customdata": list(identity)}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=selected_chart):
            app.run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            records = next(table.value for table in app.dataframe if "stint_lap" in table.value.columns)
            self.assertEqual(len(records), 6)
            self.assertEqual(set(records["lap_number"]), {2, 3})
            self.assertEqual(records["stint_lap"].tolist(), [1, 2, 1, 2, 1, 2])
            self.assertEqual(app.selectbox(key="degradation_source_destination").value, identity)
            details = [table.value for table in app.dataframe if "stint_lap" in table.value.columns][-1]
            self.assertEqual(details["lap_number"].tolist(), [3])
            self.assertTrue(pd.isna(details.iloc[0]["rear_tyre"]))
            self.assertEqual(details.iloc[0]["lap_time"], "1:44.000")
            manual = ("por-race", "rider-2", 2)
            app.selectbox(key="degradation_source_destination").set_value(manual).run()
            app.button(key="race_open_circuit").click().run()
            app.button(key="return_to_report").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="degradation_source_destination").value, manual)
            missing_run = True
            st.cache_data.clear()
            app.run()
            self.assertFalse(app.exception)
            records = next(table.value for table in app.dataframe if "stint_lap" in table.value.columns)
            self.assertEqual(len(records), 4)
            self.assertEqual(set(records["rider_id"]), {"rider-1", "rider-2"})
            self.assertTrue(records["run_number"].notna().all())

    def test_gap_and_rank_points_expose_full_raw_prefixes_not_one_lap_identity(self):
        def timing_query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT event_id, short_name" in sql:
                rows["circuit_name"] = "Circuito de Jerez - Ángel Nieto"
                rows["circuit_place"] = "Jerez"
            if "SELECT c.position" in sql:
                rows["rider_id"] = ["rider-1", "rider-2", "rider-3"]
            if "l.lap_number, l.lap_time" in sql:
                for rider in (1, 2, 3):
                    rows.loc[rows["rider_id"].eq(f"rider-{rider}"), "lap_time"] = (
                        "1:45.000" if rider == 3 else "1:40.000")
                pit = rows["rider_id"].eq("rider-1") & rows["lap_number"].eq(2)
                rows.loc[pit, "lap_time"] = "2:30.000"
                rows.loc[pit, "is_pit"] = True
            return rows

        self.read_sql.side_effect = timing_query
        app = self.start_race_analysis()
        app.multiselect(key="lap_r").set_value(["Sample Rider 1", "Sample Rider 2"]).run()
        native_plotly = st.plotly_chart
        prefix = json.dumps(["Sample Rider 1", 3])

        def selected_chart(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if kwargs.get("key", "").startswith("cumulative_gap_"):
                self.assertEqual(figure.data[0].customdata[-1].tolist(), [prefix])
                self.assertEqual(figure.data[0].y[-1], 50)
                return {"selection": {"points": [{"customdata": [prefix]}]}}
            if kwargs.get("key", "").startswith("position_comparison_"):
                self.assertEqual(figure.data[0].customdata[-1].tolist(), [prefix])
                self.assertEqual(figure.data[0].y[-1], 3)
                return {"selection": {"points": [{"customdata": [prefix]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=selected_chart):
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="gap_source_prefix").value, prefix)
            records = [table.value for table in app.dataframe if "lap_number" in table.value.columns][-1]
            self.assertEqual(len(records), 6)
            self.assertEqual(set(records["rider_id"]), {"rider-1", "rider-2"})
            self.assertEqual(records["lap_sec"].sum(), 650)
            raw = ("por-race", "rider-1", 2)
            app.selectbox(key="gap_source_destination").set_value(raw).run()
            details = [table.value for table in app.dataframe if "lap_number" in table.value.columns][-1]
            self.assertTrue(details.iloc[0]["is_pit"])
            self.assertEqual(details.iloc[0]["lap_time"], "2:30.000")
            app.button(key="race_open_circuit").click().run()
            app.button(key="return_to_report").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="gap_source_prefix").value, prefix)
            self.assertEqual(app.selectbox(key="gap_source_destination").value, raw)
            app.radio(key="view_nav_race").set_value("viz_position").run()
            app.multiselect(key="pos_r").set_value(["Sample Rider 1"]).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="position_source_prefix").value, prefix)
            records = next(table.value for table in app.dataframe if "lap_number" in table.value.columns)
            self.assertEqual(len(records), 9)
            self.assertEqual(set(records["rider_id"]), {"rider-1", "rider-2", "rider-3"})
            self.assertEqual(records["lap_sec"].sum(), 965)
            eligibility = next(table.value for table in app.dataframe if "total_laps" in table.value.columns)
            self.assertEqual(eligibility["rider_id"].tolist(), ["rider-1", "rider-2", "rider-3"])
            first_lap = json.dumps(["Sample Rider 1", 1])
            app.selectbox(key="position_source_prefix").set_value(first_lap).run()
            records = next(table.value for table in app.dataframe if "lap_number" in table.value.columns)
            self.assertEqual(len(records), 3)
            first_input = ("por-race", "rider-2", 1)
            app.selectbox(key="position_source_destination").set_value(first_input).run()
            app.button(key="race_open_circuit").click().run()
            app.button(key="return_to_report").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.multiselect(key="pos_r").value, ["Sample Rider 1"])
            self.assertEqual(app.selectbox(key="position_source_prefix").value, first_lap)
            self.assertEqual(app.selectbox(key="position_source_destination").value, first_input)

    def test_position_prefix_bounds_51_eligibility_and_lap_inputs_and_restores_both_pages(self):
        def large_timing_query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT event_id, short_name" in sql:
                rows["circuit_name"] = "Circuito de Jerez - Ángel Nieto"
                rows["circuit_place"] = "Jerez"
            if "SELECT c.position" in sql:
                template = rows.iloc[0].to_dict()
                rows = pd.DataFrame([
                    dict(template, rider=f"Rank Rider {index:03d}", rider_id=f"rider-{index:03d}",
                         position=index, total_laps=1)
                    for index in range(1, 52)
                ])
            if "l.lap_number, l.lap_time" in sql:
                template = rows.iloc[0].to_dict()
                rows = pd.DataFrame([
                    dict(template, rider=f"Rank Rider {index:03d}", rider_id=f"rider-{index:03d}",
                         lap_number=1, lap_time=f"{(100 + index) // 60}:{(100 + index) % 60:02d}.000")
                    for index in range(1, 52)
                ])
            return rows

        self.read_sql.side_effect = large_timing_query
        app = self.start_app()
        app.session_state["selected_view_nav_race"] = "viz_position"
        app.selectbox(key="nav_group").set_value("nav_race").run()
        app.selectbox(key="sb_gp").set_value("por").run()
        app.multiselect(key="pos_r").set_value(["Rank Rider 001"]).run()
        prefix = json.dumps(["Rank Rider 001", 1])
        app.selectbox(key="position_source_prefix").set_value(prefix).run()
        self.assertFalse(app.exception)
        eligibility = next(table.value for table in app.dataframe if "total_laps" in table.value.columns)
        laps = next(table.value for table in app.dataframe if "lap_number" in table.value.columns)
        self.assertEqual(len(eligibility), 50)
        self.assertEqual(len(laps), 50)
        self.assertEqual(len(app.selectbox(key="position_source_destination").options), 50)
        app.number_input(key="position_eligibility_page").set_value(2).run()
        app.number_input(key="position_source_destination_page").set_value(2).run()
        eligibility = next(table.value for table in app.dataframe if "total_laps" in table.value.columns)
        laps = next(table.value for table in app.dataframe if "lap_number" in table.value.columns)
        self.assertEqual(eligibility["rider_id"].tolist(), ["rider-051"])
        self.assertEqual(laps["rider_id"].tolist(), ["rider-051"])
        self.assertEqual(len(app.selectbox(key="position_source_destination").options), 1)
        raw = ("por-race", "rider-051", 1)
        app.selectbox(key="position_source_destination").set_value(raw).run()
        app.button(key="race_open_circuit").click().run()
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="position_source_prefix").value, prefix)
        self.assertEqual(app.number_input(key="position_eligibility_page").value, 2)
        self.assertEqual(app.number_input(key="position_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="position_source_destination").value, raw)

    def test_profile_contributors_match_classic_counts_without_source_or_score_gate(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        function = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                        and node.name == "profile_contributors")
        namespace = {}
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(DASHBOARD), "exec"), namespace)
        contributors = namespace["profile_contributors"]
        career = pd.DataFrame([
            dict(session_type="RAC", position=1, points=None, session_id="historic", source_kind="external",
                 category="500cc", season_year=1989, status="OUTSTND", session_status="CANCELLED"),
            dict(session_type="RAC", position=3, points=0, session_id="modern", source_kind="official-api",
                 category="MotoGP", season_year=2026, status="INSTND", session_status="FINISHED"),
            dict(session_type="SPR", position=1, points=12, session_id="sprint", source_kind="official-api+external",
                 category="MotoGP", season_year=2026, status="INSTND", session_status="FINISHED"),
            dict(session_type="Q", position=1, points=None, session_id="qualifying", source_kind="official-api",
                 category="MotoGP", season_year=2026, status="INSTND", session_status="FINISHED"),
        ])
        expected = {
            "classic_gp_wins": ["historic"], "classic_gp_podiums": ["historic", "modern"],
            "classic_gp_appearances": ["historic", "modern"], "classic_sprint_wins": ["sprint"],
            "classic_sprint_appearances": ["sprint"],
        }
        for metric, sessions in expected.items():
            with self.subTest(metric=metric):
                records = contributors(career, metric)
                self.assertEqual(records["session_id"].tolist(), sessions)
        self.assertTrue(pd.isna(contributors(career, "classic_gp_wins").iloc[0]["points"]))
        self.assertEqual(contributors(career, "classic_gp_wins").iloc[0]["source_kind"], "external")
        scoped = career[career["category"].eq("MotoGP") & career["season_year"].eq(2026)]
        self.assertEqual(contributors(scoped, "classic_gp_podiums")["session_id"].tolist(), ["modern"])

    def test_profile_contributor_table_follows_year_class_and_exact_record_scope(self):
        app = self.start_app()
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        app.multiselect(key="profile_categories").set_value(["MotoGP"]).run()
        app.selectbox(key="pp_yr").set_value(2026)
        app.selectbox(key="profile_evidence_metric").set_value("classic_gp_podiums").run()
        self.assertFalse(app.exception)
        source_panel = next(panel for panel in app.expander
                            if panel.label == get_translator("en")("contributing_records"))
        evidence = [table.value for table in source_panel.get("dataframe")
                    if set(["session_id", "circuit_key", "source_kind"]).issubset(table.value.columns)]
        self.assertEqual(len(evidence), 1)
        self.assertEqual(evidence[0]["session_id"].tolist(), ["2026-MotoGP"])
        self.assertEqual(evidence[0]["source_row"].tolist(), [1])
        self.assertEqual(evidence[0]["category"].tolist(), ["MotoGP"])
        self.assertEqual(evidence[0]["points"].tolist(), [16])
        self.assertEqual(evidence[0]["source_kind"].tolist(), ["official-api"])
        self.assertEqual(app.metric[3].value, "1")
        app.selectbox(key="profile_evidence_destination").set_value(("2026-MotoGP", "sample-rider")).run()
        self.assertFalse(app.exception)
        self.assertTrue(app.button(key="profile_evidence_destination_open"))
        links = [link.value for link in app.get("link_button")
                 if "view=results" in getattr(link.proto, "url", "")]
        self.assertTrue(links)

    def test_profile_chart_selection_resolves_exact_scoped_source_not_gp_label(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        function = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                        and node.name == "selected_race_record")
        namespace = {}
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(DASHBOARD), "exec"), namespace)
        select = namespace["selected_race_record"]
        rows = pd.DataFrame([
            dict(session_id="race-1", rider_id="rider-1", short_name="SPA", position=1),
            dict(session_id="race-restarted", rider_id="rider-1", short_name="SPA", position=2),
        ])
        record = select([{"customdata": ["race-restarted", "rider-1"]}], rows)
        self.assertEqual((record["session_id"], record["position"]), ("race-restarted", 2))
        self.assertIsNone(select([], rows))
        self.assertIsNone(select([{}, {}], rows))
        with self.assertRaises(ValueError):
            select([{"customdata": ["unrelated-race", "rider-1"]}], rows)
        with self.assertRaises(ValueError):
            select([{"customdata": ["race-1", "rider-1"]}], pd.concat([rows, rows]))

    def test_profile_exact_race_keyboard_action_and_return(self):
        def linked_query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT event_id, short_name" in sql:
                rows.loc[0, "event_id"] = "2026-qat"
            if "SELECT session_id, session_type" in sql:
                rows["session_id"] = "2026-Moto2"
            if "SELECT c.position" in sql:
                rows["rider_id"] = ["sample-rider", "sample-rider-2", "sample-rider-3"]
            return rows
        self.read_sql.side_effect = linked_query
        app = self.start_app()
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        app.selectbox(key="profile_race_destination").set_value(("2026-Moto2", "sample-rider")).run()
        self.assertFalse(app.exception)
        source_cards = [table.value for table in app.dataframe if "session_id" in table.value.columns]
        self.assertTrue(any(table["session_id"].tolist() == ["2026-Moto2"] for table in source_cards))
        app.button(key="profile_race_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.radio(key="view_nav_race").value, "viz_classification")
        self.assertEqual(app.selectbox(key="sb_sess").value, "Race")
        self.assertEqual(app.session_state["selected_category"], "intermediate")
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["sample-rider"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="view_nav_riders").value, "viz_profile")
        self.assertEqual(app.selectbox(key="profile_race_destination").value, ("2026-Moto2", "sample-rider"))

    def test_circuit_deep_link_applies_exact_key_class_year_and_language(self):
        key = circuit_key("Circuito de Jerez - Ángel Nieto", "Jerez")
        metadata = pd.DataFrame([
            dict(event_id=f"jerez-{year}", circuit_name="Circuito de Jerez - Ángel Nieto",
                 circuit_place="Jerez", country_name="Spain", season_year=year)
            for year in (2025, 2026)
        ] + [dict(event_id="montjuic", circuit_name="Montjuïc", circuit_place="Barcelona",
                  country_name="Spain", season_year=2026)])
        missing_requested_event = False

        def linked_query(sql, conn=None, params=None):
            if "SELECT event_id, circuit_name, circuit_place, season_year" in sql:
                return metadata.drop(columns=["country_name"]).copy()
            if "SELECT event_id, circuit_name, circuit_place, country_name" in sql:
                return metadata[metadata["event_id"].ne("jerez-2026")].copy() if missing_requested_event else metadata.copy()
            rows = sample_query(sql, conn, params)
            if "SELECT e.circuit_name, e.short_name" in sql:
                rows["event_id"] = rows["season_year"].map(lambda year: f"jerez-{year}")
                rows = rows[rows["event_id"].isin(params)]
            return rows
        self.read_sql.side_effect = linked_query
        app = AppTest.from_file(str(DASHBOARD), default_timeout=30)
        app.query_params.update(view="circuits", circuit=key, season="2026", category="premier",
                                **{"class": "MotoGP", "lang": "es"})
        app.run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.selectbox(key="circuit_selection").value, key)
        self.assertEqual(app.session_state["lang"] if "lang" in app.session_state else app.selectbox(key="language").value,
                         "🇪🇸 Español")
        self.assertEqual(app.session_state["_circuit_year"], 2026)
        result_queries = [call for call in self.read_sql.call_args_list
                          if "SELECT e.circuit_name, e.short_name" in call.args[0]]
        self.assertTrue(result_queries)
        self.assertTrue(all("=N'MotoGP'" in call.args[0] for call in result_queries))
        self.assertTrue(all(call.kwargs["params"] == ["jerez-2026"] for call in result_queries))
        self.assertEqual(displayed_years(app.dataframe[0].value["Year"]).tolist(), [2026])
        evidence = next(table.value for table in app.dataframe if "event_id" in table.value.columns)
        self.assertEqual(evidence["event_id"].tolist(), ["jerez-2026"])
        missing_requested_event = True
        app.query_params.update(lang="it")
        app.run()
        self.assertTrue(app.error)
        self.assertFalse(app.exception)
        missing_requested_event = False
        app.query_params.update(circuit="unrecognized")
        app.run()
        self.assertTrue(app.error)
        self.assertFalse(app.exception)

    def test_exact_session_link_does_not_guess_between_restarted_labels(self):
        session_id = "00000000-0000-0000-0000-000000000001"
        other_session = "00000000-0000-0000-0000-000000000003"
        event_id = "00000000-0000-0000-0000-000000000002"
        rider_id = "f55b433d-38b8-4d1d-bb3a-a709c82a0260"
        missing_labels = False

        def linked_query(sql, conn=None, params=None):
            if "SELECT s.session_id, s.event_id, s.category, e.season_year" in sql:
                return pd.DataFrame([dict(session_id=session_id, event_id=event_id,
                                         category="MotoGP", season_year=2026)])
            if "SELECT rider_id FROM riders WHERE" in sql or "UNION SELECT l.rider_id" in sql:
                return pd.DataFrame({"rider_id": [rider_id]})
            if "SELECT event_id, short_name" in sql:
                rows = sample_query(sql, conn, params).iloc[:1].copy()
                rows["event_id"] = event_id
                return rows
            if "SELECT session_id, session_type" in sql:
                rows = sample_query(sql, conn, params)
                rows["session_id"] = session_id
                if missing_labels:
                    rows["session_label"] = None
                return pd.concat([rows, rows.assign(session_id=other_session)], ignore_index=True)
            rows = sample_query(sql, conn, params)
            if "SELECT c.position" in sql:
                rows["rider_id"] = [rider_id, "other-rider", "third-rider"]
            if "l.lap_number, l.lap_time" in sql:
                rows["rider_id"] = rows["rider"].map({
                    "Sample Rider 1": rider_id, "Sample Rider 2": "other-rider", "Sample Rider 3": "third-rider",
                })
            return rows

        self.read_sql.side_effect = linked_query
        app = AppTest.from_file(str(DASHBOARD), default_timeout=30)
        app.query_params.update(view="results", session=session_id, event=event_id, season="2026",
                                category="premier", highlight=rider_id)
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="view_nav_race").value, "viz_classification")
        self.assertEqual(app.selectbox(key="sb_gp").value, event_id)
        self.assertEqual(app.selectbox(key="sb_sess").value, f"Race · {session_id}")
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), [rider_id])
        classification_calls = [call for call in self.read_sql.call_args_list if "SELECT c.position" in call.args[0]]
        self.assertTrue(all(call.kwargs["params"][1] == session_id for call in classification_calls))
        missing_labels = True
        app.query_params.update(clawpilotTheme="light")
        app.run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="sb_sess").value, session_id)
        app.query_params.update(view="laps", riders="", highlight=rider_id)
        app.run()
        self.assertFalse(app.exception)
        self.assertIn(get_translator("en")("no_lap_data"), [info.value for info in app.info])
        app.query_params.update(event="00000000-0000-0000-0000-000000000099")
        app.run()
        self.assertTrue(app.error)
        self.assertFalse(app.exception)

    def test_linked_timing_selectors_keep_all_21_ids_and_manual_subset_empty_return(self):
        session_id = "30000000-0000-0000-0000-000000000001"
        event_id = "20000000-0000-0000-0000-000000000001"
        identities = [f"10000000-0000-0000-0000-{index:012d}" for index in range(1, 23)]
        requested = identities[:21]
        names = [f"Requested Rider {index}" for index in range(1, 22)]

        def linked_query(sql, conn=None, params=None):
            if "SELECT s.session_id, s.event_id, s.category, e.season_year" in sql:
                return pd.DataFrame([dict(session_id=session_id, event_id=event_id,
                                         category="MotoGP", season_year=2026)])
            if "SELECT rider_id FROM riders WHERE" in sql:
                return pd.DataFrame({"rider_id": [params[0]]})
            if "UNION SELECT l.rider_id" in sql:
                return pd.DataFrame({"rider_id": [params[1]]})
            rows = sample_query(sql, conn, params)
            if "SELECT event_id, short_name" in sql:
                rows = rows.iloc[:1].copy()
                rows["event_id"] = event_id
                rows["circuit_name"] = "Circuito de Jerez - Ángel Nieto"
                rows["circuit_place"] = "Jerez"
            if "SELECT session_id, session_type" in sql:
                rows["session_id"] = session_id
            if "SELECT c.position" in sql:
                template = rows.iloc[0].to_dict()
                rows = pd.DataFrame([
                    dict(template, rider=name, rider_id=identity, position=index,
                         points=26 - index, total_laps=3)
                    for index, (name, identity) in enumerate(zip(names, requested), 1)
                ])
            if "l.lap_number, l.lap_time" in sql:
                template = rows.iloc[0].to_dict()
                rows = pd.DataFrame([
                    dict(template, rider=f"Requested Rider {index}", rider_id=identity,
                         session_id=session_id, event_id=event_id, lap_number=lap,
                         lap_time=f"1:{40 + index % 10:02d}.{lap:03d}",
                         speed_kmh=320 + index)
                    for index, identity in enumerate(identities, 1) for lap in range(1, 4)
                ])
            return rows

        self.read_sql.side_effect = linked_query
        app = AppTest.from_file(str(DASHBOARD), default_timeout=60)
        app.query_params.update(view="laps", session=session_id, event=event_id, season="2026",
                                category="premier", riders=",".join(requested), **{"class": "MotoGP"})
        app.run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(set(app.multiselect(key="lap_r").value), set(names))
        self.assertEqual(set(app.multiselect(key="lap_r").options), set(names))

        def lap_trace_names():
            figure = next(json.loads(item.proto.spec) for item in app.get("plotly_chart")
                          if json.loads(item.proto.spec)["layout"].get("title", {}).get("text")
                          == get_translator("en")("lap_time_per_lap"))
            return {trace["name"] for trace in figure["data"]}

        self.assertEqual(lap_trace_names(), set(names))
        subset = [names[0], names[6], names[-1]]
        for selection in (subset, []):
            app.multiselect(key="lap_r").set_value(selection).run()
            self.assertFalse(app.exception)
            if selection:
                self.assertEqual(lap_trace_names(), set(selection))
            app.button(key="race_open_circuit").click().run()
            app.button(key="return_to_report").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.multiselect(key="lap_r").value, selection)
            self.assertEqual(app.session_state["_requested_rider_ids"], requested)
            if selection:
                self.assertEqual(lap_trace_names(), set(selection))
            else:
                self.assertFalse(any(json.loads(item.proto.spec)["layout"].get("title", {}).get("text")
                                     == get_translator("en")("lap_time_per_lap")
                                     for item in app.get("plotly_chart")))

        filters = dict(selected_category="premier", sel_year=2026, sel_event_id=event_id,
                       _category_scope="premier", _requested_session_id=session_id,
                       _requested_event_id=event_id, _linked_session_scope=session_id,
                       _requested_rider_ids=requested)
        for view, key in [
            ("viz_position", "pos_r"), ("viz_distribution", "dist_r"),
            ("viz_tyredeg", "tyre_r"), ("viz_speed", "spd_r"),
        ]:
            saved = dict(app.session_state["_view_filters"])
            saved[view] = filters.copy()
            app.session_state["_view_filters"] = saved
            app.radio(key="view_nav_race").set_value(view).run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertEqual(set(app.multiselect(key=key).value), set(names))
        app.multiselect(key="spd_r").set_value([]).run()
        self.assertFalse(app.exception)
        speed_chart = next(json.loads(item.proto.spec) for item in app.get("plotly_chart")
                           if json.loads(item.proto.spec)["layout"].get("title", {}).get("text")
                           == get_translator("en")("max_speed_per_rider"))
        self.assertEqual(set(speed_chart["data"][0]["x"]), set(names))
        app.query_params.update(view="laps", riders="")
        app.run()
        self.assertFalse(app.exception)
        self.assertIn(get_translator("en")("no_lap_data"), [info.value for info in app.info])

    def test_timing_rider_initialization_preserves_native_defaults_and_existing_empty_state(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        helper = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                      and node.name == "initialize_timing_riders")
        state = {}
        namespace = {"st": Mock(session_state=state)}
        exec(compile(ast.Module(body=[helper], type_ignores=[]), str(DASHBOARD), "exec"), namespace)
        initialize = namespace["initialize_timing_riders"]
        names = [f"Rider {index}" for index in range(21)]
        initialize("lap_r", names, names[:5])
        self.assertEqual(state["lap_r"], names[:5])
        state["_requested_rider_ids"] = [f"id-{index}" for index in range(21)]
        state.pop("lap_r")
        initialize("lap_r", names, names[:5])
        self.assertEqual(state["lap_r"], names)
        for manual in (names[3:6], []):
            state["lap_r"] = manual
            initialize("lap_r", names, names[:5])
            self.assertEqual(state["lap_r"], manual)
        state["_requested_rider_ids"] = []
        initialize("dist_r", [], names[:8])
        self.assertEqual(state["dist_r"], [])

    def test_report_navigation_restores_scope_and_supports_same_report_entities(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        names = {"navigate_report", "return_to_report", "activate_view_scope"}
        helpers = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
        keys = next(node for node in tree.body if isinstance(node, ast.Assign)
                    and any(isinstance(target, ast.Name) and target.id == "VIEW_FILTER_KEYS" for target in node.targets))
        namespace = {"DEPENDENT_WIDGETS": ("pp_yr", "pc"), "RACE_VIEWS": (), "NAV_GROUPS": {
            "nav_riders": ["viz_profile"], "nav_history": ["viz_circuits"],
        }}
        exec(compile(ast.Module(body=[keys, *helpers], type_ignores=[]), str(DASHBOARD), "exec"), namespace)
        state = {"_filter_view": "viz_profile", "nav_group": "nav_riders",
                 "profile_rider": "first-id", "profile_categories": ["Moto2"],
                 "pp_yr": 2025, "language": "Spanish", "pc": ["jerez"]}
        namespace["navigate_report"](state, "nav_riders", "viz_profile",
                                     {"profile_rider": "second-id", "pp_yr": 2026})
        namespace["activate_view_scope"](state, "viz_profile")
        self.assertEqual(state["profile_rider"], "second-id")
        namespace["return_to_report"](state)
        namespace["activate_view_scope"](state, "viz_profile")
        self.assertEqual(state["profile_rider"], "first-id")
        self.assertEqual(state["pp_yr"], 2025)
        self.assertEqual(state["profile_categories"], ["Moto2"])
        self.assertEqual(state["pc"], ["jerez"])
        self.assertEqual(state["language"], "Spanish")
        self.assertEqual(state["_report_history"], [])
        with self.assertRaises(ValueError):
            namespace["navigate_report"](state, "nav_riders", "arbitrary", {})

    def test_home_rider_link_and_return_preserve_season_and_language(self):
        app = self.start_app()
        app.selectbox(key="language").select("🇪🇸 Español").run()
        app.selectbox(key="sb_year").set_value(2026).run()
        app.button(key="home_rider_sample-rider").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="profile_rider").value, "sample-rider")
        self.assertEqual(app.selectbox(key="pp_yr").value, 2026)
        self.assertEqual(app.multiselect(key="profile_categories").value, ["MotoGP"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="home_view").value, "home_championship")
        self.assertEqual(app.selectbox(key="sb_year").value, 2026)
        self.assertEqual(app.selectbox(key="language").value, "🇪🇸 Español")

    def test_bar_source_validation_avoids_per_group_full_cohort_scans(self):
        groups = pd.DataFrame([
            dict(source_group_id=f"group-{index}", Item="Rider", wins=1,
                 pts=None if index % 3 == 0 else 24, source_count=2)
            for index in range(1000)
        ])
        records = pd.DataFrame([
            dict(source_group_id=row.source_group_id, session_type=session,
                 position=1 if session == "RAC" else 3,
                 points=None if pd.isna(row.pts) else 25 if session == "RAC" else -1)
            for row in groups.itertuples() for session in ("RAC", "SPR")
        ])
        streamlit = Mock(session_state={})
        streamlit.expander.return_value = nullcontext()
        streamlit.selectbox.side_effect = lambda *args, **kwargs: (
            "ranking" if kwargs["key"] == "bar_race_source_frame" else "all"
        )
        streamlit.error.side_effect = AssertionError
        namespace = {
            "st": streamlit, "pd": pd, "math": math, "t": lambda key, **kwargs: key,
            "load_bar_race_source_rows": Mock(return_value=records.copy()),
            "page_source_records": Mock(side_effect=lambda rows, *args, **kwargs: rows.head(50)),
            "render_session_actions": Mock(),
        }
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        function = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                        and node.name == "render_bar_race_sources")
        if "st" in namespace:
            namespace.setdefault("render_dataframe", namespace["st"].dataframe)
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(DASHBOARD), "exec"), namespace)
        original_eq = pd.Series.eq
        full_scans = []

        def count_scan(series, other, *args, **kwargs):
            if series.name == "source_group_id" and len(series) == len(records):
                full_scans.append(other)
            return original_eq(series, other, *args, **kwargs)

        with patch.object(pd.Series, "eq", count_scan):
            namespace["render_bar_race_sources"](groups, [], {}, False, True, "premier")
        self.assertLessEqual(len(full_scans), 1)
        validated = namespace["page_source_records"].call_args.args[0]
        self.assertEqual(len(validated), len(records))
        self.assertEqual(validated["metric_input"].tolist(), [True, False] * len(groups))
        pd.testing.assert_series_equal(validated["points"], records["points"])

    def test_bar_grouped_validation_preserves_nulls_and_rejects_changed_inputs(self):
        groups = pd.DataFrame([
            dict(source_group_id="zero-negative", Item="Rider", wins=1, pts=-2, source_count=2),
            dict(source_group_id="missing", Item="Rider", wins=1, pts=None, source_count=2),
            dict(source_group_id="strings", Item="Rider", wins=0, pts=4, source_count=2),
        ])
        records = pd.DataFrame([
            dict(source_group_id="zero-negative", session_type="RAC", position=1, points=0),
            dict(source_group_id="missing", session_type="RAC", position=1, points=None),
            dict(source_group_id="strings", session_type="RAC", position=2, points="1.5"),
            dict(source_group_id="zero-negative", session_type="SPR", position=1, points=-2),
            dict(source_group_id="missing", session_type="SPR", position=None, points=None),
            dict(source_group_id="strings", session_type="SPR", position=1, points="2.5"),
        ], index=[8, 2, 7, 1, 9, 4])
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        function = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                        and node.name == "render_bar_race_sources")

        def invoke(rows):
            streamlit = Mock(session_state={})
            streamlit.expander.return_value = nullcontext()
            streamlit.selectbox.side_effect = lambda *args, **kwargs: (
                "ranking" if kwargs["key"] == "bar_race_source_frame" else "all"
            )
            streamlit.stop.side_effect = ValueError("validation stopped")
            namespace = {
                "st": streamlit, "pd": pd, "math": math,
                "t": lambda key, **kwargs: kwargs.get("reason", key),
                "load_bar_race_source_rows": Mock(return_value=rows.copy()),
                "page_source_records": Mock(side_effect=lambda values, *args, **kwargs: values),
                "render_session_actions": Mock(),
            }
            if "st" in namespace:
                namespace.setdefault("render_dataframe", namespace["st"].dataframe)
            exec(compile(ast.Module(body=[function], type_ignores=[]), str(DASHBOARD), "exec"), namespace)
            return streamlit, namespace

        streamlit, namespace = invoke(records)
        namespace["render_bar_race_sources"](groups, [], {}, False, True, "premier")
        streamlit.error.assert_not_called()
        validated = namespace["page_source_records"].call_args.args[0]
        pd.testing.assert_frame_equal(validated.drop(columns="metric_input"), records)
        self.assertEqual(validated["metric_input"].tolist(), [True, True, False, False, False, False])
        for mutation, message in (
            ("missing row", "SQL group counts"),
            ("unexpected group", "SQL group counts"),
            ("changed points", "SQL groups"),
            ("changed wins", "SQL groups"),
            ("malformed points", None),
        ):
            with self.subTest(mutation=mutation):
                changed = records.copy()
                if mutation == "missing row":
                    changed = changed.iloc[1:]
                elif mutation == "unexpected group":
                    changed.loc[8, "source_group_id"] = "unexpected"
                elif mutation == "changed points":
                    changed.loc[8, "points"] = 5
                elif mutation == "changed wins":
                    changed.loc[8, "position"] = 2
                else:
                    changed.loc[8, "points"] = "not-a-score"
                streamlit, namespace = invoke(changed)
                with self.assertRaises(ValueError):
                    namespace["render_bar_race_sources"](groups, [], {}, False, True, "premier")
                namespace["page_source_records"].assert_not_called()
                if message:
                    self.assertIn(message, streamlit.error.call_args.args[0])

    def test_removed_widget_callback_preserves_restored_semantic_selection(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)
                     and node.name in ("activate_view_scope", "remember_selection")]
        for widget, semantic, restored, changed in (
            ("sb_year", "sel_year", 2026, 2025),
            ("sb_gp", "sel_event_id", "restored-event", "new-event"),
        ):
            with self.subTest(widget=widget):
                state = {
                    "_filter_view": "viz_classification",
                    "_view_filters": {"viz_teams": {semantic: restored}},
                    widget: changed, semantic: changed,
                }
                namespace = {
                    "__name__": "dashboard_callback_test",
                    "st": Mock(session_state=state), "logging": logging,
                    "VIEW_FILTER_KEYS": ("sb_year", "sel_year", "sb_gp", "sel_event_id"),
                    "RACE_VIEWS": ("viz_classification",),
                }
                exec(compile(ast.Module(body=functions, type_ignores=[]),
                             str(DASHBOARD), "exec"), namespace)
                namespace["activate_view_scope"](state, "viz_teams")
                self.assertNotIn(widget, state)
                with self.assertLogs("dashboard_callback_test", level="DEBUG"):
                    namespace["remember_selection"](widget, semantic)
                self.assertEqual(state[semantic], restored)
                self.assertNotIn(widget, state)
                for value in (None, changed):
                    state[widget] = value
                    namespace["remember_selection"](widget, semantic)
                    self.assertEqual(state[semantic], value)

    def test_race_circuit_link_and_return_keep_event_and_session(self):
        def matching_circuit(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT event_id, short_name" in sql:
                rows["circuit_name"] = "Circuito de Jerez - Ángel Nieto"
                rows["circuit_place"] = "Jerez"
            return rows
        self.read_sql.side_effect = matching_circuit
        app = self.start_race_analysis()
        app.button(key="race_open_circuit").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="view_nav_history").value, "viz_circuits")
        self.assertEqual(app.selectbox(key="circuit_selection").value, "jerez")
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="view_nav_race").value, "viz_laptimes")
        self.assertEqual(app.selectbox(key="sb_gp").value, "por")
        self.assertEqual(app.selectbox(key="sb_sess").value, "Race")

    def test_profile_season_link_uses_actual_class_and_returns_to_same_rider(self):
        app = self.start_app()
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        app.selectbox(key="profile_season_destination").set_value((2026, "Moto2")).run()
        self.read_sql.reset_mock()
        app.button(key="profile_open_championship").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="sb_category").value, "intermediate")
        self.assertEqual(app.selectbox(key="sb_year").value, 2026)
        self.assertEqual(app.session_state["_championship_class"], "Moto2")
        scoped_queries = [call for call in self.read_sql.call_args_list
                          if "SUM(cl.points) AS race_pts" in call.args[0]
                          or "FROM championship_standings cs JOIN riders" in call.args[0]]
        self.assertEqual(len(scoped_queries), 2)
        self.assertTrue(all(call.kwargs["params"] == [2026, "Moto2"] for call in scoped_queries))
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="profile_rider").value, "sample-rider")
        self.assertEqual(app.multiselect(key="profile_categories").value, ["Moto2", "Moto3", "MotoGP"])

    def test_career_and_season_points_markers_select_exact_class_with_keyboard_and_return(self):
        native_plotly = st.plotly_chart
        channel = "career"
        selected = (2026, "Moto2")

        def selected_chart(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            key = kwargs.get("key", "")
            if channel == "career" and key.startswith("profile_career_seasons_"):
                return {"selection": {"points": [{"customdata": [
                    1, 0, 0, "—", selected[1], json.dumps(list(selected)),
                ]}]}}
            if channel == "points" and key.startswith("profile_season_points_"):
                return {"selection": {"points": [{"customdata": [json.dumps(list(selected))]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=selected_chart):
            app = self.start_app()
            app.selectbox(key="nav_group").set_value("nav_riders").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="profile_season_destination").value, selected)
            self.assertEqual(app.selectbox(key="profile_season_source_metric").value, "races")
            app.selectbox(key="profile_season_destination").set_value((2025, "Moto3")).run()
            self.assertEqual(app.selectbox(key="profile_season_destination").value, (2025, "Moto3"))
            channel, selected = "points", (2026, "MotoGP")
            app.run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="profile_season_destination").value, selected)
            self.assertEqual(app.selectbox(key="profile_season_source_metric").value, "points")
            app.button(key="profile_open_championship").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.session_state["_championship_class"], "MotoGP")
            app.button(key="return_to_report").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="profile_season_destination").value, selected)
            self.assertEqual(app.selectbox(key="profile_season_source_metric").value, "points")
            panel = next(panel for panel in app.expander
                         if panel.label == get_translator("en")("explore_season_report"))
            self.assertTrue(panel.proto.expanded)

    def test_profile_season_inputs_page_and_exact_sprint_return_preserve_unavailable_points(self):
        selected_session, selected_event = "source-050", "event-050"

        def season_query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT e.season_year, e.short_name, e.date_end, s.session_type" in sql:
                base = rows[rows["category"].eq("MotoGP")].iloc[0].to_dict()
                return pd.DataFrame([
                    {**base, "session_id": f"source-{index:03d}", "event_id": f"event-{index:03d}",
                     "session_type": "RAC" if index < 50 else "SPR",
                     "session_label": "Race" if index < 50 else "Sprint",
                     "points": None if index == 0 else 7}
                    for index in range(61)
                ])
            if "SELECT event_id, short_name" in sql:
                rows.loc[0, "event_id"] = selected_event
            if "SELECT session_id, session_type" in sql:
                rows["session_id"] = selected_session
                rows["session_type"] = "SPR"
            if "SELECT c.position" in sql:
                rows["rider_id"] = ["sample-rider", "sample-rider-2", "sample-rider-3"]
                rows.loc[0, "points"] = 7
            return rows

        self.read_sql.side_effect = season_query
        app = self.start_app()
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        app.selectbox(key="profile_season_destination").set_value((2026, "MotoGP")).run()
        app.selectbox(key="profile_season_source_metric").set_value("points").run()
        panel = next(panel for panel in app.expander
                     if panel.label == get_translator("en")("explore_season_report"))
        records = next(table.value for table in panel.get("dataframe")
                       if "session_id" in table.value.columns)
        self.assertEqual(len(records), 50)
        self.assertTrue(pd.isna(records.iloc[0]["points"]))
        app.number_input(key="profile_season_source_destination_page").set_value(2).run()
        panel = next(panel for panel in app.expander
                     if panel.label == get_translator("en")("explore_season_report"))
        records2 = next(table.value for table in panel.get("dataframe")
                        if "session_id" in table.value.columns)
        self.assertEqual(len(records2), 11)
        self.assertEqual(records2["source_row"].tolist(), list(range(51, 62)))
        self.assertTrue(set(records["session_id"]).isdisjoint(records2["session_id"]))
        number = next(item for item in app.number_input
                      if item.key.startswith("profile_season_source_destination_row_lookup_"))
        number.set_value(51).run()
        next(item for item in app.button
             if item.key.startswith("profile_season_source_destination_row_lookup_open_")).click().run()
        self.assertEqual(app.selectbox(key="profile_season_source_destination").value,
                         (selected_session, "sample-rider"))
        app.button(key="profile_season_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertTrue(any(
            "SELECT c.position" in call.args[0] and call.kwargs["params"] == [2026, selected_session]
            for call in self.read_sql.call_args_list
        ))
        self.assertEqual(app.session_state["_requested_highlight"], "sample-rider")
        self.assertEqual(app.dataframe[0].value["points"].tolist(), [7])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.number_input(key="profile_season_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="profile_season_destination").value, (2026, "MotoGP"))
        self.assertEqual(app.selectbox(key="profile_season_source_metric").value, "points")
        self.assertEqual(app.selectbox(key="profile_season_source_destination").value,
                         (selected_session, "sample-rider"))
        panel = next(panel for panel in app.expander
                     if panel.label == get_translator("en")("explore_season_report"))
        self.assertTrue(panel.proto.expanded)

    def test_standings_only_career_season_has_keyboard_championship_link_without_race_sources(self):
        def standings_query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT e.season_year, e.short_name, e.date_end, s.session_type" in sql:
                return rows.iloc[:0]
            if "SELECT cs.season_year, cs.category, cs.rider_id" in sql:
                return pd.DataFrame([dict(
                    season_year=2025, category="Moto2", rider_id="sample-rider", rider="Sample Rider 1",
                    position=4, points=120, constructor=None, is_final=True,
                    source_url="https://example.test/standings-only",
                )])
            return rows
        self.read_sql.side_effect = standings_query
        app = self.start_app()
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="profile_season_destination").value, (2025, "Moto2"))
        self.assertFalse(any(widget.key == "profile_season_source_destination" for widget in app.selectbox))
        app.button(key="profile_open_championship").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["_championship_class"], "Moto2")
        self.assertEqual(app.selectbox(key="sb_year").value, 2025)
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="profile_season_destination").value, (2025, "Moto2"))

    def test_podium_highlights_set_readable_foreground_and_background(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        highlight = next(
            node for node in ast.walk(tree)
            if isinstance(node, ast.FunctionDef) and node.name == "hl_champ"
        )
        namespace = {}
        exec(compile(ast.Module(body=[highlight], type_ignores=[]), str(DASHBOARD), "exec"), namespace)
        for position in [1, 2, 3]:
            styles = namespace["hl_champ"](pd.Series({"Pos": position, "Points": 50}))
            self.assertTrue(all("background-color:" in style and "color: #1a1a1a;" in style
                                for style in styles))
        self.assertEqual(namespace["hl_champ"](pd.Series({"Pos": 4})), [""])

    def setUp(self):
        st.cache_data.clear()
        self.addCleanup(st.cache_data.clear)
        patch("rider_numbers.DEFAULT_BUNDLE", DASHBOARD.parent / "__no-number-artwork-test-bundle__").start()
        self.connection = patch("sql_connection.connect_to_sql").start()
        self.addCleanup(patch.stopall)
        self.read_sql = patch("pandas.read_sql", side_effect=sample_query).start()

    def start_app(self):
        app = AppTest.from_file(str(DASHBOARD), default_timeout=30).run()
        self.assertFalse(app.exception)
        return app

    def start_race_analysis(self):
        app = self.start_app()
        app.selectbox(key="nav_group").set_value("nav_race").run()
        app.radio(key="view_nav_race").set_value("viz_laptimes")
        app.selectbox(key="sb_gp").set_value("por").run()
        self.assertFalse(app.exception)
        return app

    def test_classification_rider_links_keep_exact_id_class_year_and_visible_name(self):
        from classic_navigation import parse_link
        identity = "00000000-0000-0000-0000-000000000001"

        def query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT c.position, r.full_name AS rider" in sql:
                rows["rider_id"] = identity
                rows["category"] = "MotoGP"
            return rows

        self.read_sql.side_effect = query
        app = self.start_race_analysis()
        app.radio(key="view_nav_race").set_value("viz_classification").run()
        self.assertFalse(app.exception)
        table = app.dataframe[0]
        href = table.value["rider"].iloc[0]
        link = parse_link({key: values[0] for key, values in parse_qs(urlsplit(href).query).items()})
        self.assertEqual(link["rider"], identity)
        self.assertEqual((link["class"], link["season"]), ("MotoGP", 2026))
        self.assertEqual(urlsplit(href).fragment, "classic-report:Sample Rider 1")
        self.assertEqual(table.value["points"].iloc[0], 25)
        self.assertTrue(json.loads(table.proto.columns)["category"]["hidden"])

    def test_paddock_link_is_available_in_the_sidebar_in_each_language(self):
        app = self.start_app()
        for language, label in [
            ("🇬🇧 English", "Open Paddock App"),
            ("🇪🇸 Español", "Abrir la app Paddock"),
            ("🇮🇹 Italiano", "Apri l'app Paddock"),
        ]:
            app.selectbox(key="language").select(language).run()
            self.assertFalse(app.exception)
            links = app.sidebar.get("link_button")
            self.assertEqual(len(links), 1)
            self.assertEqual(links[0].proto.url, "https://motogp-data.com/paddock/")
            self.assertEqual(links[0].proto.label, label)
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.sidebar.get("link_button")[0].proto.url, "https://motogp-data.com/paddock/")

    def test_championship_and_coverage_are_both_accessible(self):
        app = self.start_app()
        self.assertIn("2026 MotoGP World Championship", [h.value for h in app.subheader])
        standings = app.dataframe[0].value
        self.assertEqual(standings["Points"].tolist(), [66, 61, 46, 11])
        self.assertEqual(standings["Gap to leader"].tolist(), [0, 5, 20, 55])
        self.assertIn("POR", " ".join(c.value for c in app.caption))
        app.radio(key="home_view").set_value("home_coverage").run()
        self.assertFalse(app.exception)
        self.assertTrue(app.dataframe)
        self.assertTrue(app.get("plotly_chart"))
        app.selectbox(key="language").select("🇮🇹 Italiano").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="home_view").value, "home_coverage")
        app.radio(key="home_view").set_value("home_championship").run()
        self.assertFalse(app.exception)
        self.assertTrue(app.button(key="home_open_championship"))

    def test_rider_career_defaults_to_all_classes_and_does_not_merge_points(self):
        app = self.start_app()
        app.selectbox(key="sb_category").set_value("350cc").run()
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        self.assertFalse(app.exception)
        self.assertFalse(any(widget.key == "sb_category" for widget in app.selectbox))
        self.assertEqual(app.selectbox(key="pp_yr").value, "All")
        self.assertEqual(set(app.multiselect(key="profile_categories").value), {"MotoGP", "Moto2", "Moto3"})
        summary = app.dataframe[0].value.set_index("Category")
        self.assertEqual(summary["Points"].to_dict(), {"Moto2": 20, "Moto3": 25, "MotoGP": 16})
        season_table = next(table.value for table in app.dataframe
                            if "Year" in table.value and "Category" in table.value)
        self.assertEqual(len(season_table[displayed_years(season_table["Year"]) == 2026]), 2)
        self.assertEqual(app.metric[5].value, "—")
        self.assertEqual(app.metric[2].value, "1")
        career_sql = next(call.args[0] for call in self.read_sql.call_args_list
                          if "SELECT e.season_year, e.short_name, e.date_end, s.session_type" in call.args[0])
        for family in CATEGORY_FAMILIES:
            self.assertIn(category_sql(family), career_sql)
        app.multiselect(key="profile_categories").set_value(["Moto3"]).run()
        self.assertEqual(app.dataframe[0].value["Category"].tolist(), ["Moto3"])

    def test_historical_profile_keeps_partial_scores_and_efficiency_unavailable(self):
        def historical(sql, conn=None, params=None):
            data = sample_query(sql, conn, params)
            if "SELECT e.season_year, e.short_name, e.date_end, s.session_type" in sql:
                data = data.iloc[:2].copy()
                data["category"] = "50cc"
                data["season_year"] = [1971, 1972]
                data["points"] = [None, 3.0]
            return data

        self.read_sql.side_effect = historical
        app = self.start_app()
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[5].value, "—")
        self.assertTrue(pd.isna(app.dataframe[0].value["Points"].iloc[0]))
        season_points = next(
            figure for figure in (json.loads(chart.proto.spec) for chart in app.get("plotly_chart"))
            if figure["layout"].get("title", {}).get("text") == get_translator("en")(
                "season_points_title", pilot="Sample Rider 1"
            )
        )
        self.assertEqual(season_points["data"][0]["x"], ["1972"])
        self.assertNotIn("NaN", json.dumps(season_points))
        season_table = next(table.value for table in app.dataframe
                            if "Year" in table.value and "Pts %" in table.value)
        self.assertTrue(season_table["Pts %"].isna().all())

    def test_profile_season_poles_count_recorded_q2_without_inflating_races(self):
        def qualifying_query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT e.season_year, e.short_name, e.date_end, s.session_type" in sql:
                qualifiers = []
                for category, position, stage in [("MotoGP", 1, 2), ("MotoGP", 1, 2),
                                                   ("Moto2", 3, 2), ("Moto3", 1, 1)]:
                    source = rows.loc[rows["category"].eq(category)].iloc[0].to_dict()
                    qualifiers.append({**source, "session_type": "Q", "session_number": stage,
                                       "event_id": f"{category}-event", "session_status": "FINISHED",
                                       "session_id": f"{category}-q{stage}", "position": position})
                rows = pd.concat([rows, pd.DataFrame(qualifiers)], ignore_index=True)
            return rows

        self.read_sql.side_effect = qualifying_query
        app = self.start_app()
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        self.assertFalse(app.exception)
        table = next(frame.value for frame in app.dataframe if "Q2 poles" in frame.value)
        table = table.set_index(["Year", "Category"])
        self.assertEqual(table.loc[(2026, "MotoGP"), "Q2 poles"], 1)
        self.assertEqual(table.loc[(2026, "MotoGP"), "Q2 events"], 1)
        self.assertEqual(table.loc[(2026, "Moto2"), "Q2 poles"], 0)
        self.assertTrue(pd.isna(table.loc[(2025, "Moto3"), "Q2 poles"]))
        self.assertEqual(table["Races"].sum(), 3)
        self.assertEqual(app.metric[1].value, "3")
        app.selectbox(key="pp_yr").set_value(2025).run()
        self.assertFalse(app.exception)
        table = next(frame.value for frame in app.dataframe if "Q2 poles" in frame.value)
        self.assertTrue(table["Q2 poles"].isna().all())

    def test_reviewed_rider_identity_uses_ids_and_season_class_gated_portrait(self):
        marc = "f55b433d-38b8-4d1d-bb3a-a709c82a0260"

        def identity_query(sql, conn=None, params=None):
            if "SELECT r.rider_id, r.full_name FROM riders r WHERE EXISTS" in sql:
                return pd.DataFrame({"rider_id": [marc, "unpictured"],
                                     "full_name": ["Marc Marquez", "Marc Marquez"]})
            rows = sample_query(sql, conn, params)
            if "SELECT e.season_year, e.short_name, e.date_end, s.session_type" in sql:
                self.assertIn("WHERE c.rider_id = ?", sql)
                self.assertNotIn("WHERE r.full_name = ?", sql)
                rows["rider_id"] = params[0]
            return rows

        self.read_sql.side_effect = identity_query
        app = self.start_app()
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="profile_rider").value, marc)
        self.assertFalse(app.get("image"))
        app.selectbox(key="pp_yr").set_value(2026).run()
        for label in ["🇬🇧 English", "🇪🇸 Español", "🇮🇹 Italiano"]:
            app.selectbox(key="language").select(label).run()
            self.assertFalse(app.exception)
            self.assertFalse(app.warning)
            self.assertEqual(len(app.get("image")), 1)
            captions = " ".join(caption.value for caption in app.caption)
            self.assertIn("Denkmit", captions)
            self.assertIn("https://creativecommons.org/licenses/by-sa/4.0/", captions)
            self.assertIn("Ducati Lenovo Team", captions)
            self.assertIn("1993-02-17", " ".join(markdown.value for markdown in app.markdown))
        app.selectbox(key="pp_yr").set_value(2025).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.get("image"))
        app.multiselect(key="profile_categories").set_value(["Moto2"]).run()
        app.selectbox(key="pp_yr").set_value(2026).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.get("image"))
        app.selectbox(key="profile_rider").set_value("unpictured").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="pp_yr").value, "All")
        self.assertFalse(app.get("image"))
        self.assertNotIn("1993-02-17", " ".join(markdown.value for markdown in app.markdown))

    def test_number_artwork_displays_labeled_selected_scope(self):
        image = io.BytesIO()
        Image.new("RGBA", (3, 3), "red").save(image, format="PNG")
        asset = {"season": 2026, "category": "MotoGP", "number": 12,
                 "source_url": "https://photos.motogp.com/test.png"}
        def artwork(rider_id, season, categories):
            return [(asset, image.getvalue())] if rider_id == "sample-rider" and season == 2026 and "MotoGP" in categories else []

        with patch("rider_numbers.list_numbers", side_effect=artwork):
            app = self.start_app()
            app.selectbox(key="nav_group").set_value("nav_riders").run()
            self.assertFalse(app.get("image"))
            app.selectbox(key="pp_yr").set_value(2026).run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.get("image")), 1)
            self.assertIn("2026 · MotoGP · #12", " ".join(c.value for c in app.caption))
            app.multiselect(key="profile_categories").set_value(["Moto2"]).run()
            self.assertFalse(app.get("image"))

    def test_number_identity_is_beside_name_across_selected_years_and_classes(self):
        image = io.BytesIO()
        Image.new("RGBA", (30, 12), "red").save(image, format="PNG")
        assets = [
            {"season": year, "category": "MotoGP", "number": 12,
             "source_url": f"https://example.test/number-{year}.png"}
            for year in (2024, 2026)
        ]

        def artwork(rider_id, season, categories):
            return [(asset, image.getvalue()) for asset in assets
                    if rider_id == "sample-rider" and (season is None or asset["season"] == season)
                    and asset["category"] in categories]

        def identity(rider_id):
            return (assets[-1], image.getvalue()) if rider_id == "sample-rider" else None

        with patch("rider_numbers.list_numbers", side_effect=artwork), \
                patch("rider_numbers.read_identity_number", side_effect=identity):
            app = self.start_app()
            app.selectbox(key="nav_group").set_value("nav_riders").run()
            self.assertFalse(app.exception)
            facts = app.get("column")[1]
            self.assertEqual(len(facts.get("image")), 1)
            self.assertIn("Sample Rider 1", [header.value for header in facts.get("subheader")])
            self.assertIn("Number design reference: 2026 · MotoGP · #12",
                          " ".join(c.value for c in app.caption))
            self.assertFalse(any("Number design reference" in c.value for c in facts.get("caption")))
            self.assertEqual(len(app.get("image")), 7)  # Identity, chart/counter titles and the two-design gallery.
            app.selectbox(key="pp_yr").set_value(2025).run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.get("column")[1].get("image")), 1)
            self.assertIn("Number design reference: 2026 · MotoGP · #12",
                          " ".join(c.value for c in app.caption))
            app.selectbox(key="pp_yr").set_value(2026).run()
            self.assertEqual(len(app.get("column")[1].get("image")), 1)
            app.multiselect(key="profile_categories").set_value(["Moto2"]).run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.get("column")[1].get("image")), 1)
            app.selectbox(key="profile_rider").set_value("sample-rider-2").run()
            self.assertFalse(app.get("column")[1].get("image"))
            self.assertEqual(len(app.get("image")), 2)  # The pictured rival remains in comparison chart and counter titles.

    def test_number_identity_does_not_require_a_classification_or_registered_number(self):
        image = io.BytesIO()
        Image.new("RGBA", (30, 12), "red").save(image, format="PNG")
        assets = [{"season": 2026, "category": category, "number": 12,
                   "source_url": "https://example.test/number.png"} for category in ("Moto2", "MotoGP")]

        def artwork(rider_id, season, categories):
            return [(asset, image.getvalue()) for asset in assets
                    if rider_id == "sample-rider" and (season is None or asset["season"] == season)
                    and asset["category"] in categories]

        def unknown_number_query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT e.season_year, e.short_name, e.date_end, s.session_type" in sql:
                rows["rider_number"] = None
            return rows

        def identity(rider_id):
            return (assets[1], image.getvalue()) if rider_id == "sample-rider-2" else None

        self.read_sql.side_effect = unknown_number_query
        with patch("rider_numbers.list_numbers", side_effect=artwork), \
                patch("rider_numbers.read_identity_number", side_effect=identity):
            app = self.start_app()
            app.selectbox(key="nav_group").set_value("nav_riders").run()
            self.assertFalse(app.exception)
            app.selectbox(key="profile_rider").set_value("sample-rider-2").run()
            self.assertEqual(len(app.get("column")[1].get("image")), 1)
            app.selectbox(key="pp_yr").set_value(2026).run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.get("column")[1].get("image")), 1)
            self.assertEqual(len(app.get("image")), 5)

    def test_home_titles_use_latest_artwork_with_plain_missing_and_ambiguous_names(self):
        image = io.BytesIO()
        Image.new("RGBA", (30, 12), "red").save(image, format="PNG")
        asset = {"season": 2024, "category": "MotoGP", "number": 93,
                 "source_url": "https://example.test/number.png"}
        with patch("rider_numbers.read_identity_number", side_effect=lambda identity:
                   (asset, image.getvalue()) if identity == "sample-rider" else None) as reader:
            app = self.start_app()
            card = next(column for column in app.get("column")
                        if "Sample Rider 1" in [heading.value for heading in column.get("subheader")])
            self.assertEqual(len(card.get("image")), 1)
            self.assertIn("2024 · MotoGP · #93", " ".join(c.value for c in app.caption))
            self.assertFalse(any("Artwork source" in c.value for c in card.get("caption")))
            self.assertEqual(len(app.get("image")), 1)
            reader.assert_any_call("sample-rider")
            self.assertIn("Sample Rider 3", [heading.value for heading in app.subheader])

            def ambiguous(sql, conn=None, params=None):
                rows = sample_query(sql, conn, params)
                if "SUM(cl.points) AS race_pts" in sql:
                    rows.loc[rows["rider"].eq("Sample Rider 1") & rows["short_name"].eq("POR"),
                             "rider_id"] = "unrelated-rider"
                return rows

            self.read_sql.side_effect = ambiguous
            st.cache_data.clear()
            app.run()
            self.assertFalse(app.exception)
            self.assertFalse(app.get("image"))
            self.assertIn("Sample Rider 1", [heading.value for heading in app.subheader])

    def test_home_artwork_uses_official_rider_id_not_a_matching_race_name(self):
        image = io.BytesIO()
        Image.new("RGBA", (30, 12), "red").save(image, format="PNG")
        asset = {"season": 2024, "category": "MotoGP", "number": 89,
                 "source_url": "https://example.test/number.png"}

        def official(sql, conn=None, params=None):
            if "SELECT cs.position, cs.rider_id" in sql:
                return pd.DataFrame([dict(position=1, rider_id="official-rider", rider="Sample Rider 1",
                                          points=66, constructor="Bike", is_final=True,
                                          source_url="https://example.test/final")])
            return sample_query(sql, conn, params)

        self.read_sql.side_effect = official
        with patch("rider_numbers.read_identity_number", side_effect=lambda identity:
                   (asset, image.getvalue()) if identity == "official-rider" else None) as reader:
            app = self.start_app()
            self.assertEqual(len(app.get("image")), 1)
            reader.assert_called_once_with("official-rider")

    def test_artwork_decorates_all_rider_named_charts_and_both_comparison_riders(self):
        image = io.BytesIO()
        Image.new("RGBA", (30, 12), "red").save(image, format="PNG")
        asset = {"season": 2024, "category": "MotoGP", "number": 93,
                 "source_url": "https://example.test/number.png"}

        def timing(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT e.season_year, e.short_name, e.date_end, s.session_type" in sql:
                rows["best_lap_time"] = "1:40.000"
                rows["top_speed"] = 330.0
            return rows

        self.read_sql.side_effect = timing
        with patch("rider_numbers.read_identity_number", side_effect=lambda identity:
                   (asset, image.getvalue()) if identity in ("sample-rider", "sample-rider-2") else None):
            app = self.start_app()
            app.selectbox(key="nav_group").set_value("nav_riders").run()
            self.assertFalse(app.exception)
            labels = [heading.value for heading in app.subheader]
            translate = get_translator("en")
            for key in ["race_results_title", "season_points_title", "race_best_laps_title",
                        "race_top_speeds_title", "pilot_vs_rival_title"]:
                self.assertIn(translate(key, pilot="Sample Rider 1", rival="Sample Rider 2"), labels)
            self.assertEqual(len(app.get("image")), 9)
            self.assertEqual(sum(metric.label == "Finishes ahead" for metric in app.metric), 2)
            self.assertEqual(sum("Number design reference" in c.value for c in app.caption), 2)
            chart_titles = [json.loads(chart.proto.spec)["layout"].get("title", {}).get("text", "")
                            for chart in app.get("plotly_chart")]
            self.assertFalse(any("Sample Rider" in title for title in chart_titles))

    def test_invalid_title_artwork_reports_an_error_instead_of_plain_success(self):
        with patch("rider_numbers.read_identity_number", side_effect=ValueError("Invalid artwork hash")):
            app = self.start_app()
            self.assertIn("Invalid artwork hash", " ".join(error.value for error in app.error))
            self.assertFalse(app.get("image"))

    def test_number_references_are_deduplicated_in_the_last_page_block(self):
        image = io.BytesIO()
        Image.new("RGBA", (30, 12), "red").save(image, format="PNG")
        assets = [{"season": year, "category": "MotoGP", "number": 93,
                   "source_url": f"https://example.test/number-{year}.png"} for year in (2024, 2026)]

        with patch("rider_numbers.read_identity_number", side_effect=lambda identity:
                   (assets[1], image.getvalue()) if identity == "sample-rider" else None), \
                patch("rider_numbers.list_numbers", return_value=[(asset, image.getvalue()) for asset in assets]):
            app = self.start_app()
            footer = list(app.main.children.values())[-1]
            self.assertIn("Number artwork references", [heading.value for heading in footer.get("subheader")])
            self.assertEqual(sum("Artwork source" in c.value for c in footer.get("caption")), 1)
            self.assertFalse(any("Artwork source" in c.value for column in app.get("column")
                                 for c in column.get("caption")))

            app.selectbox(key="nav_group").set_value("nav_riders").run()
            self.assertFalse(app.exception)
            footer = list(app.main.children.values())[-1]
            references = [c.value for c in footer.get("caption") if "Artwork source" in c.value]
            self.assertEqual(len(references), 2)
            self.assertEqual(sum("Artwork source" in c.value for c in app.caption), 2)
            self.assertTrue(all("**Sample Rider 1**" in reference for reference in references))
            self.assertIn("2024 · MotoGP · #93", " ".join(references))
            self.assertIn("2026 · MotoGP · #93", " ".join(references))
            self.assertFalse(any("Artwork source" in c.value for expander in app.expander
                                 for c in expander.get("caption")))
            for language, title in [
                ("🇪🇸 Español", "Referencias de los dorsales"),
                ("🇮🇹 Italiano", "Riferimenti della grafica dei numeri"),
            ]:
                app.selectbox(key="language").select(language).run()
                self.assertFalse(app.exception)
                footer = list(app.main.children.values())[-1]
                self.assertIn(title, [heading.value for heading in footer.get("subheader")])

        app = self.start_app()
        self.assertNotIn("Number artwork references", [heading.value for heading in app.subheader])

    def test_legacy_named_rider_preference_preserves_unique_identity_filters(self):
        app = self.start_app()
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        app.selectbox(key="nav_group").set_value("nav_overview").run()
        saved = app.session_state["_view_filters"]
        saved["viz_profile"].update({
            "profile_rider": "Sample Rider 1", "_profile_rider": "Sample Rider 1",
            "profile_categories": ["Moto3"], "pp_yr": 2025,
        })
        app.session_state["_view_filters"] = saved
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="profile_rider").value, "sample-rider")
        self.assertEqual(app.multiselect(key="profile_categories").value, ["Moto3"])
        self.assertEqual(app.selectbox(key="pp_yr").value, 2025)

    def test_invalid_rider_catalog_reports_configuration_error_not_a_fallback(self):
        app = self.start_app()
        with patch("rider_profiles.read_enrichment", side_effect=ValueError("Invalid reviewed catalog")):
            app.selectbox(key="nav_group").set_value("nav_riders").run()
        self.assertFalse(app.exception)
        self.assertIn("Invalid reviewed catalog", " ".join(error.value for error in app.error))
        self.assertFalse(app.get("image"))

    def test_career_timeline_uses_official_ranks_and_limits_race_detail_to_one_year(self):
        def career_query(sql, conn=None, params=None):
            if "SELECT cs.season_year, cs.category, cs.rider_id" in sql:
                self.assertEqual(params, ["sample-rider"])
                self.assertIn("cs.is_final=1", sql)
                return pd.DataFrame([
                    dict(season_year=year, category=category, rider_id="sample-rider", rider="Sample Rider 1",
                         position=rank, points=None, constructor=None, is_final=final,
                         source_url="https://example.test/official")
                    for year, category, rank, final in [
                        (2025, "Moto3", 1, True), (2026, "Moto2", 3, True),
                        (2026, "MotoGP", 1, False), (2024, "125cc", 2, True),
                    ]
                ])
            return sample_query(sql, conn, params)

        self.read_sql.side_effect = career_query
        app = self.start_app()
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        for label, language in [("🇬🇧 English", "en"), ("🇪🇸 Español", "es"), ("🇮🇹 Italiano", "it")]:
            app.selectbox(key="language").select(label).run()
            self.assertFalse(app.exception)
            self.assertFalse(app.warning)
            translator = get_translator(language)
            figures = [json.loads(chart.proto.spec) for chart in app.get("plotly_chart")]
            timeline = next(fig for fig in figures if fig["data"][0].get("name") == translator("career_recorded_season"))
            self.assertEqual(app.radio(key="profile_career_view").value, "classes")
            self.assertEqual(set(timeline["data"][0]["y"]), {"125cc", "Moto3", "Moto2", "MotoGP"})
            self.assertEqual(timeline["layout"]["xaxis"]["tickvals"], [2024, 2025, 2026])
            self.assertEqual(timeline["data"][0]["mode"], "markers+text")
            titles = next(trace for trace in timeline["data"] if trace.get("name") == translator("career_official_title"))
            self.assertEqual(titles["y"], ["Moto3"])
            results = next(fig for fig in figures
                           if fig["layout"].get("title", {}).get("text") == translator(
                               "race_results_title", pilot="Sample Rider 1"))
            self.assertEqual(len(results["data"]), 2)
            self.assertTrue(all("2026" in trace["name"] for trace in results["data"]))
        app.selectbox(key="pp_yr").set_value(2024).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[1].value, "0")
        self.assertEqual(len(app.get("plotly_chart")), 1)

    def test_single_season_career_ticks_and_unavailable_rank_survive_navigation(self):
        app = self.start_app()
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        app.multiselect(key="profile_categories").set_value(["MotoGP"]).run()
        app.selectbox(key="pp_yr").set_value(2026).run()
        translator = get_translator("en")
        timeline = next(json.loads(chart.proto.spec) for chart in app.get("plotly_chart")
                        if json.loads(chart.proto.spec)["data"][0].get("name") ==
                        translator("career_recorded_season"))
        self.assertEqual(timeline["data"][0]["x"], [2026])
        self.assertEqual(timeline["data"][0]["y"], ["MotoGP"])
        self.assertEqual(timeline["data"][0]["text"], ["—"])
        self.assertEqual(len(timeline["data"]), 1)
        for mode in ["positions", "classes", "positions"]:
            app.radio(key="profile_career_view").set_value(mode).run()
            self.assertFalse(app.exception)
            figure = json.loads(app.get("plotly_chart")[0].proto.spec)
            self.assertEqual(figure["layout"]["xaxis"]["tickmode"], "array")
            self.assertEqual(figure["layout"]["xaxis"]["tickvals"], [2026])
            self.assertEqual(figure["layout"]["xaxis"]["ticktext"], ["2026"])
            self.assertEqual(figure["layout"]["xaxis"]["range"], [2025.5, 2026.5])
            if mode == "positions":
                self.assertEqual(figure["data"][0]["y"], [None])
                self.assertFalse(figure["data"][0]["connectgaps"])
                self.assertEqual(len(figure["data"]), 1)
                self.assertIn(translator("career_missing_ranks", seasons="2026 · MotoGP"),
                              [caption.value for caption in app.caption])
        app.selectbox(key="nav_group").set_value("nav_overview").run()
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="profile_career_view").value, "positions")
        self.assertEqual(app.multiselect(key="profile_categories").value, ["MotoGP"])
        self.assertEqual(app.selectbox(key="pp_yr").value, 2026)

    def test_career_position_view_keeps_class_transitions_final_ranks_and_gaps(self):
        def career_query(sql, conn=None, params=None):
            if "SELECT cs.season_year, cs.category, cs.rider_id" in sql:
                return pd.DataFrame([
                    dict(season_year=year, category=category, rider_id="sample-rider",
                         rider="Sample Rider 1", position=rank, points=None, constructor=None,
                         is_final=final, source_url="https://example.test/official")
                    for year, category, rank, final in [
                        (2018, "Moto3", 1, True), (2019, "Moto2", 2, True),
                        (2020, "Moto2", 4, True), (2021, "MotoGP", 9, True),
                        (2022, "MotoGP", 9, True), (2023, "MotoGP", 2, True),
                        (2024, "MotoGP", 1, True), (2025, "MotoGP", 21, True),
                        (2026, "MotoGP", 1, False),
                    ]
                ])
            rows = sample_query(sql, conn, params)
            if "SELECT e.season_year, e.short_name, e.date_end, s.session_type" in sql:
                base = rows[rows["category"].eq("MotoGP")].iloc[0].to_dict()
                return pd.DataFrame([
                    {**base, "season_year": year, "category": category,
                     "session_id": f"{year}-{category}", "date_end": f"{year}-11-08",
                     "position": 1, "points": 25}
                    for year, category in [(2018, "Moto3"), (2019, "Moto2")] +
                    [(year, "MotoGP") for year in range(2021, 2027)]
                ])
            return rows

        self.read_sql.side_effect = career_query
        app = self.start_app()
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        app.multiselect(key="profile_categories").set_value(["MotoGP"]).run()
        app.radio(key="profile_career_view").set_value("positions").run()
        translator = get_translator("en")
        for language in ["🇬🇧 English", "🇪🇸 Español", "🇮🇹 Italiano"]:
            app.selectbox(key="language").select(language).run()
            self.assertFalse(app.exception)
            figure = json.loads(app.get("plotly_chart")[0].proto.spec)
            ranks = figure["data"][0]
            self.assertEqual(ranks["name"], "MotoGP")
            self.assertEqual(ranks["x"], list(range(2021, 2027)))
            self.assertEqual(ranks["y"], [9, 9, 2, 1, 21, None])
            self.assertFalse(ranks["connectgaps"])
            self.assertEqual(figure["layout"]["yaxis"]["range"], [21.5, 0.5])
            self.assertEqual(figure["layout"]["yaxis"]["tickprefix"], "P")
            self.assertEqual(figure["layout"]["xaxis"]["tickvals"], list(range(2021, 2027)))
            title = figure["data"][1]
            self.assertEqual(title["x"], [2024])
            self.assertEqual(title["y"], [1])
            self.assertEqual(title["marker"]["symbol"], "star")
        app.selectbox(key="language").select("🇬🇧 English").run()
        app.multiselect(key="profile_categories").set_value(["Moto3", "Moto2", "MotoGP"]).run()
        self.assertFalse(app.exception)
        figure = json.loads(app.get("plotly_chart")[0].proto.spec)
        classes = {trace["name"]: trace for trace in figure["data"]
                   if trace["name"] != translator("career_official_title")}
        self.assertEqual(set(classes), {"Moto3", "Moto2", "MotoGP"})
        self.assertEqual(classes["Moto3"]["x"], [2018])
        self.assertEqual(classes["Moto2"]["x"], [2019, 2020])
        self.assertEqual(classes["Moto2"]["y"], [2, 4])
        self.assertEqual(classes["Moto2"]["customdata"][1][:4], [0, 0, 0, "P4"])
        self.assertEqual(classes["MotoGP"]["y"], [9, 9, 2, 1, 21, None])
        app.selectbox(key="pp_yr").set_value(2026).run()
        self.assertEqual(json.loads(app.get("plotly_chart")[0].proto.spec)["data"][0]["x"], [2026])
        app.selectbox(key="pp_yr").set_value("All").run()
        self.assertEqual(json.loads(app.get("plotly_chart")[0].proto.spec)["layout"]["xaxis"]["tickvals"],
                         list(range(2018, 2027)))

    def test_race_detail_without_classified_finishes_keeps_timeline_not_a_nan_chart(self):
        def retired_query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT e.season_year, e.short_name, e.date_end, s.session_type" in sql:
                rows["position"] = np.nan
                rows["status"] = "OUTSTND"
            return rows

        self.read_sql.side_effect = retired_query
        app = self.start_app()
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        self.assertFalse(app.exception)
        self.assertIn(get_translator("en")("no_classified_finishes"), [info.value for info in app.info])
        figures = [json.loads(chart.proto.spec) for chart in app.get("plotly_chart")]
        self.assertTrue(any(fig["data"][0].get("name") == "Recorded season" for fig in figures))
        self.assertFalse(any(fig["layout"].get("title", {}).get("text") == get_translator("en")(
            "race_results_title", pilot="Sample Rider 1"
        ) for fig in figures))

    def test_champions_matrix_keeps_gaps_joint_winners_and_final_only_sources(self):
        def champion_query(sql, conn=None, params=None):
            if "SELECT cs.season_year, cs.category, cs.rider_id" in sql:
                self.assertIn(category_sql("premier", "cs.category"), sql)
                self.assertIn("cs.is_final=1", sql)
                return pd.DataFrame([
                    dict(season_year=year, category="500cc", rider_id=rider, rider=rider,
                         position=rank, points=None, constructor=None, is_final=final,
                         source_url="https://example.test/" + rider)
                    for year, rider, rank, final in [
                        (1970, "Alpha", 1, True), (1970, "Beta", 1, True),
                        (1970, "Runner-up", 2, True), (1972, "Gamma", 1, True),
                        (1973, "Provisional", 1, False),
                    ]
                ])
            return sample_query(sql, conn, params)

        self.read_sql.side_effect = champion_query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.selectbox(key="nav_group").set_value("nav_history")
        native_selectbox = st.selectbox
        for label, language in [("🇬🇧 English", "en"), ("🇪🇸 Español", "es"), ("🇮🇹 Italiano", "it")]:
            translator = get_translator(language)
            app.selectbox(key="language").select(label)
            def selected_analysis(*args, **kwargs):
                result = native_selectbox(*args, **kwargs)
                return translator("cross_champions_matrix") if kwargs.get("key") == "cross_analysis" else result
            with patch("streamlit.selectbox", side_effect=selected_analysis):
                app.run()
            self.assertFalse(app.exception)
            self.assertFalse(app.warning)
            figure = json.loads(app.get("plotly_chart")[0].proto.spec)
            self.assertEqual(figure["data"][0]["x"], [1970, 1971, 1972])
            self.assertEqual(figure["data"][0]["customdata"], [["Alpha & Beta", "", "Gamma"]])
            self.assertEqual(figure["data"][0]["text"][0][0], "Alpha & Beta")
            self.assertEqual(len(app.dataframe[0].value), 3)
        app.toggle(key="champion_year_rows").set_value(True)
        with patch("streamlit.selectbox", side_effect=selected_analysis):
            app.run()
        self.assertFalse(app.exception)
        figure = json.loads(app.get("plotly_chart")[0].proto.spec)
        self.assertEqual(figure["data"][0]["x"], ["500cc"])
        self.assertEqual(figure["data"][0]["y"], [1970, 1971, 1972])
        self.assertEqual(figure["data"][0]["customdata"], [["Alpha & Beta"], [""], ["Gamma"]])

    def test_champions_matrix_sources_keep_joint_winners_raw_class_and_empty_cell(self):
        def query(sql, conn=None, params=None):
            if "SELECT cs.season_year, cs.category, cs.rider_id" in sql:
                return pd.DataFrame([
                    dict(season_year=year, category=category, rider_id=identity, rider=name,
                         position=rank, points=90, constructor=None, is_final=True,
                         source_url=f"https://example.test/{identity}")
                    for year, category, identity, name, rank in [
                        (2024, "MotoGP™", "winner-a", "Shared Winner", 1),
                        (2024, "MotoGP", "winner-b", "Shared Winner", 1),
                        (2024, "MotoGP", "second", "Runner-up", 2),
                        (2026, "MotoGP", "winner-c", "Later Winner", 1),
                    ]
                ])
            return sample_query(sql, conn, params)

        self.read_sql.side_effect = query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.session_state["_view_filters"] = {
            "viz_crossyear": {"cross_analysis": get_translator("en")("cross_champions_matrix")},
        }
        app.selectbox(key="nav_group").set_value("nav_history").run()
        app.selectbox(key="champion_source_class").set_value("MotoGP").run()
        app.selectbox(key="champion_source_year").set_value(2024).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        records = next(table.value for table in app.dataframe if "stored_category" in table.value)
        self.assertEqual(set(records["rider_id"]), {"winner-a", "winner-b"})
        self.assertEqual(set(records["category"]), {"MotoGP", "MotoGP™"})
        self.assertEqual(set(records["display_category"]), {"MotoGP"})
        app.selectbox(key="champion_source_year").set_value(2025).run()
        self.assertFalse(app.exception)
        records = next(table.value for table in app.dataframe if "stored_category" in table.value)
        self.assertTrue(records.empty)
        self.assertFalse(any(widget.key == "champion_source_open_season" for widget in app.button))

    def test_champions_matrix_page_two_standing_retains_era_orientation_and_season_return(self):
        def query(sql, conn=None, params=None):
            if "SELECT cs.season_year, cs.category, cs.rider_id" in sql:
                return pd.DataFrame([
                    dict(season_year=year, category="MotoGP", rider_id=identity, rider=identity,
                         position=1, points=90, constructor=None, is_final=True,
                         source_url=f"https://example.test/{identity}")
                    for year, identity in [
                        (2024, "early"), *[(2026, f"winner-{index:03d}") for index in range(52)],
                    ]
                ])
            return sample_query(sql, conn, params)

        self.read_sql.side_effect = query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.session_state["_view_filters"] = {
            "viz_crossyear": {"cross_analysis": get_translator("en")("cross_champions_matrix")},
        }
        app.selectbox(key="nav_group").set_value("nav_history").run()
        app.slider(key="champion_era").set_value((2025, 2026)).run()
        app.toggle(key="champion_year_rows").set_value(True).run()
        app.selectbox(key="champion_source_class").set_value("MotoGP").run()
        app.selectbox(key="champion_source_year").set_value(2026).run()
        app.number_input(key="champion_source_destination_page").set_value(2).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        records = next(table.value for table in app.dataframe if "stored_category" in table.value)
        self.assertEqual(len(records), 2)
        record = (2026, "MotoGP", "winner-051")
        app.selectbox(key="champion_source_destination").set_value(record).run()
        app.button(key="champion_source_open_season").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="sb_year").value, 2026)
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.slider(key="champion_era").value, (2025, 2026))
        self.assertTrue(app.toggle(key="champion_year_rows").value)
        self.assertEqual(app.selectbox(key="champion_source_year").value, 2026)
        self.assertEqual(app.number_input(key="champion_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="champion_source_destination").value, record)

    def test_circuit_aggregate_sources_keep_constructor_denominator_raw_points_empty_podium_and_return(self):
        raw = pd.DataFrame([
            dict(session_id=session, rider_id=identity, rider=name, constructor=constructor,
                 position=position, points=points, season_year=2026, category="MotoGP",
                 event_id="por", session_type="RAC", session_label="Race", session_status="FINISHED",
                 source_kind="official-api", short_name="POR", circuit_name="Sample Circuit",
                 circuit_place="Sample City", country_name="Portugal", team_name="Factory",
                 best_lap_time=None, top_speed=None)
            for session, identity, name, constructor, position, points in [
                *[(f"aaa-{index:03d}", "a", "Shared Name", "Ducati", 1, 0) for index in range(50)],
                ("por-race", "a", "Shared Name", "Ducati", 1, 25),
                ("zz-honda", "b", "Other", "Honda", 1, 20),
                ("zz-unknown", "c", "Unknown", None, 1, None),
                ("zz-negative", "d", "Shared Name", "Ducati", 2, -1),
                ("zz-dns", "d", "Shared Name", "Ducati", None, 0),
            ]
        ])

        def query(sql, conn=None, params=None):
            if "SELECT e.circuit_name, e.short_name" in sql:
                return raw.copy()
            if "SELECT event_id, circuit_name, circuit_place, country_name" in sql:
                return pd.DataFrame([dict(event_id="por", circuit_name="Sample Circuit",
                                          circuit_place="Sample City", country_name="Portugal", season_year=2026)])
            return sample_grid_query(sql, conn, params)

        self.read_sql.side_effect = query
        native_plotly = st.plotly_chart
        group = json.dumps(["constructor", "Ducati"])

        def select_constructor(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if str(kwargs.get("key", "")).startswith("circuit_constructor_sources_"):
                return {"selection": {"points": [{"customdata": [group]}]}}
            return result

        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_circuits"
        with patch("streamlit.plotly_chart", side_effect=select_constructor):
            app.selectbox(key="nav_group").set_value("nav_history").run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            first_page = next(table.value for table in app.dataframe if "segment_input" in table.value)
            self.assertEqual(first_page["segment_input"].sum(), 50)
            app.number_input(key="circuit_aggregate_source_destination_page").set_value(2).run()
            records = next(table.value for table in app.dataframe if "segment_input" in table.value)
            self.assertEqual(len(records), 2)
            self.assertEqual(records["segment_input"].sum(), 1)
            self.assertEqual(set(records["constructor"]), {"Ducati", "Honda"})
            record = ("por-race", "a")
            app.selectbox(key="circuit_aggregate_source_destination").set_value(record).run()
            app.button(key="circuit_aggregate_source_destination_open").click().run()
            self.assertFalse(app.exception)
            app.button(key="return_to_report").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.number_input(key="circuit_aggregate_source_destination_page").value, 2)
            self.assertEqual(app.selectbox(key="circuit_aggregate_source_destination").value, record)
            app.selectbox(key="circuit_aggregate_source_group").set_value(json.dumps(["points", "Shared Name"])).run()
            app.number_input(key="circuit_aggregate_source_destination_page").set_value(2).run()
            records = next(table.value for table in app.dataframe if "point_input" in table.value)
            self.assertEqual(records["points"].tolist(), [25, 0, -1])
            app.selectbox(key="circuit_aggregate_source_group").set_value(json.dumps(["podium", "Shared Name", 3])).run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertFalse(any(item.key == "circuit_aggregate_source_destination" for item in app.selectbox))
            app.selectbox(key="circuit_aggregate_source_group").set_value("winners").run()
            records = next(table.value for table in app.dataframe if "first_year_winner_input" in table.value)
            self.assertEqual(records["first_year_winner_input"].sum(), 1)
            app.number_input(key="circuit_aggregate_source_destination_page").set_value(2).run()
            records = next(table.value for table in app.dataframe if "first_year_winner_input" in table.value)
            self.assertEqual(len(records), 3)
            self.assertTrue(records["constructor"].isna().any())
            self.assertTrue(records["points"].isna().any())

    def test_home_event_sources_require_recorded_class_and_retain_exact_circuit_context(self):
        events = pd.DataFrame([
            dict(event_id=event, season_year=2026, short_name=event.upper(),
                 circuit_name="Sample Circuit", circuit_place="Sample City", country_name="Portugal")
            for event in ("a", "b", "por")
        ])

        def query(sql, conn=None, params=None):
            if "coverage_population" in sql:
                return events.assign(source_total=3) if "OFFSET ?" in sql else pd.DataFrame({"source_total": [3]})
            if "SELECT DISTINCT category FROM sessions WHERE event_id=?" in sql:
                return pd.DataFrame({"category": [" MotoGP™ "]})
            if "SELECT event_id, circuit_name, circuit_place, country_name" in sql:
                return events
            return sample_grid_query(sql, conn, params)

        self.read_sql.side_effect = query
        app = self.start_app()
        app.radio(key="home_view").set_value("home_coverage").run()
        group = json.dumps(["premier", "events", [], False, None])
        app.selectbox(key="home_coverage_source_group").set_value(group).run()
        self.assertFalse(app.error)
        number = next(item for item in app.number_input
                      if item.key.startswith("home_coverage_source_event_row_lookup_"))
        number.set_value(3).run()
        next(item for item in app.button
             if item.key.startswith("home_coverage_source_event_row_lookup_open_")).click().run()
        self.assertEqual(app.selectbox(key="home_coverage_source_event").value, "por")
        self.assertFalse(any(button.key == "home_coverage_source_circuit" for button in app.button))
        app.selectbox(key="home_coverage_source_event_class").set_value(" MotoGP™ ").run()
        app.button(key="home_coverage_source_circuit").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.selectbox(key="circuit_selection").value, circuit_key("Sample Circuit", "Sample City"))
        self.assertEqual(app.session_state["_circuit_class"], "MotoGP")
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="home_coverage_source_group").value, group)
        self.assertEqual(app.selectbox(key="home_coverage_source_event").value, "por")
        self.assertEqual(app.selectbox(key="home_coverage_source_event_class").value, " MotoGP™ ")

    def test_comparison_session_sources_keep_family_and_no_invented_rider_highlight(self):
        def query(sql, conn=None, params=None):
            if "coverage_population" in sql:
                if "OFFSET ?" not in sql:
                    return pd.DataFrame({"source_total": [2]})
                return pd.DataFrame([
                    dict(source_total=2, session_id=session, event_id="por", season_year=2026,
                         short_name="POR", circuit_name="Sample Circuit", circuit_place="Sample City",
                         category=" Moto2™ ", session_type="RAC", session_label="Race",
                         session_status="FINISHED")
                    for session in ("por-race", "zz-race")
                ])
            return sample_grid_query(sql, conn, params)

        self.read_sql.side_effect = query
        app = self.start_app()
        app.radio(key="home_view").set_value("home_coverage").run()
        app.multiselect(key="scope_categories").set_value(["premier", "intermediate"]).run()
        group = json.dumps(["intermediate", "sessions", [2026], False, None])
        app.selectbox(key="comparison_coverage_source_group").set_value(group).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        number = next(item for item in app.number_input
                      if item.key.startswith("comparison_coverage_source_destination_row_lookup_"))
        number.set_value(1).run()
        next(item for item in app.button
             if item.key.startswith("comparison_coverage_source_destination_row_lookup_open_")).click().run()
        self.assertEqual(app.selectbox(key="comparison_coverage_source_destination").value, ("por-race", "None"))
        url = next(button.url for button in app.link_button if "session=por-race" in button.url)
        self.assertEqual(parse_qs(urlsplit(url).query)["class"], ["Moto2"])
        self.assertNotIn("highlight", parse_qs(urlsplit(url).query))
        app.button(key="comparison_coverage_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.selectbox(key="sb_category").value, "intermediate")
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.multiselect(key="scope_categories").value, ["premier", "intermediate"])
        self.assertEqual(app.selectbox(key="comparison_coverage_source_group").value, group)
        self.assertEqual(app.selectbox(key="comparison_coverage_source_destination").value, ("por-race", "None"))

    def test_home_coverage_sql_page_retains_raw_lap_classification_return_and_t1_only_selection(self):
        drift = False
        raw = pd.DataFrame([
            dict(session_id="por-race", rider_id="a", lap_number=number,
                 lap_time=None if number == 52 else "invalid", t1="1.000" if number == 51 else None,
                 t2=None, t3=None, t4=None, is_pit=True, rider="Sample Rider 1",
                 event_id="por", season_year=2026, short_name="POR", circuit_name="Sample Circuit",
                 circuit_place="Sample City", category="MotoGP", session_type="RAC",
                 session_label="Race", session_status="FINISHED")
            for number in range(1, 53)
        ])

        def query(sql, conn=None, params=None):
            sql = " ".join(sql.split())
            if "coverage_population" in sql:
                self.assertIn("SELECT l.*", sql)
                self.assertNotIn("is_pit=", sql)
                self.assertNotIn("s.status='FINISHED'", sql)
                selected = raw[raw["t1"].notna()] if "l.t1 IS NOT NULL" in sql else raw
                total = len(selected) + int(drift)
                if "OFFSET ?" not in sql:
                    return pd.DataFrame({"source_total": [total]})
                self.assertIn("FETCH NEXT 50 ROWS ONLY", sql)
                offset = params[-1]
                return selected.iloc[offset:offset + 50].assign(source_total=total)
            if "AS n_events" in sql:
                rows = sample_query(sql, conn, params)
                rows["n_laps"] = 52
                return rows
            if "AS With_Sectors" in sql:
                return pd.DataFrame({"Year": [2026], "Laps": [52], "With_Sectors": [1]})
            if "AS Sectors FROM events" in sql:
                return pd.DataFrame(dict(Year=[2026], Events=[3], Sessions=[3],
                                         Classifications=[9], Laps=[52], Sectors=[1]))
            return sample_grid_query(sql, conn, params)

        self.read_sql.side_effect = query
        app = self.start_app()
        app.radio(key="home_view").set_value("home_coverage").run()
        self.assertFalse(app.exception)
        group = json.dumps(["premier", "laps", [2026], False, None])
        app.selectbox(key="home_coverage_source_group").set_value(group).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error, [item.value for item in app.error])
        self.assertEqual(app.selectbox(key="home_coverage_source_group").value, group)
        app.number_input(key="home_coverage_source_page").set_value(2).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        records = next(table.value for table in app.dataframe if "lap_number" in table.value)
        self.assertEqual(records["lap_number"].tolist(), [51, 52])
        self.assertEqual(records["source_row"].tolist(), [51, 52])
        self.assertTrue(records["is_pit"].all())
        self.assertTrue(records["t2"].isna().all())
        record = ("por-race", "a", 52)
        number = next(item for item in app.number_input
                      if item.key.startswith("home_coverage_source_lap_row_lookup_"))
        number.set_value(52).run()
        button = next(item for item in app.button
                      if item.key.startswith("home_coverage_source_lap_row_lookup_open_"))
        button.click().run()
        self.assertEqual(app.selectbox(key="home_coverage_source_lap").value, record)
        app.button(key="home_coverage_source_lap_record_open").click().run()
        self.assertFalse(app.exception)
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="home_view").value, "home_coverage")
        self.assertEqual(app.number_input(key="home_coverage_source_page").value, 2)
        self.assertEqual(app.selectbox(key="home_coverage_source_group").value, group)
        self.assertEqual(app.selectbox(key="home_coverage_source_lap").value, record)
        native_plotly = st.plotly_chart
        sector_group = json.dumps(["premier", "sectors_t1", [2026], False, None])

        def select_t1(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if kwargs.get("key") == "home_coverage_laps":
                return {"selection": {"points": [{"customdata": [sector_group]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=select_t1):
            app.run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        records = next(table.value for table in app.dataframe if "lap_number" in table.value)
        self.assertEqual(records["lap_number"].tolist(), [51])
        self.assertTrue(records["t2"].isna().all())
        drift = True
        app.run()
        self.assertFalse(app.exception)
        self.assertTrue(any("displayed coverage population" in item.value for item in app.error))

    def test_dominance_sources_separate_standings_scores_from_full_race_rates_and_return(self):
        incomplete = False

        def query(sql, conn=None, params=None):
            if "HAVING COUNT(c.points)=COUNT(*)" in sql and "COUNT(*) AS races" in sql:
                self.assertIn("s.session_type = 'RAC' AND e.season_year>=1990", sql)
                return pd.DataFrame([
                    dict(season_year=2026, rider="Shared Name", pts=24, wins=1, podiums=2, races=53),
                    dict(season_year=2026, rider="Runner", pts=20, wins=0, podiums=1, races=1),
                ])
            if "SELECT cs.position, cs.rider_id" in sql:
                return pd.DataFrame([
                    dict(position=position, rider_id=identity, rider=name, points=points,
                         constructor="Ducati", category=" MotoGP™ ", constructor_id="bike",
                         constructor_name="Ducati", source_json="{}", is_final=True,
                         source_url="https://example.test/standings")
                    for position, identity, name, points in [
                        (1, "a", "Shared Name", 100), (2, "b", "Runner", 75), (3, "c", "Other", 60),
                    ]
                ])
            if "SELECT g.rider_season_group_id" in sql:
                self.assertIn("s.session_type IN ('RAC')", sql)
                rows = []
                for group, name in zip(params[:-1:2], params[1:-1:2]):
                    entries = [
                        (f"aaa-{index:03d}", "a", 0, 5, "INSTND", "FINISHED") for index in range(50)
                    ] + [
                        ("por-race", "a", 25, 1, "INSTND", "FINISHED"),
                        ("zz-negative", "b", -1, 2, "OUTSTND", "FINISHED"),
                        ("zz-dns", "b", 0, None, "NOTSTARTED", "CANCELLED"),
                    ] if name == "Shared Name" else [("zz-runner", "c", 20, 2, "INSTND", "FINISHED")]
                    for session, identity, points, position, status, session_status in entries:
                        rows.append(dict(
                            rider_season_group_id=group, season_year=2026, event_id="por", category="MotoGP",
                            session_id=session, session_type="RAC", session_number=None, rider_id=identity,
                            rider=name.upper(), points=points, position=position, status=status,
                            source_kind="official-api", session_status=session_status, session_label="Race",
                            short_name="POR", circuit_name="Sample Circuit", circuit_place="Sample City",
                        ))
                result = pd.DataFrame(rows)
                return result[result["session_id"].ne("por-race")] if incomplete else result
            return sample_grid_query(sql, conn, params)

        self.read_sql.side_effect = query
        native_plotly = st.plotly_chart

        def select_rates(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if str(kwargs.get("key", "")).startswith("dominance_rates_"):
                return {"selection": {"points": [{"customdata": [json.dumps([2026, "rates"])]}]}}
            return result

        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.session_state["_view_filters"] = {
            "viz_crossyear": {"cross_analysis": get_translator("en")("cross_season_dominance")},
        }
        with patch("streamlit.plotly_chart", side_effect=select_rates):
            app.selectbox(key="nav_group").set_value("nav_history").run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            dom = next(table.value for table in app.dataframe if "Margin" in table.value)
            self.assertEqual(dom[["Points", "Runner-up Pts", "Margin", "Races"]].iloc[0].tolist(),
                             [100, 75, 25, 53])
            self.assertEqual(dom[["Win Rate %", "Podium Rate %"]].iloc[0].tolist(), [1.9, 3.8])
            app.number_input(key="dominance_source_destination_page").set_value(2).run()
            records = next(table.value for table in app.dataframe if "champion_input" in table.value)
            self.assertEqual(len(records), 3)
            self.assertEqual(set(records["points"]), {25, -1, 0})
            self.assertEqual(records["win_input"].sum(), 1)
            self.assertEqual(records["podium_input"].sum(), 2)
            record = ("por-race", "a")
            app.selectbox(key="dominance_source_destination").set_value(record).run()
            app.button(key="dominance_source_destination_open").click().run()
            self.assertFalse(app.exception)
            app.button(key="return_to_report").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="dominance_source_year").value, 2026)
            self.assertEqual(app.selectbox(key="dominance_source_mode").value, "rates")
            self.assertEqual(app.number_input(key="dominance_source_destination_page").value, 2)
            self.assertEqual(app.selectbox(key="dominance_source_destination").value, record)
            app.selectbox(key="dominance_source_mode").set_value("all").run()
            app.number_input(key="dominance_source_destination_page").set_value(2).run()
            records = next(table.value for table in app.dataframe if "champion_input" in table.value)
            self.assertEqual(len(records), 4)
            self.assertEqual(records["champion_input"].sum(), 3)
            app.selectbox(key="dominance_source_mode").set_value("standings").run()
            standings = next(table.value for table in app.dataframe if "source_url" in table.value)
            self.assertEqual(standings["points"].tolist(), [100, 75])
            self.assertEqual(standings["category"].tolist(), [" MotoGP™ "] * 2)
            number = next(item for item in app.number_input
                          if item.key.startswith("dominance_source_standing_destination_row_lookup_"))
            number.set_value(1).run()
            button = next(item for item in app.button
                          if item.key.startswith("dominance_source_standing_destination_row_lookup_open_"))
            button.click().run()
            self.assertEqual(app.selectbox(key="dominance_source_standing_destination").value,
                             (2026, " MotoGP™ ", "a"))
            self.assertTrue(any(button.key == "dominance_source_standing_open_season" for button in app.button))
            self.assertTrue(any(button.key == "dominance_source_standing_open_rider" for button in app.button))
            self.assertTrue(any(button.url == "https://example.test/standings" for button in app.link_button))
        incomplete = True
        app.selectbox(key="dominance_source_mode").set_value("rates").run()
        self.assertFalse(app.exception)
        self.assertTrue(any("SQL race counts" in value.value for value in app.error))

    def test_bar_race_frame_sources_keep_intervening_inputs_and_exact_return(self):
        translator = get_translator("en")

        def query(sql, conn=None, params=None):
            if "GROUP BY e.season_year, e.short_name, e.date_end" in sql and "AS Item" in sql:
                item = "Ducati" if "COALESCE" in sql else "Shared Name"
                parents = [
                    dict(season_year=2026, short_name=gp, date_end=date, Item=name,
                         wins=wins, pts=points, source_count=count)
                    for gp, date, name, wins, points, count in [
                        ("POR", "2026-03-01", item, 2, 40, 52),
                        ("USA", "2026-04-01", item, 0, -3, 1),
                        ("JPN", "2026-05-01", "Outside", 1, 25, 1),
                    ]
                ]
                if params == [1, 1]:
                    parents.insert(0, dict(season_year=1980, short_name="OLD", date_end="1980-03-01",
                                           Item=item, wins=1, pts=None, source_count=1))
                parents.extend([
                    dict(season_year=2026, short_name="JPN", date_end="2026-05-01",
                         Item=f"Hidden-{index}", wins=0, pts=1, source_count=1) for index in range(21)
                ])
                return pd.DataFrame(parents)
            if "SELECT g.source_group_id" in sql:
                rows = []
                for group, year, gp, date, item in zip(*[params[index::5] for index in range(5)]):
                    entries = [(f"aaa-{index:03d}", "a", "RAC", 0, 5) for index in range(50)] + [
                        ("por-race", "a", "RAC", 25, 1), ("zz-restart", "b", "RAC", 15, 1),
                    ] if gp == "POR" else [
                        (f"zz-{gp}-{item}-race", "a", "RAC",
                         -3 if gp == "USA" else None if gp == "OLD" else 1 if item.startswith("Hidden-") else 25,
                         2 if gp == "USA" else 5 if item.startswith("Hidden-") else 1)
                    ]
                    for session, identity, kind, points, position in entries:
                        rows.append(dict(
                            source_group_id=group, season_year=int(year), event_id="por", category="MotoGP",
                            session_id=session, rider_id=identity, rider="Shared Name", source_item=item,
                            position=position, points=points, status="INSTND", source_kind="official-api",
                            session_type=kind, session_label="Race", session_status="FINISHED",
                            short_name=gp, date_end=date, circuit_name="Sample Circuit", circuit_place="Sample City",
                        ))
                return pd.DataFrame(rows)
            return sample_grid_query(sql, conn, params)

        self.read_sql.side_effect = query
        for metric in ("constructor_points", "rider_wins"):
            with self.subTest(metric=metric):
                app = self.start_app()
                app.session_state["selected_view_nav_history"] = "viz_crossyear"
                app.session_state["_view_filters"] = {
                    "viz_crossyear": {"cross_analysis": translator("cross_bar_chart_race"),
                                     "bar_race_metric": translator(metric), "bar_race_step": 2},
                }
                app.selectbox(key="nav_group").set_value("nav_history").run()
                self.assertFalse(app.exception)
                item = "Ducati" if metric == "constructor_points" else "Shared Name"
                figure = json.loads(app.get("plotly_chart")[-1].proto.spec)
                final = next(frame for frame in figure["frames"] if frame["name"].endswith("JPN 2026"))
                bar = next(trace for trace in final["data"] if item in trace.get("y", []))
                values = bar["x"]
                if isinstance(values, dict):
                    values = np.frombuffer(base64.b64decode(values["bdata"]), dtype=values["dtype"]).tolist()
                self.assertEqual(values[bar["y"].index(item)], 37 if metric == "constructor_points" else 3)
                app.selectbox(key="bar_race_source_frame").set_value("JPN 2026").run()
                app.selectbox(key="bar_race_source_item").set_value(item).run()
                self.assertFalse(app.exception)
                self.assertFalse(app.error)
                app.number_input(key="bar_race_source_destination_page").set_value(2).run()
                records = next(value.value for value in app.dataframe if "metric_input" in value.value)
                self.assertIn("USA", records["short_name"].tolist())
                self.assertIn(-3, records["points"].tolist())
                self.assertEqual(len(records), 3 if metric == "constructor_points" else 4)
                record = ("por-race", "a")
                app.selectbox(key="bar_race_source_destination").set_value(record).run()
                app.button(key="bar_race_source_destination_open").click().run()
                self.assertFalse(app.exception)
                app.button(key="return_to_report").click().run()
                self.assertFalse(app.exception)
                self.assertEqual(app.radio(key="bar_race_metric").value, translator(metric))
                self.assertEqual(app.slider(key="bar_race_step").value, 2)
                self.assertEqual(app.selectbox(key="bar_race_source_frame").value, "JPN 2026")
                self.assertEqual(app.selectbox(key="bar_race_source_destination").value, record)
                app.selectbox(key="bar_race_source_frame").set_value("start").run()
                self.assertFalse(any("metric_input" in value.value for value in app.dataframe))
                app.selectbox(key="bar_race_source_frame").set_value("ranking").run()
                app.selectbox(key="bar_race_source_item").set_value("all").run()
                self.assertFalse(app.error)
                app.number_input(key="bar_race_source_destination_page").set_value(2).run()
                records = next(value.value for value in app.dataframe if "metric_input" in value.value)
                self.assertEqual(records.loc[records["source_item"].str.startswith("Hidden-"),
                                             "source_item"].nunique(), 21)

    def test_bar_race_loader_owns_sql_names_null_dates_and_constructor_join(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        helper = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                      and node.name == "load_bar_race_source_rows")
        query = Mock(return_value=pd.DataFrame())
        namespace = {"pd": pd, "premier_q": query}
        exec(compile(ast.Module(body=[helper], type_ignores=[]), "bar-race-loader", "exec"), namespace)
        groups = pd.DataFrame([
            dict(source_group_id=str(index), season_year=1980, short_name=None, date_end=None, Item="ALIAS ")
            for index in range(601)
        ])
        namespace["load_bar_race_source_rows"](groups, True, "premier")
        self.assertEqual([len(call.args[1]) for call in query.call_args_list], [1500, 1500, 5])
        for call in query.call_args_list:
            self.assertEqual(call.args[1][:5], [call.args[1][0], 1980, None, None, "ALIAS "])
            self.assertIn("LEFT JOIN riders", call.args[0])
            self.assertIn("LEFT JOIN teams", call.args[0])
            self.assertNotIn("team_aliases", call.args[0])
            self.assertNotIn("c.points>0", call.args[0])
        query.reset_mock()
        namespace["load_bar_race_source_rows"](groups.iloc[:1], False, "premier")
        self.assertNotIn("JOIN teams", query.call_args.args[0])
        self.assertIn("JOIN riders", query.call_args.args[0])

    def test_constructor_era_sources_retain_full_denominator_mapping_and_exact_return(self):
        parents = pd.DataFrame([
            dict(season_year=year, category="MotoGP", constructor=constructor, wins=wins)
            for year, constructor, wins in [
                (2026, "Ducati", 51), (2026, "A", 1), (2026, "B", 1),
                (2026, "C", 1), (2026, "D", 1), (2026, None, 1), (2026, " ", 1),
                (2010, "C", 100),
            ]
        ])
        incomplete = False

        def query(sql, conn=None, params=None):
            if "SELECT event_id, circuit_name, circuit_place, country_name" in sql:
                return pd.DataFrame([dict(
                    event_id="por", circuit_name="Sample Circuit", circuit_place="Sample City",
                    country_name="Portugal", season_year=2026,
                )])
            if "SELECT e.season_year, s.category, COALESCE" in sql and "COUNT(*) AS wins" in sql:
                return parents.copy()
            if "SELECT g.source_group_id" in sql:
                self.assertIn("s.status='FINISHED' AND c.position=1", sql)
                self.assertIn("LEFT JOIN riders", sql)
                rows = []
                for group, year, category, constructor in zip(*[params[index::4] for index in range(4)]):
                    count = int(parents[
                        parents["season_year"].eq(year) & (
                            parents["constructor"].isna() if constructor is None
                            else parents["constructor"].eq(constructor)
                        )
                    ]["wins"].iloc[0])
                    for index in range(count):
                        session = "por-race" if constructor == "Ducati" and index == 50 else (
                            f"aaa-{index:03d}" if constructor == "Ducati" else f"zz-{group}-{index}"
                        )
                        rows.append(dict(
                            source_group_id=group, season_year=year, category=category,
                            raw_constructor=constructor, session_id=session, event_id="por",
                            rider_id="a", rider="Sample Rider 1", position=1, points=None,
                            status="INSTND", source_kind="official-api", session_type="RAC",
                            session_label="Race", session_status="FINISHED", short_name="POR",
                            circuit_name="Sample Circuit", circuit_place="Sample City",
                        ))
                result = pd.DataFrame(rows)
                return result[result["session_id"].ne("por-race")] if incomplete else result
            return sample_grid_query(sql, conn, params)

        self.read_sql.side_effect = query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.session_state["_view_filters"] = {
            "viz_crossyear": {"cross_analysis": get_translator("en")("cross_constructor_eras"),
                             "constructor_era_top": 3},
        }
        native_plotly = st.plotly_chart
        group = json.dumps(["MotoGP", 2020, get_translator("en")("constructor_other")])

        def select_other(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if str(kwargs.get("key", "")).startswith("constructor_eras_"):
                return {"selection": {"points": [{"customdata": [3, group]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=select_other):
            app.selectbox(key="nav_group").set_value("nav_history").run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            app.number_input(key="constructor_era_source_destination_page").set_value(2).run()
            records = next(item.value for item in app.dataframe if "segment_input" in item.value)
            self.assertEqual(len(records), 7)
            self.assertEqual(records["segment_input"].sum(), 3)
            self.assertEqual(set(records.loc[records["segment_input"], "raw_constructor"]), {"A", "B", "D"})
            record = ("por-race", "a")
            app.selectbox(key="constructor_era_source_destination").set_value(record).run()
            app.button(key="constructor_era_source_destination_open").click().run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            app.button(key="return_to_report").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.slider(key="constructor_era_top").value, 3)
            self.assertEqual(app.selectbox(key="constructor_era_source_group").value, group)
            self.assertEqual(app.number_input(key="constructor_era_source_destination_page").value, 2)
            self.assertEqual(app.selectbox(key="constructor_era_source_destination").value, record)
            app.button(key="constructor_era_source_destination_circuit").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="circuit_selection").value,
                             circuit_key("Sample Circuit", "Sample City"))
            app.button(key="return_to_report").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="constructor_era_source_destination").value, record)
            app.selectbox(key="constructor_era_source_group").set_value("all").run()
            self.assertEqual(app.selectbox(key="constructor_era_source_group").value, "all")
            self.assertEqual(app.number_input(key="constructor_era_source_destination_page").max, 4)
        incomplete = True
        app.selectbox(key="constructor_era_source_group").set_value(group).run()
        self.assertFalse(app.exception)
        self.assertTrue(any("SQL winner counts" in item.value for item in app.error))

    def test_constructor_era_loader_preserves_null_raw_class_and_binding_budget(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        helper = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                      and node.name == "load_constructor_era_source_rows")
        query = Mock(return_value=pd.DataFrame())
        namespace = {"pd": pd, "premier_q": query}
        exec(compile(ast.Module(body=[helper], type_ignores=[]), "era-loader", "exec"), namespace)
        groups = pd.DataFrame([
            dict(source_group_id=str(index), season_year=1970, stored_category=" 500cc ",
                 raw_constructor=None) for index in range(801)
        ])
        namespace["load_constructor_era_source_rows"](groups, ("premier", "350cc"))
        self.assertEqual([len(call.args[1]) for call in query.call_args_list], [1600, 1600, 4])
        for call in query.call_args_list:
            self.assertEqual(call.args[1][2:4], [" 500cc ", None])
            self.assertIn("g.constructor IS NULL", call.args[0])
            self.assertNotIn("team_aliases", call.args[0])
            self.assertNotIn("c.points IS NOT NULL", call.args[0])
            self.assertEqual(call.kwargs["family"], ("premier", "350cc"))

    def test_constructor_eras_show_unknown_victories_and_separate_actual_classes(self):
        def constructor_query(sql, conn=None, params=None):
            if "COUNT(*) AS wins" in sql and "GROUP BY e.season_year, s.category" in sql:
                self.assertIn("COALESCE(c.constructor_name, t.constructor)", sql)
                return pd.DataFrame([
                    dict(season_year=1970, category=category, constructor=constructor, wins=wins)
                    for category, constructor, wins in [
                        ("500cc", "MV Agusta", 3), ("500cc", None, 1), ("350cc", "Yamaha", 2),
                    ] if category != "350cc" or category_sql("350cc") in sql
                ])
            return sample_query(sql, conn, params)

        self.read_sql.side_effect = constructor_query
        native_selectbox = st.selectbox
        translator = get_translator("en")

        def select_eras(*args, **kwargs):
            result = native_selectbox(*args, **kwargs)
            return translator("cross_constructor_eras") \
                if kwargs.get("key") == "cross_analysis" else result

        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.selectbox(key="nav_group").set_value("nav_history")
        with patch("streamlit.selectbox", side_effect=select_eras):
            app.run()
        app.multiselect(key="scope_categories").set_value(["premier", "350cc"])
        for label, language in [("🇬🇧 English", "en"), ("🇪🇸 Español", "es"), ("🇮🇹 Italiano", "it")]:
            translator = get_translator(language)
            app.selectbox(key="language").select(label)
            with patch("streamlit.selectbox", side_effect=select_eras):
                app.run()
            self.assertFalse(app.exception)
            self.assertFalse(app.warning)
            table = next(table.value for table in app.dataframe
                         if translator("constructor_win_share") in table.value)
            self.assertEqual(set(table[translator("category")]), {"500cc", "350cc"})
            self.assertEqual(table[translator("wins")].sum(), 6)
            unknown = table[table[translator("constructor")].eq(translator("constructor_unknown"))]
            self.assertEqual(unknown[translator("constructor_win_share")].tolist(), [25])
            np.testing.assert_allclose(table.groupby(translator("category"))[
                translator("constructor_win_share")].sum(), 100)
            figure = next(
                figure for figure in (json.loads(chart.proto.spec) for chart in app.get("plotly_chart"))
                if any(trace.get("name") == translator("constructor_unknown") for trace in figure["data"])
            )
            self.assertEqual(figure["layout"]["xaxis"]["type"], "category")
            self.assertEqual({annotation["text"] for annotation in figure["layout"]["annotations"]},
                             {"500cc", "350cc"})

    def test_availability_heatmap_is_quality_only_and_localized(self):
        app = self.start_app()
        self.assertNotIn("Archive availability by year and class", [heading.value for heading in app.subheader])
        app.radio(key="home_view").set_value("home_coverage").run()
        app.radio(key="archive_availability_metric").set_value("sectors").run()
        for label, language in [("🇬🇧 English", "en"), ("🇪🇸 Español", "es"), ("🇮🇹 Italiano", "it")]:
            app.selectbox(key="language").select(label).run()
            self.assertFalse(app.exception)
            translator = get_translator(language)
            self.assertIn(translator("archive_availability_title"), [heading.value for heading in app.subheader])
            figure = next(json.loads(chart.proto.spec) for chart in app.get("plotly_chart")
                          if json.loads(chart.proto.spec)["layout"].get("title", {}).get("text")
                          == translator("archive_metric_sectors"))
            self.assertEqual(figure["data"][0]["x"], [2025, 2026])
            self.assertEqual(figure["data"][0]["y"], ["MotoGP", "Moto3"])
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        self.assertFalse(app.exception)
        self.assertNotIn(get_translator("it")("archive_availability_title"), [h.value for h in app.subheader])
        self.assertFalse(app.warning)

    def test_archive_availability_query_counts_sources_without_join_fanout(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        loader = next(node for node in tree.body
                      if isinstance(node, ast.FunctionDef) and node.name == "load_archive_availability")
        loader.decorator_list = []
        with closing(sqlite3.connect(":memory:")) as connection:
            connection.executescript("""
                ATTACH DATABASE ':memory:' AS dbo;
                CREATE TABLE events(event_id TEXT, season_year INT);
                CREATE TABLE sessions(session_id TEXT, event_id TEXT, category TEXT, session_type TEXT, status TEXT);
                CREATE TABLE championship_standings(season_year INT, category TEXT);
                CREATE TABLE dbo.vw_effective_classifications(session_id TEXT);
                CREATE TABLE laps(session_id TEXT, t1 TEXT, t2 TEXT, t3 TEXT, t4 TEXT);
                INSERT INTO events VALUES ('a',1970),('b',1972),('c',1973);
                INSERT INTO sessions VALUES ('race','a','500cc','RAC','FINISHED'),
                    ('empty','b','500cc','RAC','FINISHED'),('pending','c','500cc','RAC','PENDING');
                INSERT INTO championship_standings VALUES (1970,'500cc'),(1970,'500cc'),(1970,'500cc'),(1975,'350cc');
                INSERT INTO dbo.vw_effective_classifications VALUES ('race'),('race'),('pending');
                INSERT INTO laps VALUES ('race','1','2','3','4'),('race','1','2','3','4'),
                    ('race','1','2','3',NULL),('pending','1','2','3','4');
            """)
            namespace = {
                "scope_predicate": lambda families, column="category": " OR ".join(
                    "(" + category_sql(family, column) + ")" for family in families),
                "q": lambda sql: pd.io.sql.read_sql(sql.replace("N'", "'"), connection),
            }
            exec(compile(ast.Module(body=[loader], type_ignores=[]), str(DASHBOARD), "exec"), namespace)
            rows = namespace["load_archive_availability"](("premier",))
        counts = rows.groupby("season_year")[["standings", "classifications", "laps", "sectors"]].sum()
        self.assertEqual(counts.loc[1970].tolist(), [3, 2, 3, 2])
        self.assertEqual(counts.loc[1972].tolist(), [0, 0, 0, 0])
        self.assertEqual(counts.index.tolist(), [1970, 1972])

    def test_constructor_only_history_and_recorded_winner_pace_render(self):
        def historical(sql, conn=None, params=None):
            if "COUNT(DISTINCT r.rider_id) AS riders" in sql:
                self.assertIn("COALESCE(c.constructor_name, t.constructor)", sql)
                return pd.DataFrame([
                    dict(season_year=1984, constructor="Zundapp", riders=2,
                         total_pts=None, wins=1, race_entries=3)
                ])
            if "c.best_lap_time, l.lap_time" in sql:
                return pd.DataFrame([
                    dict(season_year=2026, date_end="2026-11-22", circuit_name=name,
                         circuit_place=name, session_id=identity, rider="Winner",
                         best_lap_time=None, lap_time=lap)
                    for name, identity, lap in [
                        ("Estoril", "estoril", "1:45.000"),
                        ("Algarve", "algarve", "1:42.000"),
                        ("Algarve", "algarve", "1:43.000"),
                    ]
                ])
            return sample_query(sql, conn, params)

        self.read_sql.side_effect = historical
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.selectbox(key="nav_group").set_value("nav_history")
        native_selectbox = st.selectbox
        for chart in ["cross_constructor_evolution", "cross_circuit_pace"]:
            with self.subTest(chart=chart):
                def select_chart(*args, **kwargs):
                    result = native_selectbox(*args, **kwargs)
                    return get_translator("en")(chart) if kwargs.get("key") == "cross_analysis" else result

                with patch("streamlit.selectbox", side_effect=select_chart):
                    app.run()
                self.assertFalse(app.exception)
                self.assertTrue(app.get("plotly_chart"))
        figure = json.loads(app.get("plotly_chart")[0].proto.spec)
        self.assertEqual({trace["name"] for trace in figure["data"]}, {"Estoril", "Algarve"})
        coordinates = next(trace for trace in figure["data"] if trace["name"] == "Algarve")["x"]
        count = (np.frombuffer(base64.b64decode(coordinates["bdata"]), dtype=coordinates["dtype"]).size
                 if isinstance(coordinates, dict) else len(coordinates))
        self.assertEqual(count, 1)

    def test_titles_are_official_only_and_missing_poles_stay_unavailable(self):
        def rankings(sql, conn=None, params=None):
            if "AS race_starts" in sql:
                return pd.DataFrame([dict(
                    rider="Historical Rider", nationality="IT", race_starts=12, sprint_starts=0,
                    race_wins=10, sprint_wins=0, race_podiums=12, sprint_podiums=0,
                    poles=0, qualifying_entries=0, race_finishes=12, dnfs=0, total_pts=150,
                    seasons=1, first_year=1970, last_year=1970,
                )])
            if "COUNT(*) AS championships" in sql:
                self.assertIn("cs.is_final=1", sql)
                self.assertNotIn("UNION ALL", sql)
                self.assertNotIn("SUM(c.points)", sql)
                return pd.DataFrame([dict(rider="Historical Rider", championships=1)])
            return sample_query(sql, conn, params)

        self.read_sql.side_effect = rankings
        app = self.start_app()
        app.session_state["selected_view_nav_riders"] = "viz_rankings"
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        self.assertFalse(app.exception)
        full = next(table.value for table in app.dataframe if "Nationality" in table.value)
        self.assertEqual(full["Titles"].tolist(), [1])
        self.assertTrue(full["Poles"].isna().all())
        self.assertTrue(full["Pts %"].isna().all())

    def test_concentration_does_not_divide_official_full_season_scores_by_imported_starts(self):
        def partial(sql, conn=None, params=None):
            if "SELECT cs.position" in sql:
                return pd.DataFrame([
                    dict(position=rank, rider=f"Rider {rank}", points=1000 - 100 * rank,
                         constructor="Bike", is_final=True, source_url=None)
                    for rank in [1, 2, 3]
                ])
            if "SUM(c.points) AS pts" in sql:
                return pd.DataFrame([
                    dict(season_year=2026, rider=f"Rider {rank}", pts=points, races=1, sprints=0)
                    for rank, points in [(1, 25), (2, 20), (3, 16)]
                ])
            return sample_query(sql, conn, params)
        self.read_sql.side_effect = partial
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.selectbox(key="nav_group").set_value("nav_history")
        native_selectbox = st.selectbox
        translator = get_translator("en")
        with patch("streamlit.selectbox", side_effect=lambda label, *args, **kwargs:
                   translator("cross_championship_concentration") if label == translator("chart_label")
                   else native_selectbox(label, *args, **kwargs)):
            app.run()
        self.assertFalse(app.exception)
        table = next(table.value for table in app.dataframe if "Champion %" in table.value)
        self.assertEqual(table["Champion %"].tolist(), [100])
        self.assertEqual(table["Champion Pts"].tolist(), [900])

    def test_grid_proxy_includes_unclassified_starters_in_conversion_denominator(self):
        self.read_sql.side_effect = sample_grid_query
        app = self.start_app()
        app.session_state["selected_view_nav_season"] = "viz_grid"
        app.selectbox(key="nav_group").set_value("nav_season").run()
        self.assertFalse(app.exception)
        self.assertIn("50.0%", " ".join(element.value for element in app.markdown))
        app.slider[1].set_value(13).run()
        self.assertFalse(app.exception)
        self.assertIn("66.7%", " ".join(element.value for element in app.markdown))
        records = app.dataframe[0].value
        self.assertEqual(records["rider_id"].tolist(), ["a", "b", "q1-only"])
        self.assertEqual(records["category"].unique().tolist(), ["MotoGP"])
        unclassified = records[records["rider_id"].eq("b")].iloc[0]
        self.assertTrue(pd.isna(unclassified["finish_pos"]))
        self.assertTrue(pd.isna(unclassified["points"]))
        self.assertEqual(unclassified["source_kind"], "external")
        app.selectbox(key="grid_source_metric").set_value("in_top").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["a", "q1-only"])
        app.selectbox(key="grid_source_metric").set_value("starters").run()
        app.radio(key="grid_race_type").set_value("both").run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.dataframe[0].value), 5)
        app.selectbox(key="grid_source_destination").set_value(("por-race", "b")).run()
        app.button(key="grid_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.selectbox(key="sb_gp").value, "por")
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["b"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="view_nav_season").value, "viz_grid")
        self.assertEqual(app.radio(key="grid_race_type").value, "both")
        self.assertEqual(app.slider(key="grid_start_top").value, 13)
        self.assertEqual(app.selectbox(key="grid_source_destination").value, ("por-race", "b"))
        self.assertEqual(len(app.dataframe[0].value), 5)

    def test_grid_heatmap_keyboard_sources_keep_empty_cells_and_missing_denominators(self):
        self.read_sql.side_effect = sample_grid_query
        app = self.start_app()
        app.session_state["selected_view_nav_season"] = "viz_grid"
        app.selectbox(key="nav_group").set_value("nav_season").run()
        app.selectbox(key="grid_extra_source_metric").set_value("frequency").run()
        app.selectbox(key="grid_extra_source_grid").set_value(1).run()
        app.selectbox(key="grid_extra_source_finish").set_value(1).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[-1].value["rider_id"].tolist(), ["a"])
        app.selectbox(key="grid_extra_source_finish").set_value(3).run()
        self.assertTrue(app.dataframe[-1].value.empty)
        self.assertFalse(any(button.key == "grid_extra_source_destination_open" for button in app.button))
        app.selectbox(key="grid_extra_source_metric").set_value("conversion").run()
        app.selectbox(key="grid_extra_source_grid").set_value(2).run()
        app.selectbox(key="grid_extra_source_finish").set_value(1).run()
        records = next(table.value for table in app.dataframe if "in_top_input" in table.value)
        self.assertEqual(records["rider_id"].tolist(), ["a", "b"])
        self.assertEqual(records["in_top_input"].tolist(), [True, False])
        self.assertTrue(pd.isna(records.iloc[1]["finish_pos"]))
        self.assertTrue(pd.isna(records.iloc[1]["points"]))
        record = ("por-race", "b")
        app.selectbox(key="grid_extra_source_destination").set_value(record).run()
        app.button(key="grid_extra_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["b"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="grid_extra_source_metric").value, "conversion")
        self.assertEqual(app.selectbox(key="grid_extra_source_grid").value, 2)
        self.assertEqual(app.selectbox(key="grid_extra_source_finish").value, 1)
        self.assertEqual(app.selectbox(key="grid_extra_source_destination").value, record)

    def test_grid_year_marker_sources_preserve_manual_empty_year_without_zero_rate(self):
        self.read_sql.side_effect = sample_grid_query
        app = self.start_app()
        app.session_state["selected_view_nav_season"] = "viz_grid"
        app.selectbox(key="nav_group").set_value("nav_season").run()
        native_plotly = st.plotly_chart

        def select_year(figure, *args, **kwargs):
            native_plotly(figure, *args, **kwargs)
            return {"selection": {"points": [{"customdata": ["2026"]}]}} if str(kwargs.get("key", "")).startswith("grid_year_trend_") else {"selection": {"points": []}}

        with patch("streamlit.plotly_chart", side_effect=select_year):
            app.run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertEqual(app.selectbox(key="grid_extra_source_metric").value, "trend")
            self.assertEqual(app.selectbox(key="grid_extra_source_year").value, 2026)
            records = next(table.value for table in app.dataframe if "in_top_input" in table.value)
            self.assertEqual(records["rider_id"].tolist(), ["a", "b"])
            self.assertEqual(records["in_top_input"].tolist(), [True, False])
            app.selectbox(key="grid_extra_source_year").set_value(2025).run()
            self.assertEqual(app.selectbox(key="grid_extra_source_year").value, 2025)
            self.assertTrue(next(table.value for table in app.dataframe if "in_top_input" in table.value).empty)
            self.assertFalse(app.error)

    def test_grid_bar_selection_and_keyboard_scope_use_exact_contributors(self):
        self.read_sql.side_effect = sample_grid_query
        native_plotly = st.plotly_chart
        source_groups = []
        selected_points = [{"customdata": ["top:1"]}]

        def selected_chart(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if kwargs.get("key", "").startswith("grid_conversion_"):
                source_groups.extend(row[0] for row in figure.data[0].customdata)
                return {"selection": {"points": selected_points}}
            return result

        with patch("streamlit.plotly_chart", side_effect=selected_chart):
            app = self.start_app()
            app.session_state["selected_view_nav_season"] = "viz_grid"
            app.selectbox(key="nav_group").set_value("nav_season").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="grid_source_threshold").value, 1)
            self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["a"])
            self.assertEqual(source_groups[:10], [f"top:{value}" for value in range(1, 11)])
            app.selectbox(key="grid_source_threshold").set_value(10).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["a", "b"])
            self.assertEqual(app.selectbox(key="grid_source_threshold").value, 10)
            self.assertTrue(any("por-race · a" in label for label in app.selectbox(key="grid_source_destination").options))
            self.assertTrue(any("por-race · b" in label for label in app.selectbox(key="grid_source_destination").options))
            app.selectbox(key="language").select("🇪🇸 Español").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="grid_source_threshold").value, 10)
            self.assertEqual(app.radio(key="grid_race_type").value, "RAC")
            selected_points = [{"customdata": ["top:999"]}]
            app.run()
            self.assertTrue(app.error)
            self.assertFalse(app.exception)

    def test_cross_dnf_sources_keep_session_only_denominator_without_fake_rider(self):
        def source_query(sql, conn=None, params=None):
            rows = sample_reliability_query(
                "SELECT e.season_year, r.full_name AS rider, cl.status", conn, [2025, 2026],
            )
            sessions = rows.drop_duplicates("session_id").drop(columns=["rider_id", "rider", "status", "points", "source_kind"])
            sessions = pd.concat([sessions, pd.DataFrame([{
                **sessions.iloc[-1].to_dict(), "session_id": "por-empty",
            }])], ignore_index=True)
            if "SELECT e.season_year, cl.status, COUNT(*) AS cnt" in sql:
                return rows.groupby(["season_year", "status"], dropna=False).size().reset_index(name="cnt")
            if "COUNT(DISTINCT s.session_id) AS n_races" in sql:
                return sessions.groupby("season_year")["session_id"].nunique().reset_index(name="n_races")
            if "SELECT e.season_year, cl.status, e.event_id" in sql:
                return rows[rows["season_year"].eq(params[0])]
            if "SELECT e.season_year, e.event_id, s.session_id" in sql:
                return sessions[sessions["season_year"].eq(params[0])]
            if "SELECT session_id, session_type" in sql:
                metadata = sample_query(sql, conn, params).iloc[0].to_dict()
                return pd.DataFrame([{**metadata, "session_id": identity} for identity in sessions["session_id"]])
            if "SELECT c.position" in sql and params[1] == "por-empty":
                return sample_reliability_query(sql, conn, params).iloc[:0]
            return sample_reliability_query(sql, conn, params)

        self.read_sql.side_effect = source_query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.session_state["_view_filters"] = {"viz_crossyear": {"cross_analysis": get_translator("en")("cross_dnf_safety")}}
        app.selectbox(key="nav_group").set_value("nav_history").run()
        app.selectbox(key="dnf_source_year").set_value(2026).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        records = next(table.value for table in app.dataframe if "non_finished_input" in table.value)
        self.assertEqual(len(records), 9)
        self.assertEqual(records["non_finished_input"].sum(), 9)
        self.assertEqual(records["retirement_input"].sum(), 2)
        native_plotly = st.plotly_chart

        def select_other(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if str(kwargs.get("key", "")).startswith("cross_dnf_breakdown_"):
                return {"selection": {"points": [{"customdata": [json.dumps(["2026", "Other"])]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=select_other):
            app.run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="dnf_source_outcome").value, "Other")
        records = next(table.value for table in app.dataframe if "non_finished_input" in table.value)
        self.assertEqual(len(records), 9)
        self.assertEqual(records["outcome_input"].sum(), 6)
        sessions = next(table.value for table in app.dataframe if "has_classification_input" in table.value)
        self.assertEqual(len(sessions), 10)
        self.assertFalse(sessions.set_index("session_id").loc["por-empty", "has_classification_input"])
        ordinal = int(sessions.set_index("session_id").loc["por-empty", "source_row"])
        number = next(item for item in app.number_input
                      if item.key.startswith("dnf_source_session_row_lookup_"))
        number.set_value(ordinal).run()
        next(item for item in app.button
             if item.key.startswith("dnf_source_session_row_lookup_open_")).click().run()
        self.assertEqual(app.selectbox(key="dnf_source_session").value, "por-empty")
        link = next(element for element in app.get("link_button") if "/paddock/" in element.proto.url)
        self.assertNotIn("highlight=", link.proto.url)
        app.button(key="dnf_source_session_record_open").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertTrue(any("SELECT c.position" in call.args[0] and call.kwargs.get("params") == [2026, "por-empty"]
                            for call in self.read_sql.call_args_list))
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="dnf_source_year").value, 2026)
        self.assertEqual(app.selectbox(key="dnf_source_session").value, "por-empty")

    def test_cross_dnf_marker_retains_page_two_classification_and_manual_year(self):
        def source_query(sql, conn=None, params=None):
            rows = sample_reliability_query(
                "SELECT e.season_year, r.full_name AS rider, cl.status", conn, [2025, 2026],
            )
            template = rows[rows["session_id"].eq("por-race")].iloc[0].to_dict()
            rows = pd.concat([rows, pd.DataFrame([
                {**template, "rider_id": f"zz-{index:03d}"} for index in range(45)
            ])], ignore_index=True)
            sessions = rows.drop_duplicates("session_id").drop(columns=["rider_id", "rider", "status", "points", "source_kind"])
            if "SELECT e.season_year, cl.status, COUNT(*) AS cnt" in sql:
                return rows.groupby(["season_year", "status"], dropna=False).size().reset_index(name="cnt")
            if "COUNT(DISTINCT s.session_id) AS n_races" in sql:
                return sessions.groupby("season_year")["session_id"].nunique().reset_index(name="n_races")
            if "SELECT e.season_year, cl.status, e.event_id" in sql:
                return rows[rows["season_year"].eq(params[0])]
            if "SELECT e.season_year, e.event_id, s.session_id" in sql:
                return sessions[sessions["season_year"].eq(params[0])]
            if "SELECT session_id, session_type" in sql:
                metadata = sample_query(sql, conn, params).iloc[0].to_dict()
                return pd.DataFrame([{**metadata, "session_id": identity} for identity in sessions["session_id"]])
            return sample_reliability_query(sql, conn, params)

        self.read_sql.side_effect = source_query
        native_plotly = st.plotly_chart

        def select_year(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if str(kwargs.get("key", "")).startswith("cross_dnf_average_"):
                return {"selection": {"points": [{"customdata": ["2026"]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=select_year):
            app = self.start_app()
            app.session_state["selected_view_nav_history"] = "viz_crossyear"
            app.session_state["_view_filters"] = {"viz_crossyear": {"cross_analysis": get_translator("en")("cross_dnf_safety")}}
            app.selectbox(key="nav_group").set_value("nav_history").run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            self.assertEqual(app.selectbox(key="dnf_source_year").value, 2026)
            app.number_input(key="dnf_source_destination_page").set_value(2).run()
            records = next(table.value for table in app.dataframe if "non_finished_input" in table.value)
            self.assertEqual(len(records), 4)
            record = ("rel-6", "identity-a")
            app.selectbox(key="dnf_source_destination").set_value(record).run()
            app.button(key="dnf_source_destination_open").click().run()
            self.assertFalse(app.exception)
            self.assertFalse(app.error)
            app.button(key="return_to_report").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.number_input(key="dnf_source_destination_page").value, 2)
            self.assertEqual(app.selectbox(key="dnf_source_destination").value, record)
            app.selectbox(key="dnf_source_year").set_value(2025).run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="dnf_source_year").value, 2025)
            self.assertEqual(app.number_input(key="dnf_source_destination_page").value, 1)

    def test_reliability_year_sources_keep_complete_denominators_and_eligibility_return(self):
        self.read_sql.side_effect = sample_reliability_query
        app = self.start_app()
        app.session_state["selected_view_nav_season"] = "viz_reliability"
        app.selectbox(key="nav_group").set_value("nav_season").run()
        app.selectbox(key="rel_year_source_group").set_value("Shared Name").run()
        app.selectbox(key="rel_year_source_year").set_value(2026).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        records = app.dataframe[0].value
        self.assertEqual(len(records), 6)
        self.assertTrue(records["cell_input"].all())
        self.assertFalse(records["finished_input"].any())
        self.assertTrue(records["points"].isna().all())
        self.assertEqual(records["status"].isna().sum(), 1)
        self.assertIn("NOTSTARTED", records["status"].tolist())
        app.selectbox(key="rel_year_source_mode").set_value("eligibility").run()
        self.assertEqual(len(app.dataframe[0].value), 7)
        self.assertEqual(app.dataframe[0].value["cell_input"].sum(), 6)
        app.selectbox(key="rel_year_source_destination").set_value(("rel-0", "identity-a")).run()
        self.assertTrue(app.button(key="rel_year_source_destination_open").disabled)
        app.selectbox(key="rel_year_source_mode").set_value("cell").run()
        record = ("por-race", "identity-b")
        app.selectbox(key="rel_year_source_destination").set_value(record).run()
        app.button(key="rel_year_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["identity-b"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="rel_year_source_group").value, "Shared Name")
        self.assertEqual(app.selectbox(key="rel_year_source_year").value, 2026)
        self.assertEqual(app.selectbox(key="rel_year_source_mode").value, "cell")
        self.assertEqual(app.selectbox(key="rel_year_source_destination").value, record)

    def test_reliability_year_sources_preserve_empty_cells_and_reject_eligibility_drift(self):
        mismatch = False

        def three_years(sql, conn=None, params=None):
            if "SELECT DISTINCT season_year" in sql:
                return pd.DataFrame({"season_year": [2026, 2025, 2024]})
            if "SELECT e.season_year, r.full_name AS rider, cl.status" in sql:
                rows = sample_reliability_query(sql.replace("COUNT(*) AS cnt", "cl.source_kind"), conn, params)
                earlier = pd.DataFrame([
                    {**rows.iloc[0].to_dict(), "rider": "Earlier", "season_year": year,
                     "session_id": f"earlier-{year}", "rider_id": "earlier"}
                    for year in [2024, 2025]
                ])
                rows = pd.concat([rows, earlier], ignore_index=True)
                if "COUNT(*) AS cnt" in sql:
                    return rows.groupby(["season_year", "rider", "status"], dropna=False).size().reset_index(name="cnt")
                if mismatch:
                    rows.loc[rows["rider"].eq("Shared Name") & rows["season_year"].eq(2025), "status"] = "OUTSTND"
                return rows
            return sample_reliability_query(sql, conn, params)

        self.read_sql.side_effect = three_years
        app = self.start_app()
        app.session_state["selected_view_nav_season"] = "viz_reliability"
        app.selectbox(key="nav_group").set_value("nav_season").run()
        app.selectbox(key="rel_year_source_group").set_value("Shared Name").run()
        app.selectbox(key="rel_year_source_year").set_value(2024).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertTrue(app.dataframe[0].value.empty)
        self.assertTrue(any("2024: 0/0 (—)" in caption.value for caption in app.caption))
        self.assertFalse(any(button.key == "rel_year_source_destination_open" for button in app.button))
        app.selectbox(key="rel_year_source_year").set_value(2026).run()
        mismatch = True
        app.run()
        self.assertFalse(app.exception)
        self.assertTrue(any("do not match" in error.value for error in app.error))
        self.assertFalse(any(button.key == "rel_year_source_destination_open" for button in app.button))

    def test_reliability_year_sources_bound_pages_and_restore_exact_row(self):
        def many_rows(sql, conn=None, params=None):
            if "SELECT e.season_year, r.full_name AS rider, cl.status" not in sql:
                rows = sample_reliability_query(sql, conn, params)
                if "SELECT session_id, session_type" in sql:
                    rows["session_id"] = "year-047"
                return rows
            rows = sample_reliability_query(sql.replace("COUNT(*) AS cnt", "cl.source_kind"), conn, params)
            template = rows.loc[rows["session_id"].eq("por-race")].iloc[0].to_dict()
            rows = pd.concat([rows, pd.DataFrame([
                {**template, "session_id": f"year-{index:03d}"} for index in range(48)
            ])], ignore_index=True)
            if "COUNT(*) AS cnt" in sql:
                return rows.groupby(["season_year", "rider", "status"], dropna=False).size().reset_index(name="cnt")
            return rows

        self.read_sql.side_effect = many_rows
        app = self.start_app()
        app.session_state["selected_view_nav_season"] = "viz_reliability"
        app.selectbox(key="nav_group").set_value("nav_season").run()
        app.selectbox(key="rel_year_source_group").set_value("Shared Name").run()
        app.selectbox(key="rel_year_source_year").set_value(2026).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.dataframe[0].value), 50)
        self.assertEqual(len(app.selectbox(key="rel_year_source_destination").options), 50)
        app.number_input(key="rel_year_source_destination_page").set_value(2).run()
        self.assertEqual(len(app.dataframe[0].value), 4)
        record = ("year-047", "identity-b")
        app.selectbox(key="rel_year_source_destination").set_value(record).run()
        app.button(key="rel_year_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["identity-b"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.number_input(key="rel_year_source_destination_page").value, 2)
        self.assertEqual(app.selectbox(key="rel_year_source_destination").value, record)
        self.assertEqual(len(app.dataframe[0].value), 4)

    def test_reliability_contributors_keep_cancelled_nulls_name_groups_and_return(self):
        self.read_sql.side_effect = sample_reliability_query
        app = self.start_app()
        app.session_state["selected_view_nav_season"] = "viz_reliability"
        app.selectbox(key="nav_group").set_value("nav_season").run()
        app.selectbox(key="rel_source_group").set_value("Shared Name").run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.dataframe[0].value), 7)
        self.assertEqual(app.dataframe[0].value["category"].unique().tolist(), ["MotoGP"])
        self.assertTrue(app.dataframe[0].value["points"].isna().all())
        self.assertTrue(any("contains 2 recorded rider identities" in caption.value for caption in app.caption))
        self.assertTrue(any("1/7 (14.3%)" in caption.value and "4" in caption.value for caption in app.caption))
        app.selectbox(key="rel_source_destination").set_value(("rel-0", "identity-a")).run()
        self.assertTrue(app.button(key="rel_source_destination_open").disabled)
        app.selectbox(key="rel_source_outcome").set_value("DNF").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["session_id"].tolist(), ["por-race"])
        app.selectbox(key="rel_source_destination").set_value(("por-race", "identity-b")).run()
        app.button(key="rel_source_destination_open").click().run()
        self.assertFalse(app.exception)
        self.assertFalse(app.error)
        self.assertEqual(app.dataframe[0].value["rider_id"].tolist(), ["identity-b"])
        app.button(key="return_to_report").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="view_nav_season").value, "viz_reliability")
        self.assertEqual(app.selectbox(key="rel_source_group").value, "Shared Name")
        self.assertEqual(app.selectbox(key="rel_source_outcome").value, "DNF")
        self.assertEqual(app.selectbox(key="rel_source_destination").value, ("por-race", "identity-b"))

    def test_reliability_bar_and_keyboard_select_exact_outcomes_and_reject_drift(self):
        mismatch = False

        def source_query(sql, conn=None, params=None):
            rows = sample_reliability_query(sql, conn, params)
            if mismatch and "cl.source_kind" in sql:
                rows.loc[rows["status"].eq("OUTSTND"), "status"] = "NOTSTARTED"
            return rows

        self.read_sql.side_effect = source_query
        native_plotly = st.plotly_chart
        rendered_groups = []

        def selected_chart(figure, **kwargs):
            result = native_plotly(figure, **kwargs)
            if kwargs.get("key", "").startswith("reliability_outcomes_"):
                rendered_groups.extend(row[0] for trace in figure.data for row in trace.customdata)
                return {"selection": {"points": [{"customdata": ["DNF:Shared Name"]}]}}
            return result

        with patch("streamlit.plotly_chart", side_effect=selected_chart):
            app = self.start_app()
            app.session_state["selected_view_nav_season"] = "viz_reliability"
            app.selectbox(key="nav_group").set_value("nav_season").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="rel_source_group").value, "Shared Name")
            self.assertEqual(app.selectbox(key="rel_source_outcome").value, "DNF")
            self.assertEqual(app.dataframe[0].value["session_id"].tolist(), ["por-race"])
            self.assertIn("DNF:Shared Name", rendered_groups)
            self.assertFalse(any("Other Only" in group for group in rendered_groups))
            app.selectbox(key="rel_source_group").set_value("Other Only").run()
            app.selectbox(key="rel_source_outcome").set_value("Other").run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.dataframe[0].value), 3)
            self.assertTrue(any("0/3 (0.0%)" in caption.value for caption in app.caption))
            app.selectbox(key="rel_source_group").set_value("Shared Name").run()
            self.assertEqual(len(app.dataframe[0].value), 3)
            mismatch = True
            app.run()
            self.assertFalse(app.exception)
            self.assertTrue(any("do not match" in error.value for error in app.error))
            self.assertTrue(app.get("plotly_chart"))
            self.assertFalse(any(button.key == "rel_source_destination_open" for button in app.button))

    def test_views_restore_their_own_filters_without_inheriting_category(self):
        app = self.start_race_analysis()
        app.selectbox(key="sb_category").set_value("lightweight").run()
        app.selectbox(key="sb_gp").set_value("qat").run()
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        app.multiselect(key="profile_categories").set_value(["Moto2"]).run()
        app.selectbox(key="nav_group").set_value("nav_season").run()
        self.assertEqual(app.selectbox(key="sb_category").value, "premier")
        app.selectbox(key="sb_category").set_value("intermediate").run()
        app.selectbox(key="nav_group").set_value("nav_race").run()
        self.assertEqual(app.selectbox(key="sb_category").value, "lightweight")
        self.assertEqual(app.selectbox(key="sb_gp").value, "qat")
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        self.assertEqual(app.multiselect(key="profile_categories").value, ["Moto2"])
        app.selectbox(key="language").select("🇮🇹 Italiano").run()
        self.assertEqual(app.multiselect(key="profile_categories").value, ["Moto2"])

    def test_race_category_choices_are_bound_to_the_selected_event(self):
        def available_categories(sql, conn=None, params=None):
            if "SELECT DISTINCT category FROM sessions WHERE event_id" in sql:
                return pd.DataFrame({"category": ["Moto2"] if params == ["qat"] else ["MotoGP", "Moto3"]})
            return sample_query(sql, conn, params)
        self.read_sql.side_effect = available_categories
        app = self.start_race_analysis()
        self.assertEqual(app.selectbox(key="sb_category").options, ["MotoGP / 500cc", "Moto3 / 125cc"])
        app.selectbox(key="sb_gp").set_value("qat").run()
        self.assertEqual(app.selectbox(key="sb_category").value, "intermediate")
        self.assertEqual(app.selectbox(key="sb_gp").value, "qat")
        self.assertEqual(app.selectbox(key="sb_category").options, ["Moto2 / 250cc"])

    def test_coverage_can_compare_classes_without_pooling_the_detailed_views(self):
        app = self.start_app()
        app.radio(key="home_view").set_value("home_coverage").run()
        app.multiselect(key="scope_categories").set_value(["premier", "intermediate"]).run()
        self.assertFalse(app.exception)
        comparison = app.dataframe[0].value
        self.assertEqual(set(comparison["Category"]), {"MotoGP", "Moto2"})
        app.selectbox(key="sb_category").set_value("intermediate").run()
        self.assertEqual(app.multiselect(key="scope_categories").value, ["premier", "intermediate"])
        app.radio(key="home_view").set_value("home_championship").run()
        self.assertEqual(app.selectbox(key="sb_category").value, "premier")

    def test_comparison_tables_use_season_classes_instead_of_lineage_labels(self):
        years = [2001, 2002, 2009, 2010, 2011, 2012]

        def coverage_query(sql, conn=None, params=None):
            if "COUNT(DISTINCT CASE WHEN s.session_type" in sql:
                return pd.DataFrame({"Year": years, "Sessions": [1] * 6, "Races": [1] * 6})
            if "SELECT country_name AS Country" in sql:
                return pd.DataFrame({"Country": ["Sample Country"] * 6, "Year": years, "Races": [1] * 6})
            return sample_query(sql, conn, params)

        self.read_sql.side_effect = coverage_query
        app = self.start_app()
        app.radio(key="home_view").set_value("home_coverage").run()
        app.multiselect(key="scope_categories").set_value(["premier", "intermediate", "lightweight"]).run()
        expected = {
            2001: {"500cc", "250cc", "125cc"}, 2002: {"MotoGP", "250cc", "125cc"},
            2009: {"MotoGP", "250cc", "125cc"}, 2010: {"MotoGP", "Moto2", "125cc"},
            2011: {"MotoGP", "Moto2", "125cc"}, 2012: {"MotoGP", "Moto2", "Moto3"},
        }
        for language, label in [("en", "🇬🇧 English"), ("es", "🇪🇸 Español"), ("it", "🇮🇹 Italiano")]:
            app.selectbox(key="language").select(label).run()
            self.assertFalse(app.exception)
            column = get_translator(language)("category")
            comparison = app.dataframe[0].value
            for year, categories in expected.items():
                self.assertEqual(set(comparison.loc[
                    comparison[get_translator(language)("year")].eq(str(year)), column]), categories)
            country = next(table.value for table in app.dataframe if "Country" in table.value)
            self.assertEqual(dict(zip(country[column], country["Races"])), {"MotoGP": 5, "500cc": 1})
            coverage = next(table.value for table in app.dataframe if "Sector Coverage %" in table.value)
            self.assertEqual(set(coverage[column]), {"MotoGP"})
            self.assertTrue(all("/" not in value for table in app.dataframe if column in table.value
                                for value in table.value[column]))

    def test_circuit_winner_table_exposes_actual_class_and_preserves_detail_scope(self):
        def circuit_query(sql, conn=None, params=None):
            if "SELECT e.circuit_name, e.short_name" in sql:
                self.assertIn("s.category", sql)
                if category_sql("intermediate") in sql:
                    classes = [(2009, "250cc"), (2010, " Moto2™ ")]
                else:
                    classes = [(2001, "500cc"), (2002, "MotoGP™")]
                return pd.DataFrame([dict(
                    circuit_name="Jerez", short_name="SPA", circuit_place="Jerez", country_name="Spain",
                    season_year=year, category=category, rider=f"Winner {year}", constructor="Bike",
                    team_name="Team", position=1, points=25, best_lap_time=None, top_speed=None,
                    event_id=params[0], session_id=f"{year}-race", rider_id=f"winner-{year}",
                    session_label="Race", session_type="RAC", session_status="FINISHED", source_kind="official-api",
                ) for year, category in classes])
            return sample_query(sql, conn, params)

        self.read_sql.side_effect = circuit_query
        app = self.start_app()
        app.selectbox(key="nav_group").set_value("nav_history").run()
        app.multiselect(key="scope_categories").set_value(["premier", "intermediate"]).run()
        for family, expected in [("premier", {2001: "500cc", 2002: "MotoGP"}),
                                 ("intermediate", {2009: "250cc", 2010: "Moto2"})]:
            app.selectbox(key="sb_category").set_value(family).run()
            for language, label in [("en", "🇬🇧 English"), ("es", "🇪🇸 Español"), ("it", "🇮🇹 Italiano")]:
                app.selectbox(key="language").select(label).run()
                self.assertFalse(app.exception)
                column = get_translator(language)("category")
                winners = next(table.value for table in app.dataframe if "Winner" in table.value)
                self.assertEqual(dict(zip(displayed_years(winners["Year"]), winners[column])), expected)
                self.assertEqual(winners["Winner"].tolist(), [f"Winner {year}" for year in expected])
                self.assertEqual(next(metric.value for metric in app.metric
                                      if metric.label == get_translator(language)("races_in_db")), "2")

    def test_official_tables_in_comparison_views_preserve_source_class_labels(self):
        from category_scope import canonical_category

        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        render = next(node for node in tree.body
                      if isinstance(node, ast.FunctionDef) and node.name == "show_official_standings")
        for language in ("en", "es", "it"):
            translator = get_translator(language)
            display = Mock()
            namespace = {"st": display, "t": translator, "canonical_category": canonical_category,
                         "comparison_categories": ["premier", "intermediate"],
                         "season_activity_status": lambda year: "unknown",
                         "final_points_need_verification": lambda rows: False}
            if "st" in namespace:
                namespace.setdefault("render_dataframe", namespace["st"].dataframe)
            exec(compile(ast.Module(body=[render], type_ignores=[]), str(DASHBOARD), "exec"), namespace)
            for year, source, expected in [(2001, "500cc", "500cc"), (2002, " MotoGP™ ", "MotoGP"),
                                           (2009, "250cc", "250cc"), (2010, "Moto2", "Moto2")]:
                with self.subTest(language=language, year=year):
                    standings = pd.DataFrame([dict(
                        position=1, rider="Winner", points=90, constructor="Bike",
                        category=source, is_final=True, source_url=None,
                    )])
                    namespace["show_official_standings"](standings, year, lifecycle_status="unknown")
                    table = display.dataframe.call_args.args[0]
                    self.assertEqual(table[translator("category")].tolist(), [expected])
                    self.assertEqual(table[translator("points")].tolist(), [90])
                    self.assertEqual(standings["category"].tolist(), [source])

    def test_cross_year_tables_label_seasons_and_split_career_class_totals(self):
        chart = "cross_top_riders"

        def history_query(sql, conn=None, params=None):
            if "SELECT cs.position" in sql:
                if chart == "cross_bump_chart":
                    return pd.DataFrame()
                return pd.DataFrame([dict(
                    position=rank, rider=f"Rider {rank}", points=200 - rank * 25,
                    constructor="Bike", is_final=True, source_url=None,
                ) for rank in (1, 2, 3)])
            if "COUNT(*) AS poles" in sql:
                return pd.DataFrame([dict(season_year=2013, rider="Rider 1", constructor="Bike", poles=2)])
            if "AS Team" in sql:
                return pd.DataFrame([dict(season_year=year, Team="Team", total_pts=100, wins=2,
                                         podiums=3, riders=2) for year in (2001, 2002)])
            if "c.position, c.gap_first" in sql:
                return pd.DataFrame([dict(season_year=year, short_name="SPA", rider=f"Rider {rank}",
                                         position=rank, gap_first="" if rank == 1 else f"+{rank}.000")
                                     for year in (2001, 2002) for rank in range(1, 6)])
            if "SELECT e.season_year, r.full_name AS rider" in sql:
                return pd.DataFrame([dict(
                    season_year=year, rider=f"Rider {rank}", pts=200 - rank * 25,
                    race_pts=200 - rank * 25, total_pts=200 - rank * 25,
                    races=10, sprints=0, wins=4 - rank, podiums=8 - rank,
                ) for year in (2001, 2002) for rank in (1, 2, 3)])
            return sample_query(sql, conn, params)

        self.read_sql.side_effect = history_query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.selectbox(key="nav_group").set_value("nav_history")
        native_selectbox = st.selectbox
        translator = get_translator("en")

        def choose_chart(label, *args, **kwargs):
            return translator(chart) if label == translator("chart_label") else native_selectbox(label, *args, **kwargs)

        cases = [
            ("cross_top_riders", "Wins", {"500cc", "MotoGP"}),
            ("cross_team_evolution", "Wins", {"500cc", "MotoGP"}),
            ("cross_pole_stats", "Poles", {"MotoGP"}),
            ("cross_race_competitiveness", "Different Winners", {"500cc", "MotoGP"}),
            ("cross_championship_concentration", "Champion", {"500cc", "MotoGP"}),
            ("cross_season_dominance", "Margin", {"500cc", "MotoGP"}),
            ("cross_bump_chart", "Pos", {"MotoGP"}),
        ]
        with patch("streamlit.selectbox", side_effect=choose_chart):
            app.run()
            app.multiselect(key="scope_categories").set_value(["premier", "intermediate"]).run()
            for chart, identifying_column, expected in cases:
                with self.subTest(chart=chart):
                    st.cache_data.clear()
                    app.run()
                    self.assertFalse(app.exception)
                    table = next(table.value for table in app.dataframe if identifying_column in table.value)
                    self.assertEqual(set(table["Category"]), expected)
                    if chart == "cross_top_riders":
                        first = table[table["Rider"].eq("Rider 1")]
                        self.assertEqual(first["Wins"].tolist(), [3, 3])
                        self.assertEqual(first["Seasons"].tolist(), [1, 1])
                    if chart == "cross_team_evolution":
                        self.assertEqual(table["Wins"].tolist(), [2, 2])
                        self.assertEqual(table["Points"].tolist(), [100, 100])

    def test_circuit_details_match_names_not_reused_grand_prix_codes(self):
        record = {"id": "jerez", "name": "Circuito de Jerez - Ángel Nieto"}
        with patch("circuit_catalog.catalog", return_value={
            normalized_name(record["name"]): record,
            normalized_name("Circuito de Jerez"): record,
        }):
            self.assertEqual(circuit_details("CIRCUITO DE JEREZ – ANGEL NIETO"), record)
            self.assertEqual(circuit_key("Circuito de Jerez", "Jerez"), "jerez")
            self.assertIsNone(circuit_details("SPA"))
            self.assertNotEqual(circuit_key("Montjuïc", "Barcelona"), "jerez")
            self.assertNotEqual(circuit_key("Sample Circuit", "City A"),
                                circuit_key("Sample Circuit", "City B"))

    def test_circuit_diagram_preserves_proportions_and_rejects_invalid_geometry(self):
        x, y = projected_outline([[0, 60], [1, 60], [1, 60], [0, 60]])
        self.assertAlmostEqual(x[1], 0.5)
        self.assertEqual(y, [0, 0, 0, 0])
        for outline in [[], [[0, 0]], [[0, 0], [1, 0], [0, 1]],
                        [[0, 0], [181, 0], [0, 1], [0, 0]],
                        [[0, 0], [float("nan"), 0], [0, 1], [0, 0]]]:
            with self.assertRaises(ValueError):
                projected_outline(outline)

    def test_bundled_outlines_are_closed_and_match_the_modern_track_length(self):
        records = json.loads(DASHBOARD.with_name("circuit_catalog.json").read_text(encoding="utf-8"))["circuits"]
        for record in records:
            with self.subTest(circuit=record["id"]):
                outline = record["outline"]
                projected_outline(outline)
                self.assertTrue(record["outline_way_ids"])
                metres = 0
                for (lon1, lat1), (lon2, lat2) in zip(outline, outline[1:]):
                    a = math.sin(math.radians(lat2 - lat1) / 2) ** 2
                    a += (math.cos(math.radians(lat1)) * math.cos(math.radians(lat2))
                          * math.sin(math.radians(lon2 - lon1) / 2) ** 2)
                    metres += 2 * 6371008.8 * math.asin(math.sqrt(min(1, a)))
                self.assertLess(abs(metres / (record["length_km"] * 1000) - 1), 0.03)

    def test_event_completion_caption_matches_exact_event_and_language(self):
        valencia = "723031d1-27bd-4467-b59c-4cb8f7e081ab"

        def event_query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT event_id, short_name" in sql:
                rows.loc[rows["event_id"].eq("val"), "event_id"] = valencia
            return rows

        self.read_sql.side_effect = event_query
        app = self.start_app()
        app.selectbox(key="nav_group").set_value("nav_race").run()
        app.selectbox(key="sb_gp").set_value(valencia).run()
        for language, label in [("en", "🇬🇧 English"), ("es", "🇪🇸 Español"), ("it", "🇮🇹 Italiano")]:
            app.selectbox(key="language").select(label).run()
            self.assertFalse(app.exception)
            caption = get_translator(language)("event_operator_complete")
            self.assertEqual([item.value for item in app.caption].count(caption), 1)
        app.selectbox(key="sb_gp").set_value("por").run()
        self.assertFalse(app.exception)
        self.assertNotIn(caption, [item.value for item in app.caption])

    def test_race_pages_show_matching_outline_with_credits_and_no_cross_event_leak(self):
        def race_query(sql, conn=None, params=None):
            rows = sample_query(sql, conn, params)
            if "SELECT event_id, short_name" in sql:
                rows.loc[rows["event_id"].eq("por"), "circuit_name"] = "Circuito de Jerez - Ángel Nieto"
                rows.loc[rows["event_id"].eq("qat"), "circuit_name"] = "Le Mans"
            return rows

        self.read_sql.side_effect = race_query
        app = self.start_app()
        app.selectbox(key="nav_group").set_value("nav_race").run()
        app.selectbox(key="sb_gp").set_value("por").run()
        for language, label in [("en", "🇬🇧 English"), ("es", "🇪🇸 Español"), ("it", "🇮🇹 Italiano")]:
            app.selectbox(key="language").select(label).run()
            self.assertFalse(app.exception)
            translator = get_translator(language)
            diagrams = [json.loads(chart.proto.spec) for chart in app.get("plotly_chart")
                        if json.loads(chart.proto.spec)["layout"].get("title", {}).get("text")
                        == translator("circuit_diagram")]
            self.assertEqual(len(diagrams), 1)
            self.assertEqual(diagrams[0]["layout"]["yaxis"]["scaleanchor"], "x")
            expected_x, expected_y = projected_outline(circuit_details("Circuito de Jerez - Ángel Nieto")["outline"])
            self.assertEqual(diagrams[0]["data"][0]["x"], list(expected_x))
            self.assertEqual(diagrams[0]["data"][0]["y"], list(expected_y))
            captions = " ".join(caption.value for caption in app.caption)
            self.assertIn(translator("circuit_layout_help"), captions)
            self.assertIn("OpenStreetMap contributors", captions)
            self.assertIn(circuit_details("Circuito de Jerez - Ángel Nieto")["outline_license_url"], captions)
        app.radio(key="view_nav_race").set_value("viz_laptimes").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="sb_gp").value, "por")
        app.radio(key="view_nav_race").set_value("viz_speed").run()
        app.selectbox(key="sb_gp").set_value("por").run()
        app.selectbox(key="sb_sess").set_value("All").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="sb_sess").value, "All")
        self.assertEqual(sum(json.loads(chart.proto.spec)["layout"].get("title", {}).get("text")
                             == get_translator("it")("circuit_diagram") for chart in app.get("plotly_chart")), 1)
        app.selectbox(key="sb_gp").set_value(None).run()
        self.assertFalse(app.exception)
        self.assertFalse(any(json.loads(chart.proto.spec)["layout"].get("title", {}).get("text")
                             == get_translator("it")("circuit_diagram") for chart in app.get("plotly_chart")))
        app.radio(key="view_nav_race").set_value("viz_laptimes").run()
        app.selectbox(key="sb_gp").set_value("qat").run()
        diagram = json.loads(app.get("plotly_chart")[0].proto.spec)
        self.assertEqual(diagram["data"][0]["x"], list(projected_outline(circuit_details("Le Mans")["outline"])[0]))
        app.selectbox(key="sb_gp").set_value("val").run()
        self.assertFalse(app.exception)
        self.assertNotIn(get_translator("it")("circuit_diagram_unavailable"), [info.value for info in app.info])
        self.assertNotIn(get_translator("it")("circuit_layout_help"), [caption.value for caption in app.caption])
        self.assertFalse(any(json.loads(chart.proto.spec)["layout"].get("title", {}).get("text")
                             == get_translator("it")("circuit_diagram") for chart in app.get("plotly_chart")))

    def test_circuit_pace_pages_show_outlines_for_selected_circuits(self):
        def pace_query(sql, conn=None, params=None):
            if "s.session_id, r.full_name AS rider, c.best_lap_time, l.lap_time" in sql:
                return pd.DataFrame([dict(
                    season_year=2026, date_end="2026-11-22", circuit_name=name, circuit_place=name,
                    session_id=str(index), rider="Winner", best_lap_time="1:40.000", lap_time=None,
                ) for index, name in enumerate(["Le Mans", "TT Circuit Assen"])])
            return sample_query(sql, conn, params)

        self.read_sql.side_effect = pace_query
        app = self.start_app()
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.selectbox(key="nav_group").set_value("nav_history")
        native_selectbox = st.selectbox
        translator = get_translator("en")
        with patch("streamlit.selectbox", side_effect=lambda label, *args, **kwargs:
                   translator("cross_circuit_pace") if label == translator("chart_label")
                   else native_selectbox(label, *args, **kwargs)):
            app.run()
            self.assertFalse(app.exception)
            diagrams = [chart for chart in app.get("plotly_chart")
                        if json.loads(chart.proto.spec)["layout"].get("title", {}).get("text")
                        == translator("circuit_diagram")]
            self.assertEqual(len(diagrams), 2)
            app.multiselect(key="pc").set_value(["assen"]).run()
            self.assertFalse(app.exception)
            diagrams = [json.loads(chart.proto.spec) for chart in app.get("plotly_chart")
                        if json.loads(chart.proto.spec)["layout"].get("title", {}).get("text")
                        == translator("circuit_diagram")]
            self.assertEqual(len(diagrams), 1)
            self.assertEqual(diagrams[0]["data"][0]["x"],
                             list(projected_outline(circuit_details("TT Circuit Assen")["outline"])[0]))
            with patch("circuit_catalog.catalog", return_value={}):
                app.run()
                self.assertFalse(app.exception)
                self.assertFalse(app.expander)
                self.assertFalse(any(json.loads(chart.proto.spec)["layout"].get("title", {}).get("text")
                                     == translator("circuit_diagram") for chart in app.get("plotly_chart")))
                self.assertNotIn(translator("circuit_diagram_unavailable"), [info.value for info in app.info])

    def test_circuit_page_shows_sourced_facts_and_independent_fallbacks(self):
        record = dict(
            id="jerez", name="Circuito de Jerez - Ángel Nieto", aliases=[],
            length_km=4.423, turns=13, facts_source="https://example.com/facts",
            outline=[[0, 0], [1, 0], [0, 1], [0, 0]],
            outline_source="https://example.com/geometry", outline_license="ODbL",
            outline_license_url="https://opendatacommons.org/licenses/odbl/1-0/",
            attendance_record=dict(count=100000, year=2025, scope="weekend",
                                   source="https://example.com/attendance"),
        )
        with patch("circuit_catalog.catalog", return_value={normalized_name(record["name"]): record}):
            app = self.start_app()
            app.selectbox(key="nav_group").set_value("nav_history").run()
            self.assertFalse(app.exception)
            self.assertEqual(app.selectbox(key="circuit_selection").value, "jerez")
            self.assertEqual([metric.value for metric in app.metric[:3]], ["4.423 km", "13", "100,000"])
            diagram = json.loads(app.get("plotly_chart")[0].proto.spec)
            self.assertEqual(diagram["layout"]["title"]["text"], "Circuit layout")
            self.assertEqual(diagram["layout"]["yaxis"]["scaleanchor"], "x")
            self.assertEqual(diagram["data"][0]["line"]["width"], 6)
            self.assertIn("2025 · GP weekend", " ".join(caption.value for caption in app.caption))
            for label, language in [("🇬🇧 English", "en"), ("🇪🇸 Español", "es"), ("🇮🇹 Italiano", "it")]:
                app.selectbox(key="language").select(label).run()
                self.assertFalse(app.exception)
                self.assertIn(get_translator(language)("circuit_layout_help"),
                              [caption.value for caption in app.caption])
            app.multiselect(key="scope_categories").set_value(["50cc"]).run()
            self.assertEqual(app.metric[0].value, "4.423 km")
            self.assertEqual(len(app.selectbox(key="circuit_selection").options), 2)
            circuit_sql = [call for call in self.read_sql.call_args_list
                           if "e.event_id IN" in call.args[0]]
            self.assertTrue(circuit_sql)
            for call in circuit_sql:
                self.assertNotIn("e.short_name = ?", call.args[0])
                self.assertEqual(call.kwargs["params"], ["jerez"])
            unknown = circuit_key("Montjuïc", "Barcelona")
            app.selectbox(key="circuit_selection").set_value(unknown).run()
            self.assertFalse(app.exception)
            self.assertNotIn(get_translator("it")("circuit_facts_unavailable"), [item.value for item in app.info])
            self.assertNotIn(get_translator("it")("circuit_diagram_unavailable"), [item.value for item in app.info])
            self.assertNotIn(get_translator("it")("circuit_layout_help"), [item.value for item in app.caption])
            app.selectbox(key="circuit_selection").set_value("jerez").run()
            record.pop("attendance_record")
            record.pop("outline")
            app.run()
            self.assertFalse(app.exception)
            self.assertNotIn(get_translator("it")("circuit_record_attendance"), [item.label for item in app.metric])
            self.assertNotIn(get_translator("it")("circuit_attendance_unavailable"), [item.value for item in app.caption])
            self.assertNotIn(get_translator("it")("circuit_diagram_unavailable"), [item.value for item in app.info])

    def test_coverage_explanations_follow_their_charts_in_each_language(self):
        app = self.start_app()
        app.radio(key="home_view").set_value("home_coverage").run()
        for label, language in [
            ("🇬🇧 English", "en"), ("🇪🇸 Español", "es"), ("🇮🇹 Italiano", "it")
        ]:
            with self.subTest(language=language):
                app.selectbox(key="language").select(label).run()
                self.assertFalse(app.exception)
                columns = app.get("column")
                translator = get_translator(language)
                self.assertIn(
                    translator("data_quality_caption"), [caption.value for caption in app.caption]
                )
                explanation = translator("session_types_explainer")
                self.assertNotEqual(explanation, "session_types_explainer")
                matching = [
                    column for column in columns
                    if any(markdown.value == explanation for markdown in column.markdown)
                ]
                self.assertEqual(len(matching), 1)
                elements = list(matching[0])
                chart_index = next(i for i, element in enumerate(elements) if element.type == "plotly_chart")
                self.assertEqual(elements[chart_index + 1].value, explanation)
                for key in ["races_coverage_explanation", "laps_coverage_explanation"]:
                    explanation = translator(key)
                    matching = [
                        column for column in columns
                        if any(caption.value == explanation for caption in column.caption)
                    ]
                    self.assertEqual(len(matching), 1)
                    elements = list(matching[0])
                    chart_index = next(i for i, element in enumerate(elements) if element.type == "plotly_chart")
                    caption_index = next(
                        i for i, element in enumerate(elements)
                        if element.type == "caption" and element.value == explanation
                    )
                    self.assertEqual(caption_index, chart_index + 1)

    def test_championship_shortcut_opens_the_current_season(self):
        app = self.start_app()
        app.button(key="home_open_championship").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="nav_group").value, "nav_season")
        self.assertEqual(app.radio(key="view_nav_season").value, "viz_championship")
        self.assertEqual(app.selectbox(key="sb_year").value, 2026)
        self.assertEqual(app.dataframe[0].value["Points"].tolist(), [66, 61, 46, 11])

    def test_charts_and_cards_defer_appearance_to_the_browser(self):
        app = self.start_app()
        for view in ["home_championship", "home_coverage"]:
            app.radio(key="home_view").set_value(view).run()
            self.assertFalse(app.exception)
            for chart in app.get("plotly_chart"):
                self.assertEqual(chart.proto.theme, "streamlit")
                layout = json.loads(chart.proto.spec)["layout"]
                self.assertNotIn("paper_bgcolor", layout)
                self.assertNotIn("plot_bgcolor", layout)
                self.assertNotIn("color", layout.get("font", {}))
                template = layout["template"]["layout"]
                self.assertNotEqual(template.get("paper_bgcolor"), "#ffffff")
                self.assertNotEqual(template.get("font", {}).get("color"), "#172033")
        styles = "\n".join(markdown.value for markdown in app.markdown)
        self.assertIn("background: color-mix(in srgb, currentColor 5%, transparent)", styles)
        for label, language in [
            ("🇬🇧 English", "en"), ("🇪🇸 Español", "es"), ("🇮🇹 Italiano", "it")
        ]:
            app.selectbox(key="language").select(label).run()
            self.assertIn(
                get_translator(language)("appearance_help"),
                [caption.value for caption in app.sidebar.caption],
            )

    def test_historical_championship_uses_official_order_and_fractional_points(self):
        def historical_query(sql, conn=None, params=None):
            if "SELECT DISTINCT season_year" in sql:
                return pd.DataFrame({"season_year": [2026, 1989]})
            if "FROM championship_standings" in sql:
                return pd.DataFrame({
                    "position": [1, 2, 3], "rider": ["Lawson", "Rainey", "Sarron"],
                    "points": [228, 210.5, 165.5], "constructor": ["Honda", "Yamaha", "Yamaha"],
                    "is_final": [True] * 3, "source_url": [None] * 3,
                })
            if params == [1989] and "SUM(cl.points)" in sql:
                raise AssertionError("Historical standings must not be reconstructed from race points")
            return sample_query(sql, conn, params)
        self.read_sql.side_effect = historical_query
        app = self.start_app()
        app.button(key="home_open_championship").click().run()
        app.selectbox(key="sb_year").set_value(1989).run()
        self.assertFalse(app.exception)
        standings = app.dataframe[0].value
        self.assertEqual(standings["Points"].tolist(), [228, 210.5, 165.5])
        self.assertEqual(standings["Position"].tolist(), [1, 2, 3])
        self.assertFalse(app.get("plotly_chart"))
        self.assertIn("counting rules", " ".join(c.value for c in app.caption))

    def test_1970_350cc_anomalous_official_points_remain_raw_without_analytic_warnings(self):
        supplied = pd.DataFrame({
            "position": [1, 2, 3], "rider": ["Ago", "Carruthers", "Pasolini"],
            "points": [9, 28, 46], "constructor": ["MV Agusta", "Yamaha", "Benelli"],
            "is_final": [True] * 3, "source_url": [None] * 3,
        })

        def anomaly_query(sql, conn=None, params=None):
            if "SELECT DISTINCT season_year" in sql:
                return pd.DataFrame({"season_year": [1970]})
            if "SELECT cs.position" in sql and category_sql("350cc", "cs.category") in sql:
                return supplied.copy()
            if "SUM(cl.points)" in sql:
                raise AssertionError("Never reconstruct the anomalous official final")
            return sample_query(sql, conn, params)

        self.read_sql.side_effect = anomaly_query
        app = self.start_app()
        app.selectbox(key="sb_category").set_value("350cc").run()
        for label, language in [
            ("🇬🇧 English", "en"), ("🇪🇸 Español", "es"), ("🇮🇹 Italiano", "it")
        ]:
            with self.subTest(language=language):
                app.selectbox(key="language").select(label).run()
                translator = get_translator(language)
                self.assertFalse(app.exception)
                self.assertFalse(app.warning)
                table = app.dataframe[0].value
                self.assertEqual(table[translator("position")].tolist(), [1, 2, 3])
                self.assertEqual(table[translator("rider")].tolist(), ["Ago", "Carruthers", "Pasolini"])
                self.assertEqual(table[translator("points")].tolist(), [9, 28, 46])
                self.assertNotIn(translator("home_gap_to_leader"), table.columns)
                self.assertNotIn(translator("official_standings_method"), [c.value for c in app.caption])
                self.assertFalse(app.metric)
                self.assertFalse(app.get("plotly_chart"))
        app.selectbox(key="nav_group").set_value("nav_season").run()
        app.selectbox(key="sb_category").set_value("350cc").run()
        self.assertFalse(app.exception)
        self.assertFalse(app.warning)
        self.assertFalse(app.get("plotly_chart"))
        self.assertEqual(supplied["points"].tolist(), [9, 28, 46])

    def test_1970_350cc_uses_sourced_corrections_without_mutating_official_data(self):
        from season_lifecycle import standings_digest

        supplied = pd.DataFrame({
            "position": [1, 2, 3], "rider": ["Agostini", "Carruthers", "Pasolini"],
            "rider_id": ["ea0101ee-6b38-4d39-a466-fa83d2e1b36f",
                         "b3668951-07a4-43f1-962a-8c4fde9dfe7a", "pasolini"],
            "points": [9, 28, 46], "constructor": ["Bike"] * 3,
            "is_final": [True] * 3, "source_url": [None] * 3,
        })
        supplied["category"] = "350cc"
        supplied["constructor_id"] = None
        supplied["constructor_name"] = supplied["constructor"]
        supplied["source_url"] = "https://resources.motogp.com/1970/350cc/standings"
        supplied["source_json"] = [json.dumps({"position": position, "points": points})
                                  for position, points in zip(supplied["position"], supplied["points"])]
        fields = ["rider_id", "position", "points", "constructor_id", "constructor_name",
                  "source_url", "source_json"]
        digest = standings_digest(list(supplied[fields].itertuples(index=False, name=None)))

        def historical_query(sql, conn=None, params=None):
            if "SELECT DISTINCT season_year" in sql:
                return pd.DataFrame({"season_year": [1970]})
            if "SELECT cs.position" in sql and category_sql("350cc", "cs.category") in sql:
                return supplied.copy()
            return sample_query(sql, conn, params)

        self.read_sql.side_effect = historical_query
        with patch("season_lifecycle.read_season_status", return_value={
            "status": "official_final", "evidence": {"standings_sha256": digest},
        }) as reader:
            app = self.start_app()
            app.selectbox(key="sb_category").set_value("350cc").run()
            self.assertEqual(reader.call_args.args[1:], (1970, "350cc"))
        self.assertFalse(app.exception)
        self.assertIn("Official final standings", [h.value for h in app.subheader])
        self.assertEqual(app.dataframe[0].value["Points"].tolist(), [90, 58, 46])
        self.assertIn("best six", " ".join(c.value for c in app.caption))
        self.assertIn("wikipedia.org", " ".join(c.value for c in app.caption))
        self.assertNotIn(get_translator("en")("historical_standings_method"), [c.value for c in app.caption])
        self.assertEqual(supplied["points"].tolist(), [9, 28, 46])
        self.assertFalse(app.get("plotly_chart"))

    def test_flagged_finals_suppress_modern_gaps_progression_and_title_margins(self):
        def anomaly_query(sql, conn=None, params=None):
            if "SELECT cs.position" in sql and category_sql("350cc", "cs.category") in sql:
                return pd.DataFrame({
                    "position": [1, 2, 3], "rider": ["Ago", "Carruthers", "Pasolini"],
                    "points": [9, 28, 46], "constructor": ["Bike"] * 3,
                    "is_final": [True] * 3, "source_url": [None] * 3,
                })
            if "SUM(cl.points)" in sql and category_sql("350cc") in sql:
                raise AssertionError("Flagged finals must not produce progression")
            if "SUM(c.points) AS pts" in sql:
                return pd.DataFrame({
                    "season_year": [2026] * 3, "rider": ["Ago", "Carruthers", "Pasolini"],
                    "pts": [9, 28, 46], "races": [3] * 3, "sprints": [0] * 3,
                    "wins": [2, 1, 0], "podiums": [3] * 3,
                })
            return sample_query(sql, conn, params)

        self.read_sql.side_effect = anomaly_query
        app = self.start_app()
        app.selectbox(key="sb_category").set_value("350cc").run()
        self.assertFalse(app.exception)
        self.assertFalse(app.warning)
        self.assertFalse(app.metric)
        self.assertFalse(app.get("plotly_chart"))
        app.selectbox(key="nav_group").set_value("nav_season").run()
        app.selectbox(key="sb_category").set_value("350cc").run()
        self.assertFalse(app.exception)
        self.assertFalse(app.get("plotly_chart"))
        app.session_state["selected_view_nav_history"] = "viz_crossyear"
        app.selectbox(key="nav_group").set_value("nav_history")
        translator = get_translator("en")
        for chart, selections in [
            ("cross_bump_chart", [translator("cross_bump_chart"), 2026]),
            ("cross_championship_concentration", [translator("cross_championship_concentration")]),
            ("cross_season_dominance", [translator("cross_season_dominance")]),
        ]:
            with self.subTest(chart=chart):
                if chart == "cross_bump_chart":
                    with patch("streamlit.selectbox", side_effect=selections):
                        app.run()
                    app.multiselect(key="scope_categories").set_value(["350cc"])
                with patch("streamlit.selectbox", side_effect=selections):
                    app.run()
                self.assertFalse(app.exception)
                self.assertFalse(app.warning)
                self.assertFalse(app.get("plotly_chart"))
                self.assertEqual(app.dataframe[0].value[translator("points")].tolist(),
                                 [9, 28, 46])

    def test_official_score_warnings_are_confined_to_category_scoped_data_quality(self):
        def quality_query(sql, conn=None, params=None):
            if "SELECT cs.season_year, cs.category, cs.position" in sql and category_sql("350cc", "cs.category") in sql:
                return pd.DataFrame([
                    dict(season_year=year, category="350cc", position=rank, points=points,
                         is_final=True, rider=f"Rider {rank}", source_url=None)
                    for year, scores in [(1970, [9, 28, 46]), (1969, [46, 28, 9])]
                    for rank, points in enumerate(scores, 1)
                ])
            return sample_query(sql, conn, params)
        self.read_sql.side_effect = quality_query
        app = self.start_app()
        self.assertFalse(app.warning)
        app.radio(key="home_view").set_value("home_coverage").run()
        self.assertFalse(app.warning)
        app.multiselect(key="scope_categories").set_value(["350cc"]).run()
        for label, language in [
            ("🇬🇧 English", "en"), ("🇪🇸 Español", "es"), ("🇮🇹 Italiano", "it")
        ]:
            app.selectbox(key="language").select(label).run()
            translator = get_translator(language)
            self.assertFalse(app.exception)
            self.assertIn(translator("official_points_verification_warning"),
                          [warning.value for warning in app.warning])
            self.assertFalse(app.sidebar.warning)
            table = next(table.value for table in app.dataframe
                         if translator("source_points_verification") in table.value)
            self.assertEqual(table[translator("season")].tolist(), [1970] * 3)
            self.assertEqual(table[translator("category")].tolist(), ["350cc"] * 3)
            self.assertEqual(table[translator("source_points_verification")].tolist(), [9, 28, 46])
        app.selectbox(key="nav_group").set_value("nav_riders").run()
        self.assertFalse(app.exception)
        self.assertFalse(app.warning)

    def test_incomplete_sectors_do_not_produce_ideal_laps(self):
        def partial_sectors(sql, conn=None, params=None):
            data = sample_query(sql, conn, params)
            if "l.lap_number, l.lap_time" in sql:
                data.loc[data["rider"] == "Sample Rider 2", "t4"] = None
                data.loc[data["rider"] == "Sample Rider 3", ["t1", "t2", "t3", "t4"]] = None
            return data

        self.read_sql.side_effect = partial_sectors
        app = self.start_race_analysis()
        app.radio(key="view_nav_race").set_value("viz_sectors").run()
        self.assertFalse(app.exception)
        table = app.dataframe[0].value.set_index("rider")
        self.assertEqual(table.loc["Sample Rider 1", "Ideal"], "1:43.000")
        self.assertEqual(table.loc["Sample Rider 1", "Gap"], -1.0)
        for rider in ["Sample Rider 2", "Sample Rider 3"]:
            self.assertEqual(table.loc[rider, "Ideal"], "")
            self.assertTrue(pd.isna(table.loc[rider, "Gap"]))
        self.assertFalse(app.info)

    def test_position_battle_does_not_invent_histories_without_timing(self):
        def missing_rider(sql, conn=None, params=None):
            data = sample_query(sql, conn, params)
            if "l.lap_number, l.lap_time" in sql:
                data = data[data["rider"] != "Sample Rider 3"]
            return data
        self.read_sql.side_effect = missing_rider
        app = self.start_race_analysis()
        app.radio(key="view_nav_race").set_value("viz_position").run()
        self.assertFalse(app.exception)
        self.assertTrue(app.info)
        self.assertFalse(app.get("plotly_chart"))

    def test_position_battle_with_complete_timing(self):
        app = self.start_race_analysis()
        app.radio(key="view_nav_race").set_value("viz_position").run()
        self.assertFalse(app.exception)
        self.assertTrue(app.get("plotly_chart"))

    def test_event_selection_survives_switching_to_all_capable_view(self):
        app = self.start_race_analysis()
        app.radio(key="view_nav_race").set_value("viz_speed").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["sel_event_id"], "por")
        app.radio(key="view_nav_race").set_value("viz_laptimes").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["sel_event_id"], "por")

    def test_pace_views_require_one_session_while_speed_keeps_aggregation(self):
        app = self.start_race_analysis()
        for view in ["viz_rhythm", "viz_sectors"]:
            app.radio(key="view_nav_race").set_value(view).run()
            self.assertFalse(app.exception)
            self.assertNotIn("All", app.selectbox(key="sb_year").options)
            self.assertNotIn("All", app.selectbox(key="sb_sess").options)
            self.assertEqual(len(app.selectbox(key="sb_gp").options), 3)
            self.assertTrue(app.get("plotly_chart"))
        app.radio(key="view_nav_race").set_value("viz_speed").run()
        self.assertFalse(app.exception)
        self.assertIn("All", app.selectbox(key="sb_sess").options)
        self.assertEqual(len(app.selectbox(key="sb_gp").options), 4)
        app.radio(key="view_nav_race").set_value("viz_laptimes").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.session_state["sel_event_id"], "por")

    def test_repeated_event_changes_and_language_switch_keep_the_selection(self):
        app = self.start_race_analysis()
        for event_id in ["qat", "val", "por"]:
            with self.subTest(event_id=event_id):
                app.selectbox(key="sb_gp").set_value(event_id).run()
                self.assertFalse(app.exception)
                self.assertEqual(app.session_state["sel_event_id"], event_id)
        app.selectbox(key="language").select("🇪🇸 Español").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="sb_gp").value, "por")

    def test_language_switch_preserves_navigation_and_filters(self):
        app = self.start_race_analysis()
        for language in ["🇪🇸 Español", "🇮🇹 Italiano", "🇬🇧 English"]:
            with self.subTest(language=language):
                app.selectbox(key="language").select(language).run()
                self.assertFalse(app.exception)
                self.assertEqual(app.radio(key="view_nav_race").value, "viz_laptimes")
                self.assertEqual(app.session_state["sel_event_id"], "por")
                self.assertTrue(app.get("plotly_chart"))

    def test_returning_to_a_workspace_preserves_its_analysis(self):
        app = self.start_race_analysis()
        app.selectbox(key="nav_group").set_value("nav_overview").run()
        app.selectbox(key="nav_group").set_value("nav_race").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="view_nav_race").value, "viz_laptimes")
        self.assertEqual(app.session_state["sel_event_id"], "por")

    def test_missing_championship_results_show_an_explicit_empty_state(self):
        def no_race(sql, conn=None, params=None):
            if "SUM(cl.points) AS race_pts" in sql:
                return pd.DataFrame()
            return sample_query(sql, conn, params)
        self.read_sql.side_effect = no_race
        app = self.start_app()
        self.assertTrue(app.info)
        self.assertFalse(app.button)

    def test_unsupported_source_categories_are_only_visible_in_data_quality(self):
        def excluded(sql, conn=None, params=None):
            if "SELECT DISTINCT category" in sql and "category IS NULL" in sql:
                self.assertIn(category_sql("intermediate"), sql)
                return pd.DataFrame({"category": ["Unrecognized", None]})
            return sample_query(sql, conn, params)
        self.read_sql.side_effect = excluded
        app = self.start_app()
        self.assertFalse(app.warning)
        app.radio(key="home_view").set_value("home_coverage").run()
        self.assertIn("Unrecognized", app.warning[0].value)
        self.assertNotIn("Moto2", app.warning[0].value)
        self.assertFalse(app.sidebar.warning)
        app.selectbox(key="nav_group").set_value("nav_race").run()
        self.assertFalse(app.exception)
        self.assertFalse(app.warning)

    def test_category_changes_bind_queries_and_invalidate_cached_results(self):
        def category_query(sql, conn=None, params=None):
            data = sample_query(sql, conn, params)
            if "SUM(cl.points) AS race_pts" in sql and category_sql("intermediate") in sql:
                data["race_pts"] *= 2
            return data
        self.read_sql.side_effect = category_query
        app = self.start_app()
        app.selectbox(key="sb_category").set_value("intermediate").run()
        self.assertFalse(app.exception)
        self.assertIn("2026 Moto2 World Championship", [h.value for h in app.subheader])
        self.assertEqual(app.dataframe[0].value["Points"].tolist(), [132, 122, 92, 22])
        app.selectbox(key="language").select("🇪🇸 Español").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.selectbox(key="sb_category").value, "intermediate")
        app.selectbox(key="sb_category").set_value("premier").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["Puntos"].tolist(), [66, 61, 46, 11])

    def test_category_change_resets_event_session_and_rider_filters(self):
        app = self.start_race_analysis()
        app.radio(key="view_nav_race").set_value("viz_position").run()
        app.multiselect(key="pos_r").set_value(["Sample Rider 1"]).run()
        app.selectbox(key="sb_category").set_value("lightweight").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.radio(key="view_nav_race").value, "viz_position")
        self.assertEqual(app.selectbox(key="sb_gp").value, "por")
        self.assertEqual(app.selectbox(key="sb_sess").value, "Race")
        self.assertEqual(len(app.multiselect(key="pos_r").value), 3)
        lap_queries = [call.args[0] for call in self.read_sql.call_args_list
                       if "l.lap_number, l.lap_time" in call.args[0]]
        self.assertIn(category_sql("lightweight"), lap_queries[-1])
        self.assertIn("COALESCE(c.rider_number, r.number)", lap_queries[-1])
        self.assertIn("dbo.vw_effective_classifications", lap_queries[-1])

    def test_lower_class_official_current_standings_override_incomplete_race_totals(self):
        def official_query(sql, conn=None, params=None):
            if "FROM championship_standings" in sql and "SELECT cs.position" in sql:
                if category_sql("intermediate", "cs.category") in sql:
                    return pd.DataFrame({
                        "position": [1, 2], "rider": ["Sample Rider 2", "Sample Rider 1"],
                        "points": [200.5, 190], "constructor": ["Sample Bike"] * 2,
                        "is_final": [False] * 2, "source_url": [None] * 2,
                    })
            return sample_query(sql, conn, params)
        self.read_sql.side_effect = official_query
        app = self.start_app()
        app.selectbox(key="sb_category").set_value("intermediate").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["Points"].tolist(), [200.5, 190])
        self.assertIn("Official standings (final snapshot unverified)", [h.value for h in app.subheader])
        self.assertEqual(app.metric[0].value, "200.5")
        app.button(key="home_open_championship").click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["Rider"].tolist(), ["Sample Rider 2", "Sample Rider 1"])

    def test_standings_finality_wording_uses_explicit_status_not_legacy_flags(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        render = next(node for node in tree.body
                      if isinstance(node, ast.FunctionDef) and node.name == "show_official_standings")
        for language in ("en", "es", "it"):
            translator = get_translator(language)
            for year, legacy_final, status in [(2027, False, "official_final"),
                                                (2027, True, "unknown"), (1969, True, "unknown")]:
                with self.subTest(language=language, year=year, status=status):
                    display = Mock()
                    namespace = {"st": display, "t": translator,
                                 "final_points_need_verification": lambda rows: False,
                                 "season_activity_status": __import__("season_lifecycle").season_activity_status,
                                 "comparison_categories": None}
                    if "st" in namespace:
                        namespace.setdefault("render_dataframe", namespace["st"].dataframe)
                    exec(compile(ast.Module(body=[render], type_ignores=[]), str(DASHBOARD), "exec"), namespace)
                    standings = pd.DataFrame([dict(
                        position=1, rider="Rider", points=90, constructor="Bike",
                        is_final=legacy_final, source_url="https://example.test/standings",
                    )])
                    namespace["show_official_standings"](standings, year, lifecycle_status=status)
                    expected = "official_final_standings" if status == "official_final" else "official_unconfirmed_standings"
                    display.subheader.assert_called_once_with(translator(expected))
                    method = "season_finality_confirmed" if status == "official_final" else "season_finality_unknown"
                    self.assertIn(translator(method), [call.args[0] for call in display.caption.call_args_list])
                    self.assertEqual(translator("season_ended") in [call.args[0] for call in display.caption.call_args_list], year == 1969)
                    self.assertEqual(display.dataframe.call_args.args[0][translator("points")].tolist(), [90])

    def test_lifecycle_binds_confirmation_to_exact_displayed_source_snapshot(self):
        from season_lifecycle import standings_digest

        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        helper = next(node for node in tree.body
                      if isinstance(node, ast.FunctionDef) and node.name == "official_standings_lifecycle")
        connection = object()
        display = Mock()
        namespace = {"st": display, "t": get_translator("en"), "pd": pd,
                     "pyodbc": __import__("pyodbc"), "get_conn": lambda: connection}
        exec(compile(ast.Module(body=[helper], type_ignores=[]), str(DASHBOARD), "exec"), namespace)
        check = namespace["official_standings_lifecycle"]
        fields = ["rider_id", "position", "points", "constructor_id", "constructor_name",
                  "source_url", "source_json"]
        rows = pd.DataFrame([dict(
            rider_id="f55b433d-38b8-4d1d-bb3a-a709c82a0260", position=1, points=90,
            constructor_id=None, constructor_name="Bike", source_url="https://example.test/standings",
            source_json='{"position": 1, "points": 90}', category="MotoGP™", is_final=False,
        )])
        confirmation = {"status": "official_final", "evidence": {
            "standings_sha256": standings_digest(list(rows[fields].itertuples(index=False, name=None))),
        }}
        with patch("season_lifecycle.read_season_status", return_value=confirmation) as reader:
            self.assertEqual(check(rows, 2027), "official_final")
            reader.assert_called_once_with(connection, 2027, "MotoGP™")
            changed = rows.copy()
            changed["points"] = 91
            self.assertEqual(check(changed, 2027), "unknown")
            mixed = pd.concat([rows, rows.assign(category="MotoGP")], ignore_index=True)
            reader.reset_mock()
            for incomplete in (mixed, rows.drop(columns="source_json"), rows.assign(source_json=None),
                               rows.assign(category=None)):
                self.assertEqual(check(incomplete, 2027), "unknown")
            reader.assert_not_called()
        with patch("season_lifecycle.read_season_status", return_value={"status": "unknown"}):
            self.assertEqual(check(rows.assign(is_final=True), 2027), "unknown")
        with patch("season_lifecycle.read_season_status",
                   side_effect=namespace["pyodbc"].Error("Permission denied")):
            self.assertIsNone(check(rows, 2027))
            display.stop.assert_called_once()
            self.assertIn("Permission denied", display.error.call_args.args[0])

    def test_lifecycle_labels_follow_confirmation_without_changing_archive_coverage(self):
        from datetime import datetime
        import season_lifecycle as lifecycle
        from test_import_standings import fixture
        from test_season_lifecycle import standing_rows

        data = fixture(2026)
        current_rows = standing_rows(data)
        supplied = pd.DataFrame([dict(
            rider_id=row[0], position=row[1], points=float(row[2]), constructor_id=row[3],
            constructor_name=row[4], source_url=row[5], source_json=row[6],
            constructor=row[4], rider="Marc Marquez", category=data["category"], is_final=False,
        ) for row in current_rows])

        def confirmation():
            return (lifecycle.standings_digest(current_rows), "standings",
                    lifecycle.snapshot_digest(data, "standings"), None,
                    "https://www.motogp.com/evidence", "a" * 64, "2026 MotoGP final",
                    datetime(2026, 12, 1), None)

        def official_query(sql, conn=None, params=None):
            if "SELECT cs.position" in sql:
                return supplied.copy()
            return sample_query(sql, conn, params)

        self.read_sql.side_effect = official_query
        st.cache_resource.clear()
        self.addCleanup(st.cache_resource.clear)
        connection = self.connection.return_value
        connection.execute.return_value.fetchone.return_value = confirmation()
        with patch.object(lifecycle, "_installed", return_value=False) as installed, \
                patch.object(lifecycle, "_import_payload",
                             side_effect=lambda conn, year, category, kind, lock=False:
                             data if kind == "standings" else None), \
                patch.object(lifecycle, "_standing_rows", return_value=current_rows):
            app = self.start_app()
            self.assertFalse(app.exception)
            self.assertIn("Official standings", [h.value for h in app.subheader])
            self.assertIn("Season ended (operator confirmed)", [c.value for c in app.caption])
            before = app.dataframe[0].value.copy()
            installed.return_value = True
            app.run()
            self.assertFalse(app.exception)
            self.assertIn("Official final standings", [h.value for h in app.subheader])
            pd.testing.assert_frame_equal(before, app.dataframe[0].value)
            self.assertIn("complete race or timing archives", " ".join(c.value for c in app.caption))

            data["standings"]["classification"][0]["points"] += 1
            current_rows[:] = standing_rows(data)
            supplied.loc[0, "points"] = float(current_rows[0][2])
            supplied.loc[0, "source_json"] = current_rows[0][6]
            app.run()
            self.assertFalse(app.exception)
            self.assertIn("Official standings", [h.value for h in app.subheader])
            connection.execute.return_value.fetchone.return_value = confirmation()
            app.run()
            self.assertFalse(app.exception)
            self.assertIn("Official standings", [h.value for h in app.subheader])
            pd.testing.assert_frame_equal(before, app.dataframe[0].value)

            st.cache_data.clear()
            app.run()
            self.assertFalse(app.exception)
            self.assertIn("Official final standings", [h.value for h in app.subheader])
            self.assertEqual(app.dataframe[0].value["Points"].tolist(), [335])
            connection.execute.return_value.fetchone.return_value = (*confirmation()[:8], datetime(2026, 12, 2))
            app.run()
            self.assertFalse(app.exception)
            self.assertIn("Official standings", [h.value for h in app.subheader])
            self.assertIn("Season ended (operator confirmed)", [c.value for c in app.caption])

    def test_standings_only_historical_category_and_missing_final_do_not_infer_points(self):
        def historical_query(sql, conn=None, params=None):
            if "SELECT DISTINCT season_year" in sql:
                return pd.DataFrame({"season_year": [1969]})
            if "SELECT event_id, short_name" in sql:
                return pd.DataFrame()
            if "SELECT cs.position" in sql:
                if category_sql("lightweight", "cs.category") in sql:
                    return pd.DataFrame({
                        "position": [1, 2], "rider": ["A", "B"], "points": [90, 70.5],
                        "constructor": ["Yamaha"] * 2, "is_final": [True] * 2,
                        "source_url": [None] * 2,
                    })
                return pd.DataFrame()
            if "SUM(cl.points)" in sql:
                raise AssertionError("Do not reconstruct historical finals")
            return sample_query(sql, conn, params)
        self.read_sql.side_effect = historical_query
        app = self.start_app()
        self.assertTrue(app.info)
        app.selectbox(key="sb_category").set_value("lightweight").run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["Points"].tolist(), [90, 70.5])
        self.assertIn("1969 125cc World Championship", [h.value for h in app.subheader])
        self.assertFalse(app.get("plotly_chart"))
        app.selectbox(key="sb_category").set_value("350cc").run()
        self.assertFalse(app.exception)
        self.assertFalse(app.dataframe)
        self.assertTrue(app.info)

    def test_lower_class_coverage_and_classification_without_laps(self):
        def no_laps(sql, conn=None, params=None):
            data = sample_query(sql, conn, params)
            if "l.lap_number, l.lap_time" in sql or "AS With_Sectors" in sql:
                return data.iloc[:0]
            if "AS n_events" in sql:
                data["n_laps"] = 0
            if "AS Sectors FROM events" in sql:
                data[["Laps", "Sectors"]] = 0
            if "SELECT c.position" in sql:
                data["source_kind"] = "external"
                data["points"] = None
                data["num"] = None
            return data
        self.read_sql.side_effect = no_laps
        app = self.start_app()
        app.selectbox(key="sb_category").set_value("80cc").run()
        app.radio(key="home_view").set_value("home_coverage").run()
        app.multiselect(key="scope_categories").set_value(["80cc"]).run()
        self.assertFalse(app.exception)
        app.selectbox(key="nav_group").set_value("nav_race").run()
        app.selectbox(key="sb_category").set_value("80cc").run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.dataframe[0].value), 3)
        self.assertTrue(any("external-derived" in caption.value for caption in app.caption))
        app.radio(key="view_nav_race").set_value("viz_laptimes").run()
        self.assertFalse(app.exception)
        self.assertTrue(app.info)

    def test_historical_bump_view_never_derives_standings(self):
        def historical_query(sql, conn=None, params=None):
            if "SELECT DISTINCT season_year" in sql:
                return pd.DataFrame({"season_year": [1969]})
            if "SELECT cs.position" in sql:
                return pd.DataFrame()
            if "SUM(cl.points)" in sql or "SUM(c.points) AS pts" in sql:
                raise AssertionError("Historical title/progression cannot be inferred")
            return sample_query(sql, conn, params)
        self.read_sql.side_effect = historical_query
        app = self.start_app()
        app.selectbox(key="sb_category").set_value("50cc").run()
        app.selectbox(key="nav_group").set_value("nav_history").run()
        app.radio(key="view_nav_history").set_value("viz_crossyear")
        # Skip the animation (the first chart) to inspect historical championship dispatch.
        with patch("streamlit.selectbox", side_effect=[
            get_translator("en")("cross_bump_chart"), 1969
        ]):
            app.run()
        self.assertFalse(app.exception)
        self.assertTrue(any("unavailable" in info.value for info in app.info))
        self.assertFalse(app.get("plotly_chart"))

    def test_championship_does_not_depend_on_lap_data(self):
        def no_laps(sql, conn=None, params=None):
            if "l.lap_number, l.lap_time" in sql:
                raise AssertionError("The championship overview should not load lap data")
            return sample_query(sql, conn, params)
        self.read_sql.side_effect = no_laps
        app = self.start_app()
        self.assertTrue(app.button(key="home_open_championship"))
        self.assertIn("Sample Rider 1", [h.value for h in app.subheader])

    def test_championship_preserves_fractional_points_and_shared_ranks(self):
        def tied_points(sql, conn=None, params=None):
            data = sample_query(sql, conn, params)
            if "SUM(cl.points) AS race_pts" in sql:
                data["race_pts"] = data["race_pts"].astype(float)
                data.loc[(data["rider"] == "Sample Rider 2") & (data["short_name"] == "POR"), "race_pts"] = 37
                data.loc[data["rider"] == "Sample Rider 4", "race_pts"] = 11.5
            return data
        self.read_sql.side_effect = tied_points
        app = self.start_app()
        standings = app.dataframe[0].value
        self.assertEqual(standings["Position"].tolist(), [1, 1, 3, 4])
        self.assertEqual(standings["Points"].tolist(), [66, 66, 46, 11.5])
        app.button(key="home_open_championship").click().run()
        self.assertFalse(app.exception)
        detailed_standings = app.dataframe[0].value
        self.assertEqual(detailed_standings["Pos"].tolist(), [1, 1, 3, 4])
        self.assertEqual(detailed_standings["Points"].tolist(), [66, 66, 46, 11.5])


class RaceTimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        names = {"race_elapsed", "reconstructed_positions", "clean_laps"}
        nodes = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in names]
        cls.helpers = {"pd": pd, "np": np}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(DASHBOARD), "exec"), cls.helpers)

    def test_missing_lap_invalidates_all_subsequent_elapsed_times(self):
        laps = pd.DataFrame({"rider": ["A"] * 3, "lap_number": [1, 3, 4], "lap_sec": [100., 100., 100.]})
        elapsed = self.helpers["race_elapsed"](laps)["elapsed"]
        self.assertEqual(elapsed.iloc[0], 100.)
        self.assertTrue(elapsed.iloc[1:].isna().all())

    def test_slow_and_pit_laps_count_toward_elapsed_time(self):
        laps = pd.DataFrame({"rider": ["A"] * 3, "lap_number": [3, 1, 2],
                             "lap_sec": [100., 100., 200.], "is_pit": [False, False, True]})
        self.assertEqual(self.helpers["race_elapsed"](laps)["elapsed"].tolist(), [100., 300., 400.])

    def test_invalid_or_duplicate_timing_does_not_resume(self):
        for times in [[100., np.nan, 100.], [100., 0., 100.], [100., np.inf, 100.]]:
            laps = pd.DataFrame({"rider": ["A"] * 3, "lap_number": [1, 2, 3], "lap_sec": times})
            self.assertTrue(self.helpers["race_elapsed"](laps)["elapsed"].iloc[1:].isna().all())
        laps = pd.DataFrame({"rider": ["A"] * 4, "lap_number": [1, 2, 2, 3], "lap_sec": [100.] * 4})
        timing = self.helpers["race_elapsed"](laps)
        self.assertTrue(timing["elapsed"].iloc[1:].isna().all())
        pivot = timing.pivot(index="lap_number", columns="rider", values="elapsed")
        self.assertEqual(pivot.index.tolist(), [1, 2, 3])

    def test_retirement_and_missing_active_rider_have_distinct_outcomes(self):
        laps = pd.DataFrame({"rider": ["A", "A", "A", "B"],
                             "lap_number": [1, 2, 3, 1], "lap_sec": [100., 100., 100., 101.]})
        classification = pd.DataFrame({"rider": ["A", "B"], "total_laps": [3, 1]})
        positions = self.helpers["reconstructed_positions"](laps, classification)
        self.assertEqual(positions.groupby("lap_number").size().tolist(), [2, 1, 1])
        classification.loc[1, "total_laps"] = 3
        positions = self.helpers["reconstructed_positions"](laps, classification)
        self.assertEqual(positions["lap_number"].unique().tolist(), [1])

    def test_pace_cleaning_keeps_valid_laps_from_different_sessions(self):
        laps = pd.DataFrame({
            "session_id": ["fast"] * 4 + ["slow"] * 4,
            "lap_sec": [60., 61., 62., 100., 120., 121., 122., 200.],
            "is_pit": [False] * 8,
        })
        cleaned = self.helpers["clean_laps"](laps)
        self.assertEqual(cleaned.groupby("session_id").size().to_dict(), {"fast": 3, "slow": 3})
        self.assertEqual(cleaned["lap_sec"].tolist(), [60., 61., 62., 120., 121., 122.])

    def test_pace_cleaning_rejects_invalid_times_and_pit_only_sessions(self):
        laps = pd.DataFrame({
            "session_id": ["valid"] * 6 + ["pit", "invalid"],
            "lap_sec": [60., np.nan, np.inf, 0., -1., 61., 120., np.nan],
            "is_pit": [False] * 6 + [True, False],
        })
        self.assertEqual(self.helpers["clean_laps"](laps)["lap_sec"].tolist(), [60., 61.])
        missing = pd.DataFrame({"session_id": ["missing"], "lap_sec": [None], "is_pit": [False]})
        self.assertTrue(self.helpers["clean_laps"](missing).empty)
        missing["rider"] = "A"
        missing["lap_number"] = 1
        self.assertTrue(self.helpers["race_elapsed"](missing)["elapsed"].isna().all())


class PremierScopeTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("ATTACH DATABASE ':memory:' AS dbo")
        self.db.execute("CREATE TABLE dbo.sessions (session_id TEXT, category TEXT)")
        self.db.executemany("INSERT INTO dbo.sessions VALUES (?, ?)", [
            ("modern", "MotoGP™"), ("plain", "MotoGP"), ("variant", " motogp "),
            ("historic", "500cc"), ("moto2", "Moto2"), ("moto3", "Moto3"),
            ("unknown", "Unrecognized"), ("missing", None),
        ])
        self.db.execute("CREATE TABLE classifications (session_id TEXT, points REAL, status TEXT)")
        self.db.executemany("INSERT INTO classifications VALUES (?, ?, ?)", [
            ("modern", 25, "INSTND"), ("historic", 20, "OUTSTND"),
            ("moto2", 100, "OUTSTND"), ("moto3", 100, "OUTSTND"),
        ])
        self.db.execute("CREATE TABLE dbo.vw_effective_classifications AS SELECT * FROM classifications")
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        nodes = [
            node for node in tree.body
            if (isinstance(node, ast.FunctionDef) and node.name in ("premier_q", "scope_predicate"))
            or (isinstance(node, ast.Assign) and any(
                isinstance(target, ast.Name) and target.id == "PREMIER_CATEGORY" for target in node.targets
            ))
        ]
        self.queries = []
        def execute(sql, params=None):
            self.queries.append(sql)
            # SQLite accepts the same relational query without SQL Server's Unicode literal prefix.
            return pd.read_sql_query(sql.replace("N'", "'"), self.db, params=params)
        self.helpers = {"q": execute, "category_sql": category_sql, "st": st}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(DASHBOARD), "exec"), self.helpers)

    def test_supported_aliases_and_historical_sessions_share_the_same_scope(self):
        result = self.helpers["premier_q"]("SELECT session_id FROM sessions ORDER BY session_id")
        self.assertEqual(result["session_id"].tolist(), ["historic", "modern", "plain", "variant"])

    def test_other_classes_cannot_change_points_or_race_denominators(self):
        result = self.helpers["premier_q"](
            "SELECT SUM(c.points) AS points, COUNT(*) AS races FROM classifications c "
            "JOIN sessions s ON c.session_id = s.session_id"
        )
        self.assertEqual(result.iloc[0].to_dict(), {"points": 45, "races": 2})
        historic = self.helpers["premier_q"](
            "SELECT session_id FROM sessions WHERE session_id = ?", ["historic"]
        )
        self.assertEqual(historic["session_id"].tolist(), ["historic"])

    def test_each_family_binds_nested_queries_and_parameters(self):
        for family, labels in CATEGORY_FAMILIES.items():
            with self.subTest(family=family):
                for label in labels:
                    self.db.execute("INSERT INTO dbo.sessions VALUES (?, ?)", (label, f" {label}™ "))
                result = self.helpers["premier_q"](
                    "SELECT session_id FROM sessions WHERE session_id IN "
                    "(SELECT session_id FROM sessions WHERE session_id=?)",
                    [labels[0]], family=family,
                )
                self.assertEqual(result["session_id"].tolist(), [labels[0]])
                self.assertIn(category_sql(family), self.queries[-1])
        with self.assertRaises(ValueError):
            self.helpers["premier_q"]("SELECT * FROM sessions", family="unrecognized")

    def test_explicit_family_ignores_another_selected_family(self):
        with patch.object(st, "session_state", {"selected_category": "lightweight"}):
            result = self.helpers["premier_q"](
                "SELECT session_id FROM sessions WHERE session_id=?", ["moto2"], family="intermediate"
            )
        self.assertEqual(result["session_id"].tolist(), ["moto2"])

    def test_effective_results_override_raw_points_without_cross_class_leakage(self):
        self.db.execute(
            "UPDATE dbo.vw_effective_classifications SET points=24.5 WHERE session_id='modern'"
        )
        result = self.helpers["premier_q"](
            "SELECT SUM(points) AS points FROM classifications", family="premier"
        )
        self.assertEqual(result.iloc[0]["points"], 44.5)
        self.assertEqual(
            self.db.execute("SELECT points FROM classifications WHERE session_id='modern'").fetchone()[0],
            25,
        )

    def test_historical_loader_returns_no_reconstructed_points(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        loader = next(node for node in tree.body
                      if isinstance(node, ast.FunctionDef) and node.name == "load_championship")
        loader.decorator_list = []
        queries = []
        namespace = {"pd": pd, "premier_q": lambda *args, **kwargs: queries.append((args, kwargs))}
        exec(compile(ast.Module(body=[loader], type_ignores=[]), str(DASHBOARD), "exec"), namespace)
        for family in CATEGORY_FAMILIES:
            self.assertTrue(namespace["load_championship"](1969, family).empty)
        self.assertEqual(queries, [])
        namespace["load_championship"](2026, "intermediate")
        self.assertEqual(queries[-1][1], {"family": "intermediate"})
        self.assertEqual(queries[-1][0][1], [2026])

    def test_championship_loaders_bind_actual_class_without_changing_family_defaults(self):
        from category_scope import canonical_category, category_sql

        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        names = {"load_championship", "load_official_standings"}
        loaders = [node for node in tree.body
                   if isinstance(node, ast.FunctionDef) and node.name in names]
        for loader in loaders:
            loader.decorator_list = []
        classification_query = Mock(return_value=pd.DataFrame())
        standings_query = Mock(return_value=pd.DataFrame())
        namespace = {
            "pd": pd, "premier_q": classification_query, "q": standings_query,
            "CATEGORY_FAMILIES": CATEGORY_FAMILIES,
            "canonical_category": canonical_category, "category_sql": category_sql,
        }
        exec(compile(ast.Module(body=loaders, type_ignores=[]), str(DASHBOARD), "exec"), namespace)
        namespace["load_championship"](2001, "premier", "500cc")
        self.assertEqual(classification_query.call_args.args[1], [2001, "500cc"])
        self.assertIn("REPLACE(LTRIM(RTRIM(s.category)), N'™', N'')=?",
                      classification_query.call_args.args[0])
        namespace["load_official_standings"](1969, "350cc", "350cc")
        self.assertEqual(standings_query.call_args.args[1], [1969, "350cc"])
        self.assertIn("REPLACE(LTRIM(RTRIM(cs.category)), N'™', N'')=?",
                      standings_query.call_args.args[0])
        namespace["load_official_standings"](1969, "intermediate")
        self.assertEqual(standings_query.call_args.args[1], [1969])
        self.assertNotIn("N'™', N'')=?", standings_query.call_args.args[0])
        with self.assertRaisesRegex(ValueError, "does not belong"):
            namespace["load_official_standings"](1969, "intermediate", "500cc")

    def test_scope_reset_removes_only_dependent_selections(self):
        tree = ast.parse(DASHBOARD.read_text(encoding="utf-8"))
        names = {"reset_category_selection", "reset_analysis_selection"}
        nodes = [node for node in tree.body
                 if isinstance(node, ast.FunctionDef) and node.name in names
                 or isinstance(node, ast.Assign) and any(
                     isinstance(target, ast.Name) and target.id == "DEPENDENT_WIDGETS"
                     for target in node.targets)]
        namespace = {}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), str(DASHBOARD), "exec"), namespace)
        state = {"_category_scope": "premier", "sel_year": 2026, "sel_event_id": "old",
                 "sel_session_label": "Race", "sb_gp": "old", "pos_r": ["Old rider"],
                 "_championship_class": "500cc",
                 "language": "🇮🇹 Italiano", "selected_nav_group": "nav_race"}
        namespace["reset_category_selection"](state, "lightweight")
        self.assertEqual(state, {
            "_category_scope": "lightweight", "language": "🇮🇹 Italiano",
            "selected_nav_group": "nav_race",
        })
        state["sel_year"] = 1969
        namespace["reset_category_selection"](state, "lightweight")
        self.assertEqual(state["sel_year"], 1969)
        state["pos_r"] = ["Old rider"]
        namespace["reset_analysis_selection"](state, ("lightweight", 1969, "new-session"))
        self.assertNotIn("pos_r", state)


if __name__ == "__main__":
    unittest.main()
