"""Read-only API and static host for the React dashboard preview."""

import logging
import math
import re
import os
import statistics
from collections import Counter, defaultdict
from contextlib import closing
from pathlib import Path
from typing import Literal

import pyodbc
from azure.core.exceptions import ClientAuthenticationError
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from sql_connection import connect_to_sql
from category_scope import (
    CATEGORY_FAMILIES, canonical_category, category_sql, normalize_category, official_points_inconsistent,
    qualifying_proxy_order, qualifying_proxy_starters, recorded_q2_poles,
)
from rider_profiles import read_enrichment
from circuit_catalog import catalog as circuit_catalog, circuit_details, circuit_key, projected_outline
from rider_media import read_portrait
from rider_numbers import list_numbers, read_identity_number, read_number
from standings_corrections import corrected_standings
from season_lifecycle import event_completion_status, read_season_status, season_activity_status, standings_digest
from preview_i18n import request_language, translate

app = FastAPI(title="MotoGP Preview API", docs_url="/api/docs", openapi_url="/api/openapi.json")


async def localized_request(
    request: Request, response: Response, lang: Literal["en", "es", "it"] = "en",
):
    token = request_language.set(lang)
    try:
        if len(request.query_params.getlist("lang")) > 1:
            raise HTTPException(422, translate("Repeated lang parameters are ambiguous."))
        response.headers["Content-Language"] = lang
        yield
    finally:
        request_language.reset(token)


api = APIRouter(dependencies=[Depends(localized_request)])
logger = logging.getLogger(__name__)
MARC_ID = "f55b433d-38b8-4d1d-bb3a-a709c82a0260"
PROFILE_RACE_FILTER = """
    s.status = 'FINISHED' AND s.session_type IN ('RAC','SPR')
    AND (e.season_year < 1990 OR EXISTS (
        SELECT 1 FROM dbo.vw_effective_classifications scored
        WHERE scored.session_id = s.session_id AND scored.points > 0
    ))
"""


def event_circuit_key(name, place):
    return circuit_key(name, place or "") if name else None


def validate_actual_class(actual_class, category):
    if actual_class is not None:
        try:
            if canonical_category(actual_class) != actual_class:
                raise ValueError("Class must be canonical")
        except ValueError:
            raise HTTPException(422, translate('Unsupported canonical class.'))
        if category is not None and rider_category(actual_class) != category:
            raise HTTPException(422, translate('Class does not belong to category family.'))


def selected_class(category: str, column: str = "s.category") -> str:
    if category not in CATEGORY_FAMILIES:
        raise HTTPException(422, translate('Unsupported category family.'))
    return category_sql(category, column)


@app.exception_handler(pyodbc.Error)
@app.exception_handler(ClientAuthenticationError)
@app.exception_handler(ValueError)
def database_error(request: Request, error: Exception):
    logger.error("Preview request failed on %s (%s)", request.url.path, type(error).__name__)
    return JSONResponse(
        status_code=503,
        content={"detail": translate('The data service is unavailable. Please retry in a moment.',
                                     language=request.query_params.get("lang", "en"))},
    )


def query(sql: str, params: tuple = ()) -> list[dict]:
    with closing(connect_to_sql()) as connection, closing(connection.cursor()) as cursor:
        cursor.execute(sql, *params)
        columns = [column[0] for column in cursor.description]
        return [dict(zip(columns, row)) for row in cursor.fetchall()]


def lifecycle_for_standings(rows: list[dict]) -> dict:
    groups = defaultdict(list)
    for row in rows:
        groups[(row["season"], row["category"])].append(row)
    statuses = {}
    if groups:
        with closing(connect_to_sql()) as connection:
            for key, snapshot in groups.items():
                status = read_season_status(connection, *key)
                if status["status"] == "official_final":
                    digest = standings_digest([
                        (row["rider_id"], row["position"], row["points"], row["constructor_id"],
                         row["constructor_name"], row["source_url"], row["source_json"])
                        for row in snapshot
                    ])
                    if digest != status["evidence"]["standings_sha256"]:
                        status = {"status": "unknown", "evidence": None}
                statuses[key] = status
    return statuses


def public_standing(row: dict) -> dict:
    return {key: value for key, value in row.items()
            if key not in ("source_json", "constructor_id", "constructor_name", "season", "category")}


def seconds(value) -> float | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parts = value.strip().replace("'", ":").split(":")
        if len(parts) == 1:
            result = float(parts[0])
        elif len(parts) == 2:
            minutes, remainder = int(parts[0]), float(parts[1])
            if minutes < 0 or not 0 <= remainder < 60:
                return None
            result = minutes * 60 + remainder
        else:
            return None
        return result if math.isfinite(result) and result > 0 else None
    except ValueError:
        return None


def classic_lap_seconds(value):
    """Match Classic's lap_to_sec parsing, which differs from preview seconds()."""
    if not value or not isinstance(value, str):
        return None
    value = value.strip().replace("'", ":")
    try:
        if ":" in value:
            parts = value.split(":")
            return float(parts[0]) * 60 + float(parts[1])
        return float(value)
    except (ValueError, IndexError):
        return None


def championship_sessions(rows: list[dict]) -> dict:
    """Preserve chronological query order and exact race-part identities."""
    sessions = {}
    for row in rows:
        sid = row["session_id"]
        sessions.setdefault(sid, {
            "session_id": sid, "event_id": row["event_id"],
            "event": row["short_name"], "type": row["session_type"],
            "label": f'{row["short_name"]} / {row["session_label"]}',
            "date": row["session_date"] or row["date_end"], "rows": [],
        })["rows"].append(row)
    return sessions


def championship_race_rows(season: int, category: str) -> list[dict]:
    scope = selected_class(category)
    return query(f"""
        SELECT s.session_id, s.session_type, s.session_label, s.session_date, s.session_number,
               s.category AS actual_category, s.status AS session_status,
               e.event_id, e.short_name, e.date_end, e.event_name, r.rider_id,
               r.full_name AS rider, COALESCE(c.rider_number, r.number) AS number, c.position, c.points, c.source_kind,
               c.status AS classification_status, c.source_url, c.raw_points, c.review_kind,
               t.team_name AS team, COALESCE(c.constructor_name, t.constructor) AS constructor
        FROM sessions s
        JOIN events e ON e.event_id = s.event_id
        LEFT JOIN dbo.vw_championship_classifications c ON c.session_id = s.session_id
        LEFT JOIN riders r ON r.rider_id = c.rider_id
        LEFT JOIN teams t ON t.team_id = c.team_id AND t.season_year = e.season_year
        WHERE e.season_year = ? AND {scope}
              AND s.session_type IN ('RAC', 'SPR') AND s.status = 'FINISHED'
        ORDER BY e.date_end, s.session_date,
                 CASE WHEN s.session_type = 'SPR' THEN 0 ELSE 1 END,
                 s.session_id, c.position
    """, (season,))


def build_championship(rows: list[dict], season: int, category: str = "premier") -> dict:
    sessions = championship_sessions(rows)
    riders = {}
    finishes = defaultdict(Counter)
    for row in rows:
        rid = row["rider_id"]
        riders[rid] = {
            "rider_id": rid, "rider": row["rider"], "number": row["number"],
            "team": row["team"], "constructor": row["constructor"],
        }

    totals = {rid: 0.0 for rid in riders}
    series = {rid: [] for rid in riders}
    rounds, comeback_history, scoring_events, gp_events = [], [], set(), set()
    scoring_sessions = 0
    for session in sessions.values():
        if any(float(row["points"] or 0) > 0 for row in session["rows"]):
            scoring_sessions += 1
            scoring_events.add(session["event_id"])
            if session["type"] == "RAC":
                gp_events.add(session["event_id"])
                for row in session["rows"]:
                    if row["position"]:
                        finishes[row["rider_id"]][int(row["position"])] += 1
        rounds.append({key: value for key, value in session.items() if key != "rows"})
        for row in session["rows"]:
            totals[row["rider_id"]] += float(row["points"] or 0)
        for rid in riders:
            series[rid].append(totals[rid])
        if category == "premier" and MARC_ID in totals:
            rival = max((value for rid, value in totals.items() if rid != MARC_ID), default=0)
            comeback_history.append({
                **rounds[-1], "points": totals[MARC_ID], "margin": totals[MARC_ID] - rival,
            })

    ordered = sorted(
        totals,
        key=lambda rid: (
            -totals[rid], *(-finishes[rid][position] for position in range(1, 41)),
            riders[rid]["rider"],
        ),
    ) if scoring_sessions else []
    leader_points = totals[ordered[0]] if ordered else 0
    standings = [
        {
            **riders[rid], "position": index + 1, "points": totals[rid],
            "gap": leader_points - totals[rid], "wins": finishes[rid][1],
            "podiums": sum(finishes[rid][position] for position in [1, 2, 3]),
            "series": series[rid],
        }
        for index, rid in enumerate(ordered)
    ]
    comeback = None
    if comeback_history and scoring_sessions:
        low = min(comeback_history, key=lambda point: point["margin"])
        maximum_deficit = max(0, -low["margin"])
        comeback = {
            "rider_id": MARC_ID, "history": comeback_history, "low": low,
            "max_deficit": maximum_deficit,
            "current_margin": comeback_history[-1]["margin"],
            "recovered": comeback_history[-1]["margin"] + maximum_deficit,
            "verified_102": any(point["margin"] == -102 for point in comeback_history),
        }
    return {
        "season": season, "category": category, "standings": standings, "rounds": rounds, "comeback": comeback,
        "external_sources_used": any(row.get("source_kind") in {"external", "official-api+external"}
                                     for row in rows),
        "official_points_inconsistent": False, "points_warning": None,
        "weekends": len(scoring_events),
        "gp_results": len(gp_events),
        "scoring_sessions": scoring_sessions,
    }


def declared_race_part_sessions(rows: list[dict]) -> list[dict]:
    sessions = list(championship_sessions(rows).values())
    races = defaultdict(list)
    for index, session in enumerate(sessions):
        if session["type"] == "RAC":
            races[session["event_id"]].append(index)
    for indices in races.values():
        parts = [sessions[index] for index in indices]
        numbers = [part["rows"][0].get("session_number") for part in parts]
        if len(parts) < 2 or any(number is None or number <= 0 for number in numbers) or len(set(numbers)) != len(numbers):
            continue
        # Declared part numbers outrank missing/mixed timestamps, only for new GP curves.
        for index, part in zip(indices, sorted(parts, key=lambda part: part["rows"][0]["session_number"])):
            sessions[index] = part
    return sessions


def contender_points_history(rows: list[dict], standings: list[dict]) -> dict | None:
    """Use explicit session scores, independently of the displayed standings."""
    if not standings:
        return None
    contenders = [rider["rider_id"] for rider in standings[:8]]
    sessions = declared_race_part_sessions(rows)
    last_races = {session["event_id"]: session["session_id"]
                  for session in sessions if session["type"] == "RAC"}
    totals = dict.fromkeys(contenders, 0.0)
    history, missing, contributors = [], [], []
    for session in sessions:
        round_info = {key: value for key, value in session.items() if key != "rows"}
        contributors.append(round_info)
        scores = {row["rider_id"]: row["points"] for row in session["rows"]}
        for rid in contenders:
            score = scores.get(rid)
            if score is None or not math.isfinite(float(score)):
                missing.append({"session_id": session["session_id"], "rider_id": rid})
                totals[rid] = None
            elif totals[rid] is not None:
                totals[rid] += float(score)
        if session["type"] == "RAC" and last_races[session["event_id"]] == session["session_id"]:
            history.append({
                **round_info, "points": dict(totals), "sessions": contributors,
            })
            contributors = []
    return {"rider_ids": contenders, "history": history, "missing_scores": missing,
            "session_count": len(sessions)}


def leading_pair_history(progression: dict | None) -> dict | None:
    if not progression or len(progression["rider_ids"]) < 2:
        return None
    pair = progression["rider_ids"][:2]
    history = []
    for point in progression["history"]:
        first, second = (point["points"][rid] for rid in pair)
        history.append({
            **{key: value for key, value in point.items() if key != "points"},
            "leader_points": first, "runner_up_points": second,
            "margin": first - second if first is not None and second is not None else None,
        })
    return {
        "rider_ids": pair, "history": history,
        "missing_scores": [score for score in progression["missing_scores"] if score["rider_id"] in pair],
        "session_count": progression["session_count"],
    }


def season_story(data: dict) -> dict:
    season, standings = data["season"], data["standings"]
    if not standings:
        return {
            "kind": "coverage",
            "headline": translate('{p0}: the story is still incomplete.', p0=season),
            "accent": translate('The missing points matter.'),
            "summary": (
                translate('Official final standings are unavailable for this season and category. Available race classifications, including external supplementation, are not a substitute and cannot establish a final championship or champion.')
                if season < 1990 else
                translate('No usable championship standings are available. Session results are not a substitute for missing title points.')
            ),
            "metric_label": translate('SEASON'), "metric": season, "metric_note": translate('Waiting for usable championship evidence'),
            "context_url": None,
        }
    leader = standings[0]
    second = standings[1] if len(standings) > 1 else None
    gap = second["gap"] if second else 0
    name = leader["rider"]
    official = data["standings_source"] == "official"
    final = data.get("lifecycle", {}).get("status") == "official_final"
    if official and data.get("official_points_inconsistent"):
        return {
            "kind": "standings",
            "headline": translate('{p0}: officially ranked first.', p0=name),
            "accent": translate('Official standings, in source order.'),
            "summary": (
                translate('Official ranks are preserved; two scores use independently sourced corrections.')
                if data.get("points_correction") else
                translate('Official positions and supplied scores are preserved unchanged.')
            ),
            "metric_label": translate('OFFICIAL RANK'), "metric": leader["position"],
            "metric_note": translate('Official champion rank') if final else translate('Official rank'),
            "context_url": None,
        }
    summary = (
        translate('{p0} is officially ranked first on {p1:g} points', p0=name, p1=leader['points'])
        if official else translate('{p0} leads the imported results on {p1:g} points', p0=name, p1=leader['points'])
    )
    if second:
        summary += translate(', {p0:g} ahead of {p1}.', p0=gap, p1=second['rider'])
    else:
        summary += "."
    story = {
        "kind": "standings",
        "headline": (
            translate('{p0} won the {p1} championship.', p0=name, p1=season)
            if official and final else
            translate('{p0}: officially ranked first.', p0=name) if official else
            translate('{p0} leads the imported standings.', p0=name)
        ),
        "accent": (
            translate('{p0:g} points ahead of {p1}.', p0=gap, p1=second["rider"])
            if second and gap > 0 else
            translate('Level on points with {p0}.', p0=second["rider"]) if second else
            translate('{p0:g} points in the standings.', p0=leader["points"])
        ),
        "summary": summary,
        "metric_label": translate('POINTS AT THE TOP'), "metric": leader["points"],
        "metric_note": (translate('Official final total') if final else translate('Official standings')) if official else translate('From imported GP + Sprint classifications'),
        "context_url": None,
    }
    marc_dominance = (data.get("category", "premier") == "premier" and season == 2025
                      and leader["rider_id"] == MARC_ID and (leader["wins"] or 0) >= 10)
    if official and final and not marc_dominance:
        story["summary"] += translate(' Period scoring rules and official ranks are preserved; no race-by-race progression is inferred.')
        if second and gap == 0:
            story.update(kind="tie-break", headline=translate('Equal points.'), accent=translate('One official champion.'),
                         metric_label=translate('POINTS BETWEEN THE TOP TWO'), metric=0,
                         metric_note=translate('The official classification, not a recalculated tie-break, decides the order'))
        elif second and gap <= 10:
            story.update(kind="close-finish", headline=translate('{p0}: a narrow crown.', p0=name), accent=translate('{p0:g} points made the difference.', p0=gap),
                         metric_label=translate('OFFICIAL WINNING MARGIN'), metric=gap,
                         metric_note=translate('Points ahead of {p0}', p0=second['rider']))
        return story
    if official and not marc_dominance and not (data.get("category", "premier") == "premier" and season == 2026
                                               and data["comeback"] and data["comeback"]["verified_102"]):
        if second and gap == 0:
            story.update(headline=translate('Equal points.'), accent=translate('Official ranks, unchanged.'),
                         metric_label=translate('POINTS BETWEEN THE TOP TWO'), metric=0,
                         metric_note=translate('Official source order is preserved'))
        story["summary"] += translate(' The standings preserve the official source order.')
        return story

    comeback = data["comeback"]
    if data.get("category", "premier") == "premier" and season == 2026 and comeback and comeback["verified_102"]:
        low = next(point for point in comeback["history"] if point["margin"] == -102)
        story.update(
            kind="comeback",
            headline=translate('102 points behind.'), accent=translate('A title fight rewritten.'),
            summary=translate('After {p0}, Marc Marquez was 102 points behind the strongest rival. His latest margin is {p1:+g} points. The timeline includes every imported Sprint and Grand Prix.', p0=low['label'], p1=comeback['current_margin']),
            metric_label=translate('THE RECOVERY'), metric=comeback["recovered"],
            metric_note=translate('Points recovered since the lowest margin'),
        )
        if official:
            story["summary"] += (translate(' The curve uses imported race points; the table preserves confirmed final official standings.')
                                if final else translate(' The curve uses imported race points; the table preserves the official standings snapshot.'))
    elif marc_dominance:
        story.update(
            kind="dominance",
            headline=translate('Back to the summit.'), accent=translate('Back to dominance.'),
            summary=translate("Marc Marquez tops the imported season with {p0} GP wins, {p1:g} points and a {p2:g}-point advantage. The results show dominance; MotoGP's account supplies the context of his long injury recovery.", p0=leader['wins'], p1=leader['points'], p2=gap),
            metric_label=translate('GRAND PRIX WINS'), metric=leader["wins"],
            metric_note=translate('Across {p0} imported GP races', p0=data['gp_results']),
            context_url="https://www.motogp.com/en/news/2025/11/27/the-marc-marquez-story-chapter-2-to-hell-and-back/822595",
        )
        if official:
            story["summary"] += translate(' Points and rank use the official standings; the win count uses imported GP classifications.')
    elif second and second["wins"] > leader["wins"] and leader["wins"] <= data["gp_results"] / 4:
        story.update(
            kind="consistency",
            headline=translate('Winning the title fight.'), accent=translate('Not just the races.'),
            summary=translate('{p0} leads by {p1:g} points with {p2} GP wins. {p3} won {p4} GPs: winning more races did not mean scoring more points.', p0=name, p1=gap, p2=leader['wins'], p3=second['rider'], p4=second['wins']),
            metric_label=translate('POINTS BETWEEN THE TOP TWO'), metric=gap,
            metric_note=translate('Imported GP + Sprint points; not race wins alone'),
        )
    else:
        margins = []
        for index, points in enumerate(leader["series"]):
            rival = max((rider["series"][index] for rider in standings[1:]), default=0)
            margins.append(points - rival)
        deficit = max(0, -min(margins, default=0))
        if len(margins) > 1 and margins[-2] < 0 <= margins[-1]:
            story.update(kind="late-surge", headline=translate('The latest imported race changed the lead.'),
                         accent=translate('{p0} took the top spot.', p0=name),
                         summary=summary + translate(' The leading rider in the imported points changed in the latest scoring session.'),
                         metric_label=translate('LATEST IMPORTED MARGIN'), metric=gap,
                         metric_note=translate('Points ahead after the last imported session'))
        elif deficit >= 25:
            story.update(kind="comeback", headline=translate('{p0}: the long way back.', p0=name), accent=translate('From {p0:g} behind to the top.', p0=deficit),
                         summary=summary + translate(' Earlier in the imported timeline, the deficit reached {p0:g} points.', p0=deficit),
                         metric_label=translate('POINTS RECOVERED'), metric=deficit + gap,
                         metric_note=translate('From the lowest margin to the latest imported result'))
        elif data["gp_results"] and leader["wins"] >= data["gp_results"] / 2:
            story.update(kind="dominance", headline=translate('{p0} takes control.', p0=name), accent=translate('Victory became the pattern.'),
                         summary=summary + translate(' {p0} wins in {p1} imported GP races underpin the advantage.', p0=leader['wins'], p1=data['gp_results']),
                         metric_label=translate('GRAND PRIX WINS'), metric=leader["wins"],
                         metric_note=translate('Across {p0} imported GP races', p0=data['gp_results']))
        elif second and gap <= 10:
            story.update(kind="close-finish", headline=translate('{p0}: every point mattered.', p0=name), accent=translate('Only {p0:g} points between them.', p0=gap),
                         metric_label=translate('POINTS BETWEEN THE TOP TWO'), metric=gap,
                         metric_note=translate('From imported scoring classifications'))
        elif data["gp_results"] and leader["podiums"] >= data["gp_results"] / 2:
            story.update(kind="consistency", headline=translate('{p0}: always in the picture.', p0=name), accent=translate('Consistency wrote the story.'),
                         summary=summary + translate(' {p0} podiums across {p1} GP races.', p0=leader['podiums'], p1=data['gp_results']),
                         metric_label=translate('GRAND PRIX PODIUMS'), metric=leader["podiums"],
                         metric_note=translate('Across {p0} imported GP races', p0=data['gp_results']))
    return story


@api.get("/api/health")
def health():
    return {"status": "ok"}


@api.get("/api/seasons")
def seasons(category: str = "premier"):
    scope = selected_class(category)
    standings_scope = selected_class(category, "cs.category")
    rows = query(f"""
        SELECT e.season_year AS season FROM events e
        JOIN sessions s ON s.event_id = e.event_id
        WHERE {scope}
        UNION
        SELECT cs.season_year AS season FROM championship_standings cs
        WHERE {standings_scope}
        ORDER BY season DESC
    """)
    return [row["season"] for row in rows]


def rider_category(value: str) -> str | None:
    key = normalize_category(value)
    return next((family for family, labels in CATEGORY_FAMILIES.items()
                 if key in [normalize_category(label) for label in labels]), None)


def build_rider_profile(rider: dict, races: list[dict], standings: list[dict],
                        qualifying: list[dict] | None = None) -> dict:
    seasons_by_class = {}
    venues = {}
    for race in races:
        family = rider_category(race["category"])
        if family is None:
            continue
        key = (race["season"], family)
        season = seasons_by_class.setdefault(key, {
            "season": key[0], "category": family, "gp_appearances": 0, "gp_wins": 0,
            "gp_podiums": 0, "sprint_wins": 0, "sprint_appearances": 0,
            "position": None, "points": None, "is_final": False, "source_url": None,
        })
        position = race["position"]
        if race["session_type"] == "SPR":
            season["sprint_appearances"] += 1
            season["sprint_wins"] += position == 1
            continue
        season["gp_appearances"] += 1
        season["gp_wins"] += position == 1
        season["gp_podiums"] += position is not None and 1 <= position <= 3
        venue_name = race["circuit_name"] or race["event_name"]
        venue = venues.setdefault(venue_name, {"venue": venue_name, "appearances": 0, "wins": 0, "podiums": 0, "circuits": {}})
        venue["appearances"] += 1
        venue["wins"] += position == 1
        venue["podiums"] += position is not None and 1 <= position <= 3
        circuit = event_circuit_key(race["circuit_name"], race.get("circuit_place"))
        detail = venue["circuits"].setdefault(circuit, {
            "circuit_key": circuit, "appearances": 0, "wins": 0, "podiums": 0,
        })
        detail["appearances"] += 1
        detail["wins"] += position == 1
        detail["podiums"] += position is not None and 1 <= position <= 3
    for row in standings:
        family = rider_category(row["category"])
        if family is None:
            continue
        key = (row["season"], family)
        season = seasons_by_class.setdefault(key, {
            "season": key[0], "category": family, "gp_appearances": 0, "gp_wins": 0,
            "gp_podiums": 0, "sprint_wins": 0, "sprint_appearances": 0,
            "position": None, "points": None, "is_final": False, "source_url": None,
        })
        if season["is_final"] and not row["is_final"]:
            continue
        season.update(position=row["position"], points=float(row["points"]),
                      is_final=bool(row["is_final"]), source_url=row["source_url"],
                      lifecycle=row.get("lifecycle", {"status": "unknown", "evidence": None}))
    for season in seasons_by_class.values():
        season.setdefault("lifecycle", {"status": "unknown", "evidence": None})
        season.update(gp_poles=None, gp_poles_q2_events=0, gp_poles_method="recorded_q2_wins")
    for (year, category), counts in recorded_q2_poles(qualifying or []).items():
        season = seasons_by_class.get((year, rider_category(category)))
        if season is not None:
            season["gp_poles"] = (season["gp_poles"] or 0) + counts["gp_poles"]
            season["gp_poles_q2_events"] += counts["gp_poles_q2_events"]
    career = sorted(seasons_by_class.values(), key=lambda row: (row["season"], row["category"]))
    totals = {key: sum(row[key] for row in career)
              for key in ["gp_appearances", "gp_wins", "gp_podiums", "sprint_wins", "sprint_appearances"]}
    titles = [row for row in career if row["position"] == 1
              and (row["is_final"] or row["lifecycle"]["status"] == "official_final")]
    confirmed_titles = [row for row in titles if row["lifecycle"]["status"] == "official_final"]
    best = max((row for row in career if row["gp_appearances"]), key=lambda row: (row["gp_wins"], row["gp_podiums"], row["season"]), default=None)
    is_marc = rider["rider_id"] == MARC_ID
    name = rider["rider"].split(" ")[0]
    title_label = translate('title') if len(titles) == 1 else translate('titles')
    if len(confirmed_titles) != len(titles):
        title_label = translate('rank-one season') if len(titles) == 1 else translate('rank-one seasons')
    headline = translate('The art of coming back.') if is_marc else (
        translate('{p0} {p1}. One remarkable rider.', p0=len(titles), p1=title_label)
        if titles and all(row["position"] is not None for row in career) else
        translate('{p0}, at the sharp end.', p0=name) if totals["gp_wins"] else translate('{p0}, beyond the standings.', p0=name))
    if best and best["gp_wins"]:
        summary = translate('{p0} GP wins in {p1}: the strongest winning season.', p0=best['gp_wins'], p1=best['season'])
    elif titles:
        summary = (translate('A career defined by confirmed championship-winning seasons.')
                   if len(confirmed_titles) == len(titles) else translate('A career defined by rank-one championship records.'))
    else:
        summary = translate("The seasons, results and championship positions that tell this rider's story.")
    for venue in venues.values():
        venue["circuits"] = sorted(venue["circuits"].values(), key=lambda row: row["circuit_key"] or "")
    return {
        "rider": rider, "headline": headline, "summary": summary, "totals": {**totals, "titles": len(titles)},
        "seasons": career, "titles": titles, "best_season": best,
        "venues": sorted(venues.values(), key=lambda row: (-row["wins"], -row["podiums"], -row["appearances"], row["venue"])),
        "first_season": career[0]["season"] if career else None,
        "latest_season": career[-1]["season"] if career else None,
    }


# Identity fallback only; never substitute this number into historical classifications.
IDENTITY_NUMBERS = {"640859bc-3f12-44fe-949a-4eab1f48f02a": 46}
LATEST_RIDER_NUMBERS = """
    latest_rider_numbers AS (
        SELECT c.rider_id, c.rider_number, e.season_year, s.category,
               ROW_NUMBER() OVER (PARTITION BY c.rider_id ORDER BY
                   e.season_year DESC, s.session_date DESC, s.session_id DESC) AS number_rank
        FROM dbo.vw_effective_classifications c
        JOIN sessions s ON s.session_id = c.session_id
        JOIN events e ON e.event_id = s.event_id
        WHERE c.rider_number > 0 AND s.status = 'FINISHED'
    )
"""


def rider_identity(row):
    rider = dict(row)
    master_number = rider.pop("master_number", rider["number"])
    season = rider.pop("number_season", None)
    category = rider.pop("number_category", None)
    if rider["rider_id"] in IDENTITY_NUMBERS:
        rider.update(number=IDENTITY_NUMBERS[rider["rider_id"]], number_source="reviewed-identity")
    elif master_number is not None:
        rider["number_source"] = "rider-record"
    elif rider["number"] is not None:
        rider.update(number_source="latest-classification", number_season=season, number_category=category)
    else:
        rider["number_source"] = None
    return rider


@api.get("/api/riders")
def rider_directory():
    scope = " OR ".join(f"({selected_class(family)})" for family in CATEGORY_FAMILIES)
    standings_scope = " OR ".join(f"({selected_class(family, 'cs.category')})" for family in CATEGORY_FAMILIES)
    rows = query(f"""
        WITH {LATEST_RIDER_NUMBERS}, active_riders AS (
            SELECT cs.rider_id FROM championship_standings cs WHERE {standings_scope}
            UNION
            SELECT c.rider_id FROM dbo.vw_effective_classifications c
            JOIN sessions s ON s.session_id = c.session_id
            JOIN events e ON e.event_id = s.event_id
            WHERE s.status = 'FINISHED' AND s.session_type IN ('RAC','SPR') AND ({scope})
                AND (e.season_year < 1990 OR EXISTS (
                    SELECT 1 FROM dbo.vw_effective_classifications scored
                    WHERE scored.session_id = s.session_id AND scored.points > 0
                ))
        )
        SELECT r.rider_id, r.full_name AS rider,
               COALESCE(r.number, n.rider_number) AS number, r.number AS master_number,
               n.season_year AS number_season, n.category AS number_category FROM riders r
        JOIN active_riders a ON a.rider_id = r.rider_id
        LEFT JOIN latest_rider_numbers n ON n.rider_id = r.rider_id AND n.number_rank = 1
        ORDER BY r.full_name, r.rider_id
    """)
    return [rider_identity(row) for row in rows]


def circuit_reference_context(record):
    if record is None:
        return {"status": "not_collected", "circuit": None}
    x, y = projected_outline(record["outline"])
    left, top = min(x), max(y)
    span = max(max(x) - left, top - min(y))
    return {"status": "available", "circuit": {
        **{key: record[key] for key in ("id", "name", "length_km", "turns", "facts_source",
                                      "facts_verified", "outline_source", "outline_license_url")},
        "reference_season": 2026,
        "outline": [[round(16 + (px - left) / span * 288, 3),
                     round(16 + (top - py) / span * 288, 3)] for px, py in zip(x, y)],
    }}


@api.get("/api/circuit-context")
def circuit_context(name: str = Query(max_length=200)):
    return circuit_reference_context(circuit_details(name))


@api.get("/api/circuits/{key}/context")
def circuit_context_by_key(key: str):
    record = next((record for record in circuit_catalog().values() if record["id"] == key), None)
    return circuit_reference_context(record)


@api.get("/api/circuits/{key}/events")
def circuit_events(
    key: str, category: str = "premier", season: int | None = Query(default=None, ge=1949, le=3000),
    actual_class: str | None = Query(default=None, alias="class"),
    limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0),
):
    scope = selected_class(category)
    validate_actual_class(actual_class, category)
    filters = [scope, "s.status = 'FINISHED'", """(EXISTS (
        SELECT 1 FROM dbo.vw_effective_classifications c WHERE c.session_id = s.session_id
    ) OR EXISTS (SELECT 1 FROM laps l WHERE l.session_id = s.session_id))"""]
    params = []
    if season is not None:
        filters.append("e.season_year = ?")
        params.append(season)
    if actual_class is not None:
        filters.append("LOWER(REPLACE(LTRIM(RTRIM(s.category)), N'™', N'')) = ?")
        params.append(normalize_category(actual_class))
    condition = " AND ".join(f"({item})" for item in filters)
    candidates = query(f"""
        SELECT e.event_id, e.season_year AS season, e.short_name, e.event_name,
               e.circuit_name, e.circuit_place, e.country_name, e.date_end
        FROM events e WHERE e.circuit_name IS NOT NULL AND EXISTS (
            SELECT 1 FROM sessions s WHERE s.event_id = e.event_id AND {condition}
        ) ORDER BY e.season_year, e.date_end, e.event_id
    """, tuple(params))
    matching = [row for row in candidates if event_circuit_key(row["circuit_name"], row["circuit_place"]) == key]
    page = matching[offset:offset + limit]
    if page:
        ids = [row["event_id"] for row in page]
        sessions = query(f"""
            SELECT s.event_id, s.session_id, s.category, s.session_type, s.session_number,
                   s.session_label, s.session_date
            FROM sessions s JOIN events e ON e.event_id = s.event_id
            WHERE s.event_id IN ({','.join('?' for _ in ids)}) AND {condition}
            ORDER BY s.session_date, s.session_number, s.session_id
        """, tuple([*ids, *params]))
        grouped = defaultdict(list)
        for row in sessions:
            row["class"] = canonical_category(row.pop("category"))
            grouped[row["event_id"]].append(row)
        for row in page:
            row["circuit_key"] = key
            row["sessions"] = grouped[row["event_id"]]
    return {"circuit_key": key, "category": category, "total": len(matching),
            "limit": limit, "offset": offset, "events": page}


@api.get("/api/riders/{rider_id}")
def rider_profile(rider_id: str):
    riders = query(f"""
        WITH {LATEST_RIDER_NUMBERS}
        SELECT r.rider_id, r.full_name AS rider, COALESCE(r.number, n.rider_number) AS number,
               r.number AS master_number, n.season_year AS number_season, n.category AS number_category
        FROM riders r
        LEFT JOIN latest_rider_numbers n ON n.rider_id = r.rider_id AND n.number_rank = 1
        WHERE r.rider_id = ?
    """, (rider_id,))
    if not riders:
        raise HTTPException(404, translate('Rider not found.'))
    races = query(f"""
        SELECT e.season_year AS season, s.category, s.session_type, c.position,
               e.circuit_name, e.circuit_place, e.event_name
        FROM dbo.vw_effective_classifications c
        JOIN sessions s ON s.session_id = c.session_id JOIN events e ON e.event_id = s.event_id
        WHERE c.rider_id = ? AND {PROFILE_RACE_FILTER}
        ORDER BY e.season_year, s.category, s.session_id
    """, (rider_id,))
    raw_standings = query("""
        SELECT cs.season_year AS season, cs.category, cs.rider_id, cs.position, cs.points,
               cs.is_final, cs.source_url, cs.constructor_id AS constructor_id,
               cs.constructor_name AS constructor_name, cs.source_json AS source_json
        FROM championship_standings cs WHERE EXISTS (
            SELECT 1 FROM championship_standings selected
            WHERE selected.rider_id = ? AND selected.season_year = cs.season_year AND selected.category = cs.category
        )
        ORDER BY cs.season_year, cs.category, cs.is_final
    """, (rider_id,))
    lifecycles = lifecycle_for_standings(raw_standings)
    standings = [{**row, "lifecycle": lifecycles.get((row["season"], row["category"]),
                 {"status": "unknown", "evidence": None})}
                 for row in raw_standings if str(row["rider_id"]).casefold() == rider_id.casefold()]
    qualifying = query("""
        SELECT e.event_id, e.season_year, s.category, s.session_type, s.session_number,
               s.status AS session_status, c.position
        FROM dbo.vw_effective_classifications c
        JOIN sessions s ON s.session_id = c.session_id JOIN events e ON e.event_id = s.event_id
        WHERE c.rider_id = ? AND s.status = 'FINISHED'
            AND s.session_type = 'Q' AND s.session_number = 2
    """, (rider_id,))
    profile = build_rider_profile(rider_identity(riders[0]), races, standings, qualifying)
    if not profile["seasons"]:
        raise HTTPException(404, translate('No Grand Prix career evidence is available for this rider.'))
    return profile


@api.get("/api/riders/{rider_id}/race-evidence")
def rider_race_evidence(
    rider_id: str, metric: str = "gp_wins",
    season: int | None = Query(default=None, ge=1949, le=3000),
    category: str | None = None, actual_class: str | None = Query(default=None, alias="class"),
    event: str | None = None, session: str | None = None, circuit: str | None = None,
    limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0),
):
    metrics = {
        "gp_wins": "s.session_type = 'RAC' AND c.position = 1",
        "gp_podiums": "s.session_type = 'RAC' AND c.position BETWEEN 1 AND 3",
        "gp_other_podiums": "s.session_type = 'RAC' AND c.position BETWEEN 2 AND 3",
        "gp_appearances": "s.session_type = 'RAC'",
        "sprint_wins": "s.session_type = 'SPR' AND c.position = 1",
        "sprint_appearances": "s.session_type = 'SPR'",
    }
    if metric not in metrics:
        raise HTTPException(422, translate('Unsupported rider race metric.'))
    if category is not None:
        selected_class(category)
    validate_actual_class(actual_class, category)
    if not query("SELECT rider_id FROM riders WHERE rider_id = ?", (rider_id,)):
        raise HTTPException(404, translate('Rider not found.'))

    family_scope = " OR ".join(f"({selected_class(family)})" for family in CATEGORY_FAMILIES)
    predicates = ["c.rider_id = ?", PROFILE_RACE_FILTER, metrics[metric], f"({family_scope})"]
    params = [rider_id]
    if season is not None:
        predicates.append("e.season_year = ?")
        params.append(season)
    if category is not None:
        predicates.append(selected_class(category))
    if actual_class is not None:
        predicates.append("LOWER(REPLACE(LTRIM(RTRIM(s.category)), N'™', N'')) = ?")
        params.append(normalize_category(actual_class))
    for value, column in ((event, "e.event_id"), (session, "s.session_id")):
        if value is not None:
            predicates.append(f"{column} = ?")
            params.append(value)
    if circuit is not None:
        candidates = query("""
            SELECT DISTINCT e.event_id, e.circuit_name, e.circuit_place
            FROM events e JOIN sessions s ON s.event_id = e.event_id
            JOIN dbo.vw_effective_classifications c ON c.session_id = s.session_id
            WHERE c.rider_id = ?
        """, (rider_id,))
        event_ids = [row["event_id"] for row in candidates
                     if event_circuit_key(row["circuit_name"], row["circuit_place"]) == circuit]
        if not event_ids:
            return {"metric": metric, "total": 0, "limit": limit, "offset": offset, "records": []}
        if len(event_ids) > 2000:
            raise HTTPException(422, translate('Circuit scope has too many events; narrow the request.'))
        predicates.append(f"e.event_id IN ({','.join('?' for _ in event_ids)})")
        params.extend(event_ids)

    source = f"""
        FROM dbo.vw_effective_classifications c
        JOIN sessions s ON s.session_id = c.session_id
        JOIN events e ON e.event_id = s.event_id
        LEFT JOIN dbo.external_classifications external_result
            ON external_result.session_id = c.session_id AND external_result.rider_id = c.rider_id
        LEFT JOIN dbo.external_candidates candidate ON candidate.candidate_id = external_result.candidate_id
        WHERE {' AND '.join(f'({predicate})' for predicate in predicates)}
    """
    total = query(f"SELECT COUNT(*) AS total {source}", tuple(params))[0]["total"]
    records = query(f"""
        SELECT * FROM (
            SELECT e.season_year AS season, s.category, e.event_id, e.event_name, e.short_name,
                   e.date_end, e.circuit_name, e.circuit_place, s.session_id, s.session_type,
                   s.session_label, s.session_number, s.session_date, s.status AS session_status,
                   c.rider_id, c.position, c.points, c.status, c.team_id, c.constructor_id,
                   c.constructor_name, c.rider_number, c.source_kind,
                   CASE WHEN c.source_kind IN ('external', 'official-api+external')
                        THEN candidate.evidence_url ELSE NULL END AS source_url,
                   ROW_NUMBER() OVER (ORDER BY e.season_year, e.date_end, e.event_id, s.session_date,
                                      s.session_id, c.rider_id) AS evidence_row
            {source}
        ) evidence WHERE evidence_row > ? AND evidence_row <= ?
        ORDER BY evidence_row
    """, tuple([*params, offset, offset + limit]))
    for record in records:
        record.pop("evidence_row")
        record["class"] = canonical_category(record.pop("category"))
        record["category"] = rider_category(record["class"])
        record["circuit_key"] = event_circuit_key(record["circuit_name"], record["circuit_place"])
    return {"metric": metric, "total": total, "limit": limit, "offset": offset, "records": records}


@api.get("/api/riders/{rider_id}/q2-evidence")
def rider_q2_evidence(
    rider_id: str, season: int = Query(ge=1949, le=3000), category: str = "premier",
    actual_class: str | None = Query(default=None, alias="class"), metric: str = "poles",
    event: str | None = None, session: str | None = None,
    limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0),
):
    scope = selected_class(category)
    standings_scope = selected_class(category, "cs.category")
    validate_actual_class(actual_class, category)
    if metric not in ("poles", "observed"):
        raise HTTPException(422, translate('Unsupported Q2 evidence metric.'))
    if not query("SELECT rider_id FROM riders WHERE rider_id = ?", (rider_id,)):
        raise HTTPException(404, translate('Rider not found.'))
    races = query(f"""
        SELECT COUNT(*) AS total FROM dbo.vw_effective_classifications c
        JOIN sessions s ON s.session_id = c.session_id JOIN events e ON e.event_id = s.event_id
        WHERE c.rider_id = ? AND e.season_year = ? AND {scope} AND {PROFILE_RACE_FILTER}
    """, (rider_id, season))[0]["total"]
    standings = query(f"""
        SELECT COUNT(*) AS total FROM championship_standings cs
        WHERE cs.rider_id = ? AND cs.season_year = ? AND {standings_scope}
    """, (rider_id, season))[0]["total"]
    if not races and not standings:
        return {"metric": metric, "total": 0, "observed_events": 0,
                "limit": limit, "offset": offset, "records": []}
    rows = query(f"""
        SELECT e.event_id, e.season_year, e.event_name, e.short_name, e.circuit_name, e.circuit_place,
               s.category, s.session_id, s.session_type, s.session_number, s.session_date,
               s.status AS session_status, c.rider_id, c.position, c.status, c.source_kind,
               CASE WHEN c.source_kind IN ('external', 'official-api+external')
                    THEN candidate.evidence_url ELSE NULL END AS source_url
        FROM dbo.vw_effective_classifications c JOIN sessions s ON s.session_id = c.session_id
        JOIN events e ON e.event_id = s.event_id
        LEFT JOIN dbo.external_classifications external_result
            ON external_result.session_id = c.session_id AND external_result.rider_id = c.rider_id
        LEFT JOIN dbo.external_candidates candidate ON candidate.candidate_id = external_result.candidate_id
        WHERE c.rider_id = ? AND e.season_year = ? AND {scope}
          AND s.status = 'FINISHED' AND s.session_type = 'Q' AND s.session_number = 2
        ORDER BY e.event_id, s.session_id
    """, (rider_id, season))
    groups = defaultdict(list)
    for row in rows:
        class_name = canonical_category(row["category"])
        if actual_class is None or actual_class == class_name:
            groups[(row["event_id"], class_name)].append(row)
    observed = []
    for (event_id, class_name), group in sorted(groups.items()):
        counts = recorded_q2_poles(group)
        if not counts or event is not None and event_id != event:
            continue
        if session is not None and not any(row["session_id"] == session and recorded_q2_poles([row])
                                           for row in group):
            continue
        count = counts[(season, class_name)]
        classifications = [{**row, "contributes": bool(recorded_q2_poles([row]))} for row in group]
        observed.append({"event_id": event_id, "season": season, "category": category,
                         "class": class_name, "event_name": group[0]["event_name"],
                         "short_name": group[0]["short_name"],
                         "circuit_name": group[0]["circuit_name"], "circuit_place": group[0]["circuit_place"],
                         "circuit_key": event_circuit_key(group[0]["circuit_name"], group[0]["circuit_place"]),
                         "pole": bool(count["gp_poles"]), "classifications": classifications})
    records = [row for row in observed if metric == "observed" or row["pole"]]
    return {"metric": metric, "total": len(records), "observed_events": len(observed),
            "limit": limit, "offset": offset, "records": records[offset:offset + limit]}


@api.get("/api/evidence/classifications")
def classification_evidence(
    metric: str, season: int = Query(ge=1949, le=3000), category: str = "premier",
    actual_class: str | None = Query(default=None, alias="class"),
    rider: str | None = None, event: str | None = None, session: str | None = None,
    team: str | None = None, constructor: str | None = None, outcome: str | None = None,
    limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0),
):
    metrics = {
        "reliability": "s.session_type = 'RAC'",
        "team_points": "s.session_type IN ('RAC','SPR') AND c.points > 0",
        "constructor_points": "s.session_type IN ('RAC','SPR') AND COALESCE(c.constructor_name,t.constructor) IS NOT NULL",
        "constructor_wins": "s.session_type = 'RAC' AND s.status = 'FINISHED' AND c.position = 1",
        "coverage_classifications": "s.session_type = 'RAC' AND s.status = 'FINISHED'",
        "qualifying_input": "s.session_type = 'Q' AND s.status = 'FINISHED' AND s.session_number IN (1,2)",
        "grid_race_input": "s.session_type IN ('RAC','SPR') AND s.status = 'FINISHED'",
        "classic_career_sessions": "1 = 1",
        "classic_gp_appearances": "s.session_type = 'RAC'",
        "classic_gp_wins": "s.session_type = 'RAC' AND c.position = 1",
        "classic_gp_podiums": "s.session_type = 'RAC' AND c.position BETWEEN 1 AND 3",
        "classic_sprint_appearances": "s.session_type = 'SPR'",
        "classic_sprint_wins": "s.session_type = 'SPR' AND c.position = 1",
    }
    if metric not in metrics:
        raise HTTPException(422, translate('Unsupported classification evidence metric.'))
    outcomes = {
        "finished": "c.status = 'INSTND'", "dnf": "c.status = 'OUTSTND'",
        "dnf_lap_1": "c.status = 'NOTFINISHFIRST'", "dns": "c.status = 'NOTSTARTED'",
        "other": "(c.status IS NULL OR c.status NOT IN ('INSTND','OUTSTND','NOTFINISHFIRST','NOTSTARTED'))",
    }
    if outcome is not None and (metric != "reliability" or outcome not in outcomes):
        raise HTTPException(422, translate('Unsupported reliability outcome.'))
    scope = selected_class(category)
    validate_actual_class(actual_class, category)
    predicate = metrics[metric]
    filters = ["e.season_year = ?", scope, predicate]
    if outcome is not None:
        filters.append(outcomes[outcome])
    params = [season]
    if actual_class is not None:
        filters.append("LOWER(REPLACE(LTRIM(RTRIM(s.category)), N'™', N'')) = ?")
        params.append(normalize_category(actual_class))
    for value, column in ((rider, "c.rider_id"), (event, "e.event_id"),
                          (session, "s.session_id"), (team, "c.team_id"),
                          (constructor, "c.constructor_id")):
        if value is not None:
            filters.append(f"{column} = ?")
            params.append(value)
    source = f"""
        FROM dbo.vw_effective_classifications c JOIN sessions s ON s.session_id = c.session_id
        JOIN events e ON e.event_id = s.event_id JOIN riders r ON r.rider_id = c.rider_id
        LEFT JOIN teams t ON t.team_id = c.team_id AND t.season_year = e.season_year
        LEFT JOIN dbo.external_classifications external_result
            ON external_result.session_id = c.session_id AND external_result.rider_id = c.rider_id
        LEFT JOIN dbo.external_candidates candidate ON candidate.candidate_id = external_result.candidate_id
        WHERE {' AND '.join(f'({item})' for item in filters)}
    """
    total = query(f"SELECT COUNT(*) AS total {source}", tuple(params))[0]["total"]
    records = query(f"""
        SELECT * FROM (
            SELECT e.season_year AS season, s.category, e.event_id, e.event_name, e.short_name,
                   e.date_end, e.circuit_name, e.circuit_place, s.session_id, s.session_type,
                   s.session_label, s.session_number, s.session_date, s.status AS session_status,
                   c.rider_id, r.full_name AS rider, c.position, c.points, c.status, c.team_id,
                   t.team_name, c.constructor_id, c.constructor_name,
                   COALESCE(c.constructor_name,t.constructor) AS aggregate_constructor,
                   c.rider_number, c.best_lap_time, c.top_speed, c.source_kind,
                   CASE WHEN c.source_kind IN ('external', 'official-api+external')
                        THEN candidate.evidence_url ELSE NULL END AS source_url,
                   ROW_NUMBER() OVER (ORDER BY e.date_end, e.event_id, s.session_date,
                                      s.session_id, c.rider_id) AS evidence_row
            {source}
        ) evidence WHERE evidence_row > ? AND evidence_row <= ?
        ORDER BY evidence_row
    """, tuple([*params, offset, offset + limit]))
    for record in records:
        record.pop("evidence_row")
        record["class"] = canonical_category(record.pop("category"))
        record["category"] = category
        record["circuit_key"] = event_circuit_key(record["circuit_name"], record["circuit_place"])
    return {"metric": metric, "total": total, "limit": limit, "offset": offset, "records": records}


@api.get("/api/events/{event_id}/qualifying-grid-evidence")
def qualifying_grid_evidence(
    event_id: str, actual_class: str = Query(alias="class"), category: str = "premier",
    metric: str = "starters", race_type: str = "both", session: str | None = None,
    rider: str | None = None, max_grid: int | None = Query(default=None, ge=1),
    max_finish: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0),
):
    scope = selected_class(category)
    validate_actual_class(actual_class, category)
    if metric not in ("starters", "finishers") or race_type not in ("both", "RAC", "SPR"):
        raise HTTPException(422, translate('Unsupported qualifying proxy scope.'))
    if metric == "finishers" and max_finish is None:
        raise HTTPException(422, translate('max_finish is required for finishers.'))
    if metric == "starters" and max_finish is not None:
        raise HTTPException(422, translate('max_finish applies only to finishers.'))
    if not query("SELECT event_id FROM events WHERE event_id = ?", (event_id,)):
        raise HTTPException(404, translate('Grand Prix not found.'))
    rows = query(f"""
        SELECT e.season_year AS season, e.event_id, e.event_name, e.short_name,
               e.circuit_name, e.circuit_place, s.category, s.session_id, s.session_type,
               s.session_label, s.session_number, s.session_date, c.rider_id, r.full_name AS rider,
               c.position AS finish_pos, c.position, c.status, c.points, c.source_kind,
               CASE WHEN c.source_kind IN ('external', 'official-api+external')
                    THEN candidate.evidence_url ELSE NULL END AS source_url
        FROM dbo.vw_effective_classifications c
        JOIN sessions s ON s.session_id = c.session_id JOIN events e ON e.event_id = s.event_id
        JOIN riders r ON r.rider_id = c.rider_id
        LEFT JOIN dbo.external_classifications external_result
            ON external_result.session_id = c.session_id AND external_result.rider_id = c.rider_id
        LEFT JOIN dbo.external_candidates candidate ON candidate.candidate_id = external_result.candidate_id
        WHERE e.event_id = ? AND {scope}
          AND LOWER(REPLACE(LTRIM(RTRIM(s.category)), N'™', N'')) = ?
          AND s.status = 'FINISHED' AND
              ((s.session_type = 'Q' AND s.session_number IN (1,2))
                OR s.session_type IN ('RAC','SPR'))
        ORDER BY s.session_id, c.rider_id
    """, (event_id, normalize_category(actual_class)))
    qualifying = [row for row in rows if row["session_type"] == "Q"]
    races = defaultdict(list)
    for row in rows:
        if row["session_type"] in ("RAC", "SPR") and (race_type == "both" or row["session_type"] == race_type):
            if session is None or row["session_id"] == session:
                races[row["session_id"]].append(row)
    order = qualifying_proxy_order(qualifying, actual_class, rows[0]["season"]) if rows else None
    q_sessions = {str(stage): sorted({row["session_id"] for row in qualifying if row["session_number"] == stage})
                  for stage in (1, 2)}
    records, unavailable = [], []
    for session_id, race_rows in sorted(races.items()):
        starters = qualifying_proxy_starters(race_rows, order) if order is not None else None
        if starters is None:
            unavailable.append(session_id)
            continue
        for row in starters:
            grid = order[row["rider_id"]]
            finish = row["finish_pos"]
            if (rider is not None and row["rider_id"] != rider
                    or max_grid is not None and grid > max_grid
                    or metric == "finishers" and (finish is None or finish > max_finish)):
                continue
            record = dict(row)
            record["category"] = category
            record["class"] = actual_class
            record["grid_pos"] = grid
            record["circuit_key"] = event_circuit_key(record["circuit_name"], record["circuit_place"])
            records.append(record)
    return {"metric": metric, "total": len(records), "limit": limit, "offset": offset,
            "qualifying_session_ids": q_sessions, "unavailable_sessions": unavailable,
            "records": records[offset:offset + limit]}


@api.get("/api/evidence/laps")
def lap_evidence(
    metric: str, season: int = Query(ge=1949, le=3000), category: str = "premier",
    actual_class: str | None = Query(default=None, alias="class"),
    rider: str | None = None, event: str | None = None, session: str | None = None,
    limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0),
):
    metrics = {
        "timing_laps": "1 = 1",
        "coverage_laps": "s.status = 'FINISHED'",
        "coverage_sectors": "s.status = 'FINISHED' AND l.t1 IS NOT NULL AND l.t2 IS NOT NULL AND l.t3 IS NOT NULL AND l.t4 IS NOT NULL",
    }
    if metric not in metrics:
        raise HTTPException(422, translate('Unsupported lap evidence metric.'))
    scope = selected_class(category)
    validate_actual_class(actual_class, category)
    filters = ["e.season_year = ?", scope, metrics[metric]]
    params = [season]
    if actual_class is not None:
        filters.append("LOWER(REPLACE(LTRIM(RTRIM(s.category)), N'™', N'')) = ?")
        params.append(normalize_category(actual_class))
    for value, column in ((rider, "l.rider_id"), (event, "e.event_id"), (session, "s.session_id")):
        if value is not None:
            filters.append(f"{column} = ?")
            params.append(value)
    source = f"""
        FROM laps l JOIN sessions s ON s.session_id = l.session_id
        JOIN events e ON e.event_id = s.event_id JOIN riders r ON r.rider_id = l.rider_id
        WHERE {' AND '.join(f'({item})' for item in filters)}
    """
    total = query(f"SELECT COUNT(*) AS total {source}", tuple(params))[0]["total"]
    records = query(f"""
        SELECT * FROM (
            SELECT e.season_year AS season, s.category, e.event_id, e.event_name, e.short_name,
                   e.date_end, e.circuit_name, e.circuit_place, s.session_id, s.session_type,
                   s.session_label, s.session_number, s.session_date, s.status AS session_status,
                   l.rider_id, r.full_name AS rider, l.lap_number, l.lap_time, l.t1, l.t2, l.t3, l.t4,
                   l.speed_kmh, l.is_pit, l.run_number, l.front_tyre, l.rear_tyre,
                   ROW_NUMBER() OVER (ORDER BY e.date_end, e.event_id, s.session_date,
                                      s.session_id, l.rider_id, l.lap_number) AS evidence_row
            {source}
        ) evidence WHERE evidence_row > ? AND evidence_row <= ?
        ORDER BY evidence_row
    """, tuple([*params, offset, offset + limit]))
    for record in records:
        record.pop("evidence_row")
        record["class"] = canonical_category(record.pop("category"))
        record["category"] = category
        record["circuit_key"] = event_circuit_key(record["circuit_name"], record["circuit_place"])
    return {"metric": metric, "total": total, "limit": limit, "offset": offset, "records": records}


@api.get("/api/sessions/{session_id}/timing-evidence")
def timing_evidence(
    session_id: str, metric: str = "paddock_timed_laps", category: str = "premier",
    exclude_pit: int = Query(default=1, ge=0, le=1),
    exclude_slow: int = Query(default=1, ge=0, le=1),
    riders: str | None = Query(default=None, max_length=4000),
    sector: int | None = Query(default=None, ge=1, le=4),
    limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0),
):
    metrics = {"paddock_timed_laps", "paddock_sector_best", "paddock_sector_benchmark",
               "classic_clean_laps", "classic_sector_best", "classic_sector_benchmark",
               "classic_sector_distribution"}
    sector_metrics = {"paddock_sector_best", "paddock_sector_benchmark", "classic_sector_best",
                      "classic_sector_benchmark", "classic_sector_distribution"}
    if metric not in metrics:
        raise HTTPException(422, translate('Unsupported timing evidence metric.'))
    if sector is not None and metric not in sector_metrics:
        raise HTTPException(422, translate('Sector scope requires a sector metric.'))
    if metric == "classic_sector_distribution" and sector is None:
        raise HTTPException(422, translate('Sector is required for Classic sector distribution.'))
    if metric.startswith("classic_") and (exclude_pit != 1 or exclude_slow != 1):
        raise HTTPException(422, translate('Classic clean laps always exclude pit and slow laps.'))
    if metric in ("paddock_sector_benchmark", "classic_sector_benchmark") and riders is not None:
        raise HTTPException(422, translate('The sector benchmark includes all session riders.'))
    selected = None if riders is None else set(riders.split(",")) if riders else set()
    if selected is not None and ("" in selected or len(selected) > 100):
        raise HTTPException(422, translate('Invalid rider selection.'))
    scope = selected_class(category)
    metadata = query(f"""
        SELECT e.season_year AS season, e.event_id, e.event_name, e.short_name,
               e.circuit_name, e.circuit_place, s.category, s.session_id, s.session_type,
               s.session_label, s.session_number, s.session_date, s.status AS session_status
        FROM sessions s JOIN events e ON e.event_id = s.event_id
        WHERE s.session_id = ? AND {scope}
    """, (session_id,))
    if not metadata:
        raise HTTPException(404, translate('Session not found.'))
    context = metadata[0]
    context["class"] = canonical_category(context.pop("category"))
    context["category"] = category
    context["circuit_key"] = event_circuit_key(context["circuit_name"], context["circuit_place"])
    rows = query("""
        SELECT l.rider_id, r.full_name AS rider, COALESCE(c.rider_number, r.number) AS number,
               l.lap_number, l.lap_time, l.t1, l.t2, l.t3, l.t4, l.speed_kmh,
               l.is_pit, l.run_number, l.front_tyre, l.rear_tyre
        FROM laps l JOIN riders r ON r.rider_id = l.rider_id
        LEFT JOIN dbo.vw_effective_classifications c ON c.session_id = l.session_id AND c.rider_id = l.rider_id
        WHERE l.session_id = ? ORDER BY l.rider_id, l.lap_number
    """, (session_id,))
    classic = metric.startswith("classic_")
    usable = []
    for row in rows:
        value = classic_lap_seconds(row["lap_time"]) if classic else seconds(row["lap_time"])
        if (value is None or not math.isfinite(value) or value <= 0
                or (classic and row["is_pit"] != False)
                or (not classic and exclude_pit and row["is_pit"])):
            continue
        row["lap_seconds"] = value
        if not classic:
            row["sectors"] = [seconds(row[key]) for key in ("t1", "t2", "t3", "t4")]
        usable.append(row)
    if exclude_slow and usable:
        if classic:
            median = statistics.median(row["lap_seconds"] for row in usable)
            usable = [row for row in usable if row["lap_seconds"] < median * 1.15]
        else:
            times = defaultdict(list)
            for row in usable:
                times[row["rider_id"]].append(math.floor(row["lap_seconds"] * 1000 + 0.5))
            medians = {rider_id: statistics.median(values) for rider_id, values in times.items()}
            usable = [row for row in usable if math.floor(row["lap_seconds"] * 1000 + 0.5) * 100
                      <= medians[row["rider_id"]] * 115]
    if metric in ("classic_sector_best", "classic_sector_benchmark", "classic_sector_distribution"):
        groups = defaultdict(set)
        for row in usable:
            groups[row["rider"]].add(row["rider_id"])
        if selected is not None and any(ids & selected and not ids <= selected for ids in groups.values()):
            raise HTTPException(422, translate('Select all rider IDs sharing the Classic display-name group.'))
        for row in usable:
            values = [classic_lap_seconds(row[key]) for key in ("t1", "t2", "t3", "t4")]
            row["_sector_values"] = [value if value is not None and not math.isnan(value) else None for value in values]
            row["sectors"] = [value if value is not None and math.isfinite(value) else None
                              for value in row["_sector_values"]]
            row["sector_nonfinite"] = [
                None if value is None or math.isfinite(value)
                else "positive_infinity" if value > 0 else "negative_infinity"
                for value in row["_sector_values"]
            ]
            row["name_group_rider_ids"] = sorted(groups[row["rider"]])
        if metric == "classic_sector_distribution":
            usable = [row for row in usable if row["_sector_values"][sector - 1] is not None]
    if metric in ("paddock_sector_best", "paddock_sector_benchmark", "classic_sector_best", "classic_sector_benchmark"):
        def sector_group(row):
            if metric == "classic_sector_best":
                return row["rider"]
            if metric == "paddock_sector_best":
                return row["rider_id"]
            return None

        best = {}
        for row in usable:
            group = sector_group(row)
            values = row["_sector_values"] if classic else row["sectors"]
            for index, value in enumerate(values, 1):
                if value is not None and (sector is None or sector == index):
                    key = (group, index)
                    best[key] = min(best.get(key, value), value)
        contributions = []
        for row in usable:
            group = sector_group(row)
            values = row["_sector_values"] if classic else row["sectors"]
            indexes = [index for index, value in enumerate(values, 1)
                       if value is not None and (group, index) in best and value == best[(group, index)]]
            if indexes:
                row["contributing_sectors"] = indexes
                contributions.append(row)
        usable = contributions
    if selected is not None:
        usable = [row for row in usable if row["rider_id"] in selected]
    for row in usable:
        row.pop("_sector_values", None)
    return {"metric": metric, "session": context, "total": len(usable), "limit": limit, "offset": offset,
            "records": usable[offset:offset + limit]}


@api.get("/api/evidence/standings")
def standings_evidence(
    season: int = Query(ge=1949, le=3000), category: str = "premier",
    actual_class: str | None = Query(default=None, alias="class"), rider: str | None = None,
    limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0),
):
    scope = selected_class(category, "cs.category")
    validate_actual_class(actual_class, category)
    filters = ["cs.season_year = ?", scope]
    params = [season]
    if actual_class is not None:
        filters.append("LOWER(REPLACE(LTRIM(RTRIM(cs.category)), N'™', N'')) = ?")
        params.append(normalize_category(actual_class))
    if rider is not None:
        filters.append("cs.rider_id = ?")
        params.append(rider)
    source = f"""
        FROM championship_standings cs JOIN riders r ON r.rider_id = cs.rider_id
        WHERE {' AND '.join(f'({item})' for item in filters)}
    """
    total = query(f"SELECT COUNT(*) AS total {source}", tuple(params))[0]["total"]
    records = query(f"""
        SELECT * FROM (
            SELECT cs.season_year AS season, cs.category, cs.rider_id, r.full_name AS rider,
                   cs.position, cs.points, cs.is_final, cs.source_url,
                   cs.constructor_id AS constructor_id, cs.constructor_name AS constructor_name,
                   ROW_NUMBER() OVER (ORDER BY cs.category, cs.position, cs.rider_id) AS evidence_row
            {source}
        ) evidence WHERE evidence_row > ? AND evidence_row <= ?
        ORDER BY evidence_row
    """, tuple([*params, offset, offset + limit]))
    for record in records:
        record.pop("evidence_row")
        record["class"] = canonical_category(record.pop("category"))
        record["category"] = category
    return {"metric": "coverage_standings", "total": total, "limit": limit, "offset": offset, "records": records}


@api.get("/api/riders/{rider_id}/enrichment")
def rider_enrichment(rider_id: str):
    return read_enrichment(rider_id)


@api.get("/api/riders/{rider_id}/portrait")
def rider_portrait(rider_id: str, season: int = Query(ge=1949, le=3000), category: str = "premier"):
    selected_class(category)
    asset = read_portrait(rider_id, season, CATEGORY_FAMILIES[category])
    if asset is None:
        return {"status": "not_collected", "portrait": None}
    return {"status": "available", "portrait": {
        "rider_id": rider_id, "season": asset["season"], "team_name": asset["team_name"],
        "credit": asset["rights"]["credit"], "source_page": asset["source_page"],
        "license": asset["rights"]["license"], "license_url": asset["rights"]["license_url"],
        "changes": asset["display_derivatives"][0]["changes"],
        "images": [{
            "url": f"/api/riders/{rider_id}/portrait/{item['width_px']}?season={season}&category={category}",
            "width": item["width_px"], "height": item["height_px"],
        } for item in sorted(asset["display_derivatives"], key=lambda row: row["width_px"])],
    }}


@api.get("/api/riders/{rider_id}/number-identity")
def rider_number_identity(rider_id: str):
    result = read_identity_number(rider_id)
    if result is None:
        return {"artwork": []}
    asset, _ = result
    return {"artwork": [{
        "season": asset["season"], "category": asset["category"], "number": asset["number"],
        "source_url": asset["source_url"],
        "url": f"/api/riders/{rider_id}/number-identity/image",
    }]}


@api.get("/api/riders/{rider_id}/number-identity/image")
def rider_number_identity_image(rider_id: str):
    result = read_identity_number(rider_id)
    if result is None:
        raise HTTPException(404, translate('No verified number identity artwork for this rider.'))
    return Response(content=result[1], media_type="image/png")


@api.get("/api/riders/{rider_id}/number-art")
def rider_number_art(rider_id: str):
    assets = list_numbers(rider_id)
    return {"artwork": [{
        "season": asset["season"], "category": asset["category"], "number": asset["number"],
        "source_url": asset["source_url"],
        "url": f'/api/riders/{rider_id}/number-art/{asset["season"]}/{asset["category"]}/{asset["number"]}',
    } for asset, _ in assets]}


@api.get("/api/riders/{rider_id}/number-art/{season}/{category}/{number}")
def rider_number_image(rider_id: str, season: int, category: str, number: int):
    if category not in ("MotoGP", "Moto2", "Moto3", "500cc", "250cc", "125cc", "350cc", "50cc", "80cc"):
        raise HTTPException(400, translate('Unsupported category.'))
    result = read_number(rider_id, season, category, number)
    if result is None:
        raise HTTPException(404, translate('No unambiguous number artwork in this scope.'))
    return Response(content=result[1], media_type="image/png")


@api.get("/api/riders/{rider_id}/portrait/{width}")
def rider_portrait_image(rider_id: str, width: int, season: int = Query(ge=1949, le=3000), category: str = "premier"):
    selected_class(category)
    asset = read_portrait(rider_id, season, CATEGORY_FAMILIES[category])
    variant = next((item for item in asset["display_derivatives"] if item["width_px"] == width), None) if asset else None
    if variant is None:
        raise HTTPException(404, translate('No approved portrait in this scope.'))
    return FileResponse(Path(__file__).parent / variant["path"], media_type="image/webp",
                        headers={"Link": f'<{variant["license_url"]}>; rel="license"'})


@api.get("/api/events")
def events(season: int = Query(ge=1949, le=3000), category: str = "premier"):
    scope = selected_class(category)
    rows = query(f"""
        SELECT e.event_id, e.short_name, e.event_name, e.circuit_name, e.circuit_place,
               e.country_name, e.date_end
        FROM events e WHERE e.season_year = ? AND EXISTS (
            SELECT 1 FROM sessions s WHERE s.event_id = e.event_id AND {scope}
                AND s.status = 'FINISHED' AND (EXISTS (
                    SELECT 1 FROM dbo.vw_effective_classifications c WHERE c.session_id = s.session_id
                ) OR EXISTS (SELECT 1 FROM laps l WHERE l.session_id = s.session_id))
        ) ORDER BY e.date_end, e.short_name
    """, (season,))
    for row in rows:
        row["circuit_key"] = event_circuit_key(row["circuit_name"], row["circuit_place"])
        row["completion_status"] = event_completion_status(season, row["event_id"])
    return rows


@api.get("/api/events/{event_id}/sessions")
def sessions(event_id: str, category: str = "premier"):
    scope = selected_class(category)
    if not query("SELECT event_id FROM events WHERE event_id = ?", (event_id,)):
        raise HTTPException(404, translate('Grand Prix not found.'))
    rows = query(f"""
        SELECT s.session_id, s.event_id, s.category, s.session_type, s.session_number, s.session_label, s.session_date,
               s.weather, s.air_temp, s.ground_temp
        FROM sessions s WHERE s.event_id = ? AND {scope}
            AND s.status = 'FINISHED' AND (EXISTS (
                SELECT 1 FROM dbo.vw_effective_classifications c WHERE c.session_id = s.session_id
            ) OR EXISTS (SELECT 1 FROM laps l WHERE l.session_id = s.session_id))
        ORDER BY s.session_date, s.session_number
    """, (event_id,))
    for row in rows:
        row["class"] = canonical_category(row["category"])
    return rows


@api.get("/api/championship")
def championship(season: int = Query(ge=1949, le=3000), category: str = "premier"):
    scope = selected_class(category)
    standings_scope = selected_class(category, "cs.category")
    raw_official_rows = query(f"""
            SELECT cs.position, cs.rider_id, r.full_name AS rider, r.number,
                   cs.points, cs.constructor_name AS constructor, cs.source_url, cs.is_final,
                   cs.season_year AS season, cs.category, cs.constructor_id AS constructor_id,
                   cs.constructor_name AS constructor_name, cs.source_json AS source_json
            FROM championship_standings cs JOIN riders r ON r.rider_id = cs.rider_id
            WHERE cs.season_year = ? AND {standings_scope}
                  {"AND cs.is_final = 1" if season < 1990 else ""}
            ORDER BY cs.position
        """, (season,))
    lifecycles = lifecycle_for_standings(raw_official_rows)
    matching_lifecycles = [status for (year, source_category), status in lifecycles.items()
                          if year == season and rider_category(source_category) == category]
    lifecycle = matching_lifecycles[0] if len(lifecycles) == len(matching_lifecycles) == 1 else {"status": "unknown", "evidence": None}
    official_rows = [public_standing(row) for row in raw_official_rows]
    inconsistent = official_points_inconsistent([
        (row["position"], float(row["points"])) for row in official_rows
    ])
    points_warning = (
        translate('Supplied official point totals require source verification: points do not follow official ranks. Period scoring or source discrepancies may explain this.')
        if inconsistent else None
    )
    if season < 1990:
        data = build_championship([], season, category)
        official_rows, correction = corrected_standings(official_rows, season, category)
        first_points = float(official_rows[0]["points"]) if official_rows else 0
        data["standings"] = [{
            **row, "points": float(row["points"]),
            "gap": None if inconsistent else first_points - float(row["points"]),
            "team": None, "wins": None, "podiums": None, "series": [],
        } for row in official_rows]
        data["standings_source"] = "official"
        data["official_points_inconsistent"] = inconsistent
        data["points_warning"] = points_warning
        data["points_correction"] = {**correction, "note": translate(correction["note"])} if correction else None
        data["season_activity"] = season_activity_status(season)
        data["lifecycle"] = lifecycle
        data["is_final"] = lifecycle["status"] == "official_final"
        data["story"] = season_story(data)
        if not data["standings"]:
            data["coverage"] = championship_coverage(season, category)
        return data
    rows = championship_race_rows(season, category)
    data = build_championship([row for row in rows if row["rider_id"] is not None], season, category)
    data["standings_source"] = "computed"
    data["is_final"] = False
    data["season_activity"] = season_activity_status(season)
    data["lifecycle"] = lifecycle
    if official_rows:
        first_points = float(official_rows[0]["points"])
        imported = {row["rider_id"]: row for row in data["standings"]}
        data["standings"] = [{
            **row, "points": float(row["points"]),
            "gap": None if inconsistent else first_points - float(row["points"]),
            "team": None,
            "number": imported.get(row["rider_id"], {}).get("number", row["number"]),
            "wins": imported.get(row["rider_id"], {}).get("wins"),
            "podiums": imported.get(row["rider_id"], {}).get("podiums"),
            "series": [],
        } for row in official_rows]
        data["standings_source"] = "official"
        data["is_final"] = lifecycle["status"] == "official_final"
        data["official_points_inconsistent"] = inconsistent
        data["points_warning"] = points_warning
        if inconsistent:
            data["comeback"] = None
    data["contender_points"] = contender_points_history(rows, data["standings"])
    data["leading_pair"] = leading_pair_history(data["contender_points"])
    data["story"] = season_story(data)
    if not data["standings"]:
        data["coverage"] = championship_coverage(season, category)
    return data


def championship_source_records(rows, metric, riders=None, through=None):
    """Use the same raw rows and ordering as the selected chart, not a proxy cohort."""
    sessions = declared_race_part_sessions(rows) if metric == "cumulative" else list(championship_sessions(
        [row for row in rows if row["rider_id"] is not None]).values())
    if through is not None:
        index = next((index for index, session in enumerate(sessions) if session["session_id"] == through), None)
        if index is None:
            raise HTTPException(404, translate('Session not found.'))
        sessions = sessions[:index + 1]
    records = []
    for session in sessions:
        source = session["rows"]
        scoring_gp = session["type"] == "RAC" and any(float(row["points"] or 0) > 0 for row in source)
        selected = source if riders is None else [row for row in source if row["rider_id"] in riders]
        if metric == "cumulative" and riders is not None:
            present = {row["rider_id"] for row in selected}
            selected = [*selected, *({**source[0], "rider_id": rid, "rider": rid,
                                     "points": None, "position": None, "source_kind": None,
                                     "source_url": None, "raw_points": None, "review_kind": None,
                                     "classification_status": None, "missing": True}
                                    for rid in riders if rid not in present)]
        for row in sorted(selected, key=lambda row: row["rider_id"] or ""):
            if row["rider_id"] is None:
                continue
            if metric == "gp_wins" and not (scoring_gp and row["position"] == 1):
                continue
            if metric == "gp_other_podiums" and not (scoring_gp and row["position"] in (2, 3)):
                continue
            score = row["points"]
            available = score is not None and math.isfinite(float(score))
            records.append({
                "id": f'{session["session_id"]}:{row["rider_id"]}',
                "kind": "missing-classification" if row.get("missing") else "classification",
                "session_id": session["session_id"], "event_id": session["event_id"],
                "label": session["label"], "session_type": session["type"],
                "class": canonical_category(row["actual_category"]),
                "rider_id": row["rider_id"], "rider": row["rider"],
                "position": row["position"], "points": score,
                "status": row.get("classification_status"), "source_kind": row.get("source_kind"),
                "source_url": row.get("source_url"),
                "raw_points": row.get("raw_points"), "review_kind": row.get("review_kind"),
                "contributes": available if metric == "cumulative" else True,
                "missing_score": not available,
                "legacy_zero": metric in {"race_points", "legacy_curve"} and score is None,
                "derived": False,
            })
    return records


@api.get("/api/championship/source-evidence")
def championship_source_evidence(
    metric: str, season: int = Query(ge=1949, le=3000), category: str = "premier",
    riders: str | None = None, through: str | None = None,
    limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0),
):
    metrics = {"standings", "standings_and_wins", "race_points", "legacy_curve", "cumulative", "gp_wins", "gp_other_podiums",
               "coverage_classifications", "coverage_laps", "coverage_with", "coverage_without"}
    if metric not in metrics:
        raise HTTPException(422, translate('Unsupported classification evidence metric.'))
    if through is not None and metric not in {"legacy_curve", "cumulative"}:
        raise HTTPException(422, translate('Unsupported classification evidence metric.'))
    scope = selected_class(category)
    rider_ids = None if riders is None else list(dict.fromkeys(rid for rid in riders.split(",") if rid))
    if rider_ids is not None and len(rider_ids) > 100:
        raise HTTPException(422, translate('Unsupported classification evidence metric.'))
    if rider_ids:
        found = query(f"SELECT rider_id FROM riders WHERE rider_id IN ({','.join('?' for _ in rider_ids)})", tuple(rider_ids))
        if {row["rider_id"] for row in found} != set(rider_ids):
            raise HTTPException(404, translate('Rider not found.'))
    if metric.startswith("coverage_"):
        if riders is not None or through is not None:
            raise HTTPException(422, translate('Unsupported classification evidence metric.'))
        joins, fields, extra_filter, row_order = "", "", "", ""
        if metric in {"coverage_with", "coverage_without"}:
            extra_filter = f"""AND {'NOT ' if metric == 'coverage_without' else ''}EXISTS (
                SELECT 1 FROM dbo.vw_effective_classifications c WHERE c.session_id = s.session_id
            )"""
        elif metric == "coverage_classifications":
            joins = """JOIN dbo.vw_effective_classifications c ON c.session_id = s.session_id
                       JOIN riders r ON r.rider_id = c.rider_id"""
            fields = "c.rider_id, r.full_name AS rider, c.points, c.position, c.source_kind,"
            row_order = ", c.rider_id"
        else:
            joins = "JOIN laps l ON l.session_id = s.session_id JOIN riders r ON r.rider_id = l.rider_id"
            fields = "l.rider_id, r.full_name AS rider, l.lap_number, l.lap_time,"
            row_order = ", l.rider_id, l.lap_number"
        source = f"""
            FROM sessions s JOIN events e ON e.event_id = s.event_id {joins}
            WHERE e.season_year = ? AND {scope} AND s.status = 'FINISHED' {extra_filter}
        """
        total = query(f"SELECT COUNT(*) AS total {source}", (season,))[0]["total"]
        records = query(f"""
            SELECT * FROM (
                SELECT s.session_id, s.event_id, s.category, s.session_label, {fields}
                       ROW_NUMBER() OVER (ORDER BY e.date_end, s.session_date, s.session_id{row_order}) AS evidence_row
                {source}
            ) evidence WHERE evidence_row > ? AND evidence_row <= ?
            ORDER BY evidence_row
        """, (season, offset, offset + limit))
        for record in records:
            record.pop("evidence_row")
            record["class"] = canonical_category(record.pop("category"))
            record["label"] = record.pop("session_label")
            record["kind"] = "session" if metric in {"coverage_with", "coverage_without"} else (
                "lap" if metric == "coverage_laps" else "classification")
            record["id"] = record["session_id"] if record["kind"] == "session" else (
                f'{record["session_id"]}:{record["rider_id"]}:{record.get("lap_number", "")}')
            record["derived"], record["contributes"] = False, True
    else:
        if metric in {"standings", "standings_and_wins"}:
            raw = query(f"""
                SELECT cs.rider_id, r.full_name AS rider, cs.position, cs.points, cs.category,
                       cs.source_url, cs.is_final
                FROM championship_standings cs JOIN riders r ON r.rider_id=cs.rider_id
                WHERE cs.season_year=? AND {selected_class(category, "cs.category")}
                      {"AND cs.is_final=1" if season < 1990 else ""}
                ORDER BY cs.position,cs.rider_id
            """, (season,))
            if raw:
                corrected, _ = corrected_standings([dict(row) for row in raw], season, category)
                records = [{**row, "id": f'{season}:{row["category"]}:{row["rider_id"]}',
                            "kind": "standing", "class": canonical_category(row["category"]),
                            "raw_points": original["points"], "derived": row["points"] != original["points"],
                            "contributes": True}
                           for row, original in zip(corrected, raw)
                           if rider_ids is None or row["rider_id"] in rider_ids]
            else:
                records = championship_source_records(championship_race_rows(season, category), "race_points", rider_ids)
            if metric == "standings_and_wins":
                wins = championship_source_records(championship_race_rows(season, category), "gp_wins", rider_ids)
                records.extend({**row, "id": f'win:{row["id"]}', "kind": "gp-win"} for row in wins)
        else:
            if season < 1990:
                raise HTTPException(422, translate('Unsupported classification evidence metric.'))
            records = championship_source_records(championship_race_rows(season, category), metric, rider_ids, through)
        total = len(records)
        records = records[offset:offset + limit]
    return {"metric": metric, "season": season, "category": category, "through": through,
            "derived": metric in {"standings", "legacy_curve", "cumulative", "race_points"},
            "total": total, "limit": limit, "offset": offset, "records": records}


def championship_coverage(season: int, category: str) -> dict:
    scope = selected_class(category)
    return query(f"""
        WITH scoped_sessions AS (
            SELECT s.session_id FROM sessions s
            JOIN events e ON e.event_id = s.event_id
            WHERE e.season_year = ? AND {scope} AND s.status = 'FINISHED'
        )
        SELECT
            (SELECT COUNT(*) FROM scoped_sessions) AS sessions,
            (SELECT COUNT(*) FROM scoped_sessions s WHERE EXISTS (
                SELECT 1 FROM dbo.vw_effective_classifications c WHERE c.session_id = s.session_id
            )) AS classified_sessions,
            (SELECT COUNT(*) FROM dbo.vw_effective_classifications c
             JOIN scoped_sessions s ON s.session_id = c.session_id) AS classification_rows,
            (SELECT COUNT(*) FROM laps l
             JOIN scoped_sessions s ON s.session_id = l.session_id) AS lap_rows
    """, (season,))[0]


@api.get("/api/sessions/{session_id}/analysis")
def analysis(session_id: str, category: str = "premier"):
    scope = selected_class(category)
    metadata = query(f"""
        SELECT s.session_id, s.session_label, s.session_type, s.session_date,
               s.weather, s.air_temp, s.ground_temp, e.event_id, e.short_name,
               e.event_name, e.circuit_name, e.circuit_place, e.country_name, e.season_year, s.category,
               s.session_number
        FROM sessions s JOIN events e ON e.event_id = s.event_id
        WHERE s.session_id = ? AND {scope}
    """, (session_id,))
    if not metadata:
        raise HTTPException(404, translate('Session not found.'))
    metadata[0]["class"] = canonical_category(metadata[0]["category"])
    metadata[0]["circuit_key"] = event_circuit_key(metadata[0]["circuit_name"], metadata[0]["circuit_place"])
    results = query("""
        SELECT c.*, r.full_name AS rider, COALESCE(c.rider_number, r.number) AS number,
               t.team_name AS team, COALESCE(c.constructor_name, t.constructor) AS constructor
        FROM dbo.vw_effective_classifications c JOIN riders r ON r.rider_id = c.rider_id
        JOIN sessions s ON s.session_id = c.session_id
        JOIN events e ON e.event_id = s.event_id
        LEFT JOIN teams t ON t.team_id = c.team_id AND t.season_year = e.season_year
        WHERE c.session_id = ?
        ORDER BY CASE WHEN c.position IS NULL THEN 1 ELSE 0 END, c.position, r.full_name
    """, (session_id,))
    laps = query("""
        SELECT l.rider_id, r.full_name AS rider, COALESCE(c.rider_number, r.number) AS number, l.lap_number,
               l.lap_time, l.t1, l.t2, l.t3, l.t4, l.speed_kmh,
               l.is_pit, l.run_number, l.front_tyre, l.rear_tyre
        FROM laps l JOIN riders r ON r.rider_id = l.rider_id
        LEFT JOIN dbo.vw_effective_classifications c ON c.session_id = l.session_id AND c.rider_id = l.rider_id
        WHERE l.session_id = ? ORDER BY r.full_name, l.lap_number
    """, (session_id,))
    for lap in laps:
        lap["lap_seconds"] = seconds(lap["lap_time"])
        lap["sectors"] = [seconds(lap[key]) for key in ["t1", "t2", "t3", "t4"]]
    for result in results:
        result["best_lap_seconds"] = seconds(result["best_lap_time"])
    add_finish_gaps(metadata[0]["session_type"], results)
    return {"session": metadata[0], "results": results, "laps": laps}


def add_finish_gaps(session_type: str, results: list[dict]) -> None:
    """Compare supported elapsed race times, never heterogeneous source gap text."""
    winners = [row for row in results if row["position"] == 1]
    winner = winners[0] if len(winners) == 1 else None

    def elapsed(row):
        # This legacy column holds the raw source duration string, not milliseconds.
        raw = row.get("time_ms")
        if not isinstance(raw, str) or not re.fullmatch(r"\d+:[0-5]\d\.\d{3}", raw):
            return None
        return seconds(raw)

    def finished(row):
        laps = row.get("total_laps")
        return row.get("status") == "INSTND" and isinstance(laps, int) and not isinstance(laps, bool) and laps > 0

    winner_time = elapsed(winner) if winner and finished(winner) else None
    if winner and str(winner.get("gap_first") or "").strip().removeprefix("+") not in ("", "0.000"):
        winner_time = None
    for row in results:
        gap = None
        if session_type not in ("RAC", "SPR"):
            reason = translate('Not a race or Sprint.')
        elif winner_time is None:
            reason = translate('A unique classified P1 with supported elapsed time is unavailable.')
        elif not isinstance(row["position"], int) or row["position"] < 1 or sum(item["position"] == row["position"] for item in results) != 1:
            reason = translate('A unique classification rank is unavailable.')
        elif not finished(row):
            reason = translate('A classified finish and positive completed lap count are required.')
        elif row["total_laps"] != winner["total_laps"]:
            reason = translate('Different completed lap count; not comparable on this time scale.')
        elif (recorded := elapsed(row)) is None:
            reason = translate('Supported elapsed race time is unavailable.')
        elif (difference := round(recorded - winner_time, 3)) < 0:
            reason = translate('Elapsed time conflicts with classification order.')
        else:
            source_gap = str(row.get("gap_first") or "").strip().removeprefix("+")
            # Compare the source label literally; never turn lap/penalty/status text into seconds.
            if source_gap and source_gap != f"{difference:.3f}":
                reason = translate('Source gap differs from the elapsed-time comparison or has another basis.')
            else:
                gap, reason = difference, None
        row["finish_gap_seconds"] = gap
        row["finish_gap_reason"] = reason


app.include_router(api)
app.include_router(api, prefix="/paddock")


@app.get("/paddock", include_in_schema=False)
def paddock_redirect(request: Request):
    suffix = f"?{request.url.query}" if request.url.query else ""
    return RedirectResponse(f"/paddock/{suffix}", status_code=308)


web_dist = Path(os.environ.get("MOTOGP_WEB_DIST", Path(__file__).parent / "preview-web" / "dist"))
if web_dist.is_dir():
    app.mount("/paddock", StaticFiles(directory=web_dist, html=True), name="paddock")
    app.mount("/", StaticFiles(directory=web_dist, html=True), name="web")
