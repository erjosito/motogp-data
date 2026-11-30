"""Review and apply championship-only corrections, never rewrite race results."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import re

import pdfplumber
import requests

from sql_connection import connect_to_sql


BASE = "https://api.motogp.pulselive.com/motogp/v1/results"
SEASON = "ba354746-c4da-4dc8-8b8e-776fcc43287d"
CATEGORY = "549640b8-fd9c-4245-acfd-60e4bc38b25c"
PART1 = "42524195-5588-43df-8f55-c1f4e47114d6"
PART2 = "9548e609-0db9-4b5e-9c7b-15a0af06dff8"
NON_STARTS = {
    "c1bad4c9-e356-43c3-9be3-ce573104c405": (
        "dd721fb5-4fee-409d-b976-5b49aa76363a", "Baldassarri"),
    "22f5fd5b-79d7-432e-bc69-002f68b4226e": (
        "d0535341-f028-4138-818b-dfbe1185b854", "Luthi"),
}
MIGRATION = Path(__file__).parent / "migrations" / "20261130_01_championship_scoring.sql"


def digest(content):
    return hashlib.sha256(content).hexdigest()


def pdf_text(content):
    with pdfplumber.open(io.BytesIO(content)) as document:
        return "\n".join(page.extract_text() or "" for page in document.pages)


def standings_line(text, surname):
    matches = [line for line in text.splitlines()
               if re.match(rf"^\d+ {re.escape(surname.upper())} ", line)]
    if len(matches) > 1:
        raise ValueError(f"Ambiguous official standings for {surname}")
    return matches[0].split() if matches else None


def matrix_scores(text, surname, round_count):
    line = standings_line(text, surname)
    if line is None:
        raise ValueError(f"Missing final PDF standings for {surname}")
    tokens = line[-round_count:]
    if any(token != "-" and not token.isdigit() for token in tokens):
        raise ValueError(f"Unrecognized championship matrix for {surname}")
    # A dash is zero championship points here, not a classification or DNS inference.
    return [0 if token == "-" else int(token) for token in tokens]


def verify_rounds(races, standings, evidence):
    """Compare every GP endpoint to both the final matrix and that round's PDF."""
    if len(standings) < 8:
        raise ValueError("Official standings do not contain eight contenders")
    scoring = [race for race in races if race["session"]["id"] != PART1]
    if len(scoring) != 18 or len({race["event"]["id"] for race in scoring}) != 18:
        raise ValueError("Expected exactly 18 distinct 2016 Moto2 scoring weekends")
    if {race["session"]["id"] for race in races if race["event"]["short_name"] == "ITA"} != {PART1, PART2}:
        raise ValueError("Mugello race-part identities changed")
    final = evidence[scoring[-1]["session"]["id"]]["world_standing"]["text"]
    matrix, totals, endpoints = {}, {}, []
    for rider in standings[:8]:
        rid = rider["rider"]["id"]
        surname = rider["rider"]["full_name"].split()[-1]
        matrix[rid] = matrix_scores(final, surname, 18)
        totals[rid] = 0
        if sum(matrix[rid]) != rider["points"]:
            raise ValueError(f"Official final API/PDF disagreement for {surname}")
    for index, race in enumerate(scoring):
        sid = race["session"]["id"]
        rows = {row["rider"]["id"]: row for row in race["classification"]}
        for rider in standings[:8]:
            rid = rider["rider"]["id"]
            surname = rider["rider"]["full_name"].split()[-1]
            row = rows.get(rid)
            if row is None and NON_STARTS.get(sid, (None,))[0] != rid:
                raise ValueError(f"Unreviewed missing classification: {sid}/{rid}")
            score = row["points"] if row else 0
            if score != matrix[rid][index]:
                raise ValueError(f"Race API/final PDF matrix disagreement: {sid}/{rid}")
            totals[rid] += score
            line = standings_line(evidence[sid]["world_standing"]["text"], surname)
            # Rank, surname, given name, nation, total points.
            if (line is None and totals[rid] != 0) or (line is not None and int(line[4]) != totals[rid]):
                raise ValueError(f"Round PDF cumulative disagreement: {sid}/{rid}")
        endpoints.append({"session_id": sid, "event": race["event"]["short_name"],
                          "points": dict(totals)})
    return endpoints


def collect():
    documents = {}

    def get(url, params=None):
        response = requests.get(url, params=params, timeout=60)
        response.raise_for_status()
        documents[response.url] = {"sha256": digest(response.content)}
        return response

    events = get(f"{BASE}/events", {"seasonUuid": SEASON, "isFinished": "true"}).json()
    events = sorted((event for event in events if not event.get("test")),
                    key=lambda event: event["date_start"])
    standings = get(f"{BASE}/standings", {"seasonUuid": SEASON, "categoryUuid": CATEGORY}).json()
    standings = standings["classification"] if isinstance(standings, dict) else standings
    races, evidence, qualifying = [], {}, {}
    for event in events:
        sessions = get(f"{BASE}/sessions", {"eventUuid": event["id"], "categoryUuid": CATEGORY}).json()
        for session in sessions:
            if session["type"] not in ("RAC", "QP"):
                continue
            classification = get(f"{BASE}/session/{session['id']}/classification").json()["classification"]
            if session["type"] == "QP":
                qualifying[event["id"]] = classification
                continue
            if session["status"] != "FINISHED":
                raise ValueError("Official race is not finished")
            races.append({"event": event, "session": session, "classification": classification})
            files = {}
            for kind in ("classification", "world_standing", "grid"):
                url = session["session_files"][kind]["url"]
                response = get(url)
                files[kind] = {"url": url, "sha256": digest(response.content),
                               "text": pdf_text(response.content)}
            evidence[session["id"]] = files
    races.sort(key=lambda race: (race["event"]["date_start"], race["session"]["date"]))
    if len(races) != 19:
        raise ValueError("Expected 19 finished race parts")
    endpoints = verify_rounds(races, standings, evidence)
    reviews = []
    for race in races:
        sid = race["session"]["id"]
        if sid == PART1:
            if "Race PART 1" not in evidence[sid]["classification"]["text"] or \
                    "Classification after 3 laps" not in evidence[sid]["classification"]["text"]:
                raise ValueError("Abandoned Mugello part evidence changed")
            for row in race["classification"]:
                reviews.append({
                    "session_id": sid, "rider_id": row["rider"]["id"],
                    "review_kind": "non-scoring-part", "points": 0,
                    "evidence_url": evidence[sid]["world_standing"]["url"],
                    "evidence_hash": evidence[sid]["world_standing"]["sha256"],
                    "review_note": "Red-flagged Mugello PART 1 after 3 laps; only RAC2 "
                                   "scores in the official per-GP championship matrix.",
                    "original_api": row,
                })
        if sid in NON_STARTS:
            rid, surname = NON_STARTS[sid]
            prior = [row for row in qualifying[race["event"]["id"]] if row["rider"]["id"] == rid]
            if len(prior) != 1 or any(row["rider"]["id"] == rid for row in race["classification"]):
                raise ValueError("Reviewed non-start identity/classification changed")
            if "Official Starting Grid" not in evidence[sid]["grid"]["text"] or \
                    "Classification after" not in evidence[sid]["classification"]["text"]:
                raise ValueError("Non-start evidence PDFs could not be read")
            if surname.upper() in evidence[sid]["grid"]["text"] or \
                    surname.upper() in evidence[sid]["classification"]["text"]:
                raise ValueError("Reviewed withdrawn rider appears in official race grid/results")
            reviews.append({
                "session_id": sid, "rider_id": rid, "review_kind": "confirmed-non-start",
                "points": 0, "evidence_url": evidence[sid]["grid"]["url"],
                "evidence_hash": evidence[sid]["grid"]["sha256"],
                "review_note": "Reviewed withdrawal: qualified in this event, excluded from the "
                               "official race-day grid and classification; final per-GP "
                               "championship matrix confirms zero points. Not an inferred finish.",
                "original_api": None, "qualifying_identity": prior[0],
            })
    # Retain factual source payloads and hashes, not copies of copyrighted PDF text.
    return {"reviews": reviews, "races": races, "endpoints": endpoints,
            "standings": standings, "documents": documents,
            "evidence": {sid: {kind: {k: v for k, v in doc.items() if k != "text"}
                               for kind, doc in files.items()} for sid, files in evidence.items()}}


def database_endpoints(conn, rider_ids):
    rows = conn.execute("""
        SELECT s.session_id,e.event_id,c.rider_id,c.points
        FROM dbo.vw_championship_classifications c
        JOIN sessions s ON s.session_id=c.session_id JOIN events e ON e.event_id=s.event_id
        WHERE e.season_year=2016 AND REPLACE(s.category,N'™',N'')='Moto2'
          AND s.session_type='RAC' AND s.status='FINISHED'
        ORDER BY e.date_start,s.session_date,s.session_id
    """).fetchall()
    totals = dict.fromkeys(rider_ids, 0)
    results = {}
    for sid, event, rid, points in rows:
        if rid in totals:
            if points is None:
                raise ValueError(f"Database retains unknown contender score: {sid}/{rid}")
            totals[rid] += points
        results[event] = dict(totals)
    return list(results.values())


def persist(conn, audit):
    """Atomic, idempotent reviews with raw database snapshots and source evidence."""
    try:
        conn.execute(MIGRATION.read_text(encoding="utf-8"))
        for review in audit["reviews"]:
            sid, rid = review["session_id"], review["rider_id"]
            scope = conn.execute("""
                SELECT e.season_year,REPLACE(s.category,N'™',N''),s.session_type
                FROM sessions s JOIN events e ON e.event_id=s.event_id WHERE s.session_id=?
            """, sid).fetchone()
            if tuple(scope or ()) != (2016, "Moto2", "RAC"):
                raise ValueError(f"Unexpected database session scope: {sid}")
            cursor = conn.execute("SELECT * FROM classifications WHERE session_id=? AND rider_id=?", sid, rid)
            row = cursor.fetchone()
            raw = dict(zip((column[0] for column in cursor.description), row)) if row else None
            original = review["original_api"]
            if (original is None and raw is not None) or (original is not None and
                    (raw is None or raw["position"] != original["position"] or raw["points"] != original["points"])):
                raise ValueError(f"Database differs from reviewed raw API classification: {sid}/{rid}")
            current = conn.execute("""
                SELECT review_kind,evidence_hash FROM championship_score_reviews
                WHERE session_id=? AND rider_id=?
            """, sid, rid).fetchone()
            if current:
                if tuple(current) != (review["review_kind"], review["evidence_hash"]):
                    raise ValueError("Existing review differs; explicit re-review required")
                continue
            payload = json.dumps({
                **review, "original_database": raw,
                "evidence": audit["evidence"][sid], "documents": audit["documents"],
                "verified_gp_endpoints": audit["endpoints"],
            }, default=str, sort_keys=True)
            conn.execute("""
                INSERT INTO championship_score_reviews
                    (session_id,rider_id,review_kind,points,evidence_url,evidence_hash,review_note,source_payload)
                VALUES (?,?,?,?,?,?,?,?)
            """, sid, rid, review["review_kind"], 0, review["evidence_url"],
                         review["evidence_hash"], review["review_note"], payload)
        actual = database_endpoints(conn, list(audit["endpoints"][-1]["points"]))
        if actual != [endpoint["points"] for endpoint in audit["endpoints"]]:
            raise ValueError("Database GP endpoints differ from independently verified official PDFs")
        conn.execute("""
            IF NOT EXISTS (SELECT 1 FROM schema_migrations WHERE version=?)
            INSERT INTO schema_migrations(version) VALUES (?)
        """, MIGRATION.stem, MIGRATION.stem)
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="Source-backed audit JSON path")
    parser.add_argument("--apply", action="store_true", help="Apply verified championship-only SQL reviews")
    parser.add_argument("--odbc-driver", default="ODBC Driver 18 for SQL Server",
                        choices=("ODBC Driver 17 for SQL Server", "ODBC Driver 18 for SQL Server"))
    args = parser.parse_args()
    audit = collect()
    args.output.write_text(json.dumps(audit, indent=2, ensure_ascii=True), encoding="utf-8")
    if args.apply:
        conn = connect_to_sql(driver=args.odbc_driver)
        try:
            persist(conn, audit)
        finally:
            conn.close()
    print(json.dumps({"applied": args.apply, "review_count": len(audit["reviews"]),
                      "verified_gp_count": len(audit["endpoints"]),
                      "final_points": audit["endpoints"][-1]["points"]}, indent=2))


if __name__ == "__main__":
    main()
