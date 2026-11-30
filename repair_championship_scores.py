"""Repair reviewed race scores using official per-GP matrices, preserving raw archives."""

import argparse
from collections import defaultdict
from decimal import Decimal
import json
from pathlib import Path
import re
import unicodedata
from urllib.parse import parse_qs, urlparse

import requests

from repair_2016_moto2 import BASE, digest, pdf_text
from sql_connection import connect_to_sql


SCOPES = (
    (2003, "MotoGP"), (2008, "125cc"), (2012, "Moto2"), (2013, "Moto3"),
    (2016, "Moto3"), (2016, "MotoGP"), (2017, "Moto2"),
    (2020, "Moto2"), (2020, "MotoGP"), (2022, "Moto2"), (2024, "Moto3"),
)
MIGRATION = Path(__file__).parent / "migrations" / "20261130_02_reviewed_race_scores.sql"
EVENT_ALIASES = {"BRA": "RIO", "MOT": "PAC"}


def name_key(value):
    return "".join(character for character in unicodedata.normalize("NFKD", value).casefold()
                   if character.isalnum())


def matrix_calendar(text, calendar):
    """Validate exact column order, including the unrun Qatar column in 2020 MotoGP."""
    first = calendar[0]
    candidates = []
    for line in text.splitlines():
        if first not in line or not any(label in line for label in ("Points", "Previous")):
            continue
        tail = line[line.index("QAT" if "QAT" in line else first):]
        codes = re.findall(r"[A-Z]{3}", re.sub(r"\s", "", tail))
        codes = [EVENT_ALIASES.get(code, code) for code in codes]
        if codes == calendar or codes == ["QAT", *calendar]:
            candidates.append(codes)
    unique = {tuple(codes) for codes in candidates}
    if len(unique) != 1:
        raise ValueError("Official matrix columns do not match the imported GP calendar")
    return list(next(iter(unique)))


def matrix_rider(text, rider, columns):
    lines = [line.split() for line in text.splitlines()
             if re.match(rf"^{rider['position']}\s+\S", line)]
    matches = []
    names = rider["rider"]["full_name"].split()
    if name_key(names[-1]) in {"jr", "sr"}:
        names = names[:-1]
    surname = name_key(names[-1])
    for tokens in lines:
        prefix, scores = tokens[:-len(columns)], tokens[-len(columns):]
        if len(prefix) < 5 or not any(name_key(token) == surname for token in prefix[1:]):
            continue
        country = next((index for index, token in enumerate(prefix[1:], 1)
                        if re.fullmatch(r"[A-Z]{3}", token) and index + 1 < len(prefix)
                        and re.fullmatch(r"\d+(?:\.\d+)?", prefix[index + 1])), None)
        if country is None:
            continue
        if any(token != "-" and not re.fullmatch(r"\d+(?:\.\d+)?", token) for token in scores):
            raise ValueError("Official championship matrix has unreadable score cells")
        values = [Decimal(0) if token == "-" else Decimal(token) for token in scores]
        official = Decimal(str(rider["points"]))
        if Decimal(prefix[country + 1]) != official or sum(values) != official:
            raise ValueError("Official API, PDF total and per-GP matrix disagree")
        matches.append(dict(zip(columns, values)))
    if len(matches) != 1:
        raise ValueError(f"No unique official PDF identity for {rider['rider']['full_name']}")
    return matches[0]


def records(conn, sql, *params):
    cursor = conn.execute(sql, *params)
    return [dict(zip((column[0] for column in cursor.description), row))
            for row in cursor.fetchall()]


def collect(conn):
    audit = {"reviews": [], "scopes": [], "documents": {}}

    def get(url, params=None):
        response = requests.get(url, params=params, timeout=60)
        response.raise_for_status()
        audit["documents"][response.url] = digest(response.content)
        return response

    for year, category in SCOPES:
        stored = records(conn, """
            SELECT cs.*,r.full_name FROM championship_standings cs
            JOIN riders r ON r.rider_id=cs.rider_id
            WHERE cs.season_year=? AND REPLACE(cs.category,N'™',N'')=?
            ORDER BY cs.position
        """, year, category)
        if len(stored) < 8 or len({row["source_url"] for row in stored}) != 1:
            raise ValueError(f"Ambiguous official standings scope: {year}/{category}")
        api_response = get(stored[0]["source_url"])
        official = api_response.json()
        riders = official["classification"]
        stored_scores = {row["rider_id"]: (row["position"], row["points"]) for row in stored}
        source_scores = {row["rider"]["id"]: (row["position"], Decimal(str(row["points"])))
                         for row in riders}
        if len(source_scores) != len(riders) or stored_scores != source_scores:
            raise ValueError("Live official standings differ from the preserved imported standings")
        response = get(official["file"])
        final_text = pdf_text(response.content)
        final_hash = digest(response.content)
        omitted = [row for row in riders if Decimal(str(row["points"])) == 0
                   and not re.search(rf"^{row['position']}\s+", final_text, re.MULTILINE)]
        omitted_ids = {row["rider"]["id"] for row in omitted}
        riders = [row for row in riders if row["rider"]["id"] not in omitted_ids]
        # Some PDFs omit zero-total riders. Do not fabricate per-GP matrices for them.
        for rid in omitted_ids:
            if conn.execute("""
                SELECT COUNT(*) FROM dbo.vw_effective_classifications c
                JOIN sessions s ON s.session_id=c.session_id JOIN events e ON e.event_id=s.event_id
                WHERE e.season_year=? AND REPLACE(s.category,N'™',N'')=?
                    AND s.session_type='RAC' AND c.rider_id=? AND c.points>0
            """, year, category, rid).fetchone()[0]:
                raise ValueError("A zero-total rider omitted from the official matrix has recorded points")
        sessions = records(conn, """
            SELECT s.session_id,s.session_number,s.session_date,e.event_id,e.short_name,e.date_end
            FROM sessions s JOIN events e ON e.event_id=s.event_id
            WHERE e.season_year=? AND REPLACE(s.category,N'™',N'')=?
                AND s.session_type='RAC' AND s.status='FINISHED'
            ORDER BY e.date_end,s.session_date,s.session_id
        """, year, category)
        calendar = list(dict.fromkeys(session["short_name"] for session in sessions))
        if len({session["event_id"] for session in sessions}) != len(calendar):
            raise ValueError("Multiple imported GP events share one matrix column")
        columns = matrix_calendar(final_text, calendar)
        matrices = {row["rider"]["id"]: matrix_rider(final_text, row, columns) for row in riders}
        if columns != calendar and any(matrix["QAT"] != 0 for matrix in matrices.values()):
            raise ValueError("An unimported official round has nonzero contender scores")
        groups = defaultdict(list)
        for session in sessions:
            groups[session["event_id"]].append(session)
        params = parse_qs(urlparse(stored[0]["source_url"]).query)
        category_id = params["categoryUuid"][0]
        totals_before = dict.fromkeys(matrices, Decimal(0))
        totals_after = dict.fromkeys(matrices, Decimal(0))
        missing = []
        expected = []
        for event, parts in groups.items():
            source_sessions = get(f"{BASE}/sessions", {"eventUuid": event,
                                                     "categoryUuid": category_id}).json()
            source_races = [session for session in source_sessions
                            if session["type"] == "RAC" and session["status"] == "FINISHED"]
            if {session["id"] for session in source_races} != {part["session_id"] for part in parts}:
                raise ValueError("Official race parts differ from imported sessions")
            if len(parts) > 2:
                raise ValueError("Multiple restart parts require an explicit scoring review")
            final_sid = parts[-1]["session_id"]
            for index, part in enumerate(parts):
                source = next(session for session in source_races if session["id"] == part["session_id"])
                api_classification = get(f"{BASE}/session/{part['session_id']}/classification").json()
                classification_url = (source["session_files"]["classification"]["url"]
                                      or api_classification["file"])
                non_scoring = len(parts) == 2 and index == 0
                classification_hash = None
                if non_scoring:
                    if not classification_url:
                        raise ValueError(f"Abandoned-part classification PDF is unavailable: {part['session_id']}")
                    pdf_response = get(classification_url)
                    classification_text = pdf_text(pdf_response.content)
                    classification_hash = digest(pdf_response.content)
                    if not re.search(r"(?:Race\s+PART\s+1|Race\s+Part\s+1)", classification_text):
                        raise ValueError("Earlier split race is not explicitly an abandoned first part")
                official_rows = api_classification["classification"]
                official_by_id = {row["rider"]["id"]: row for row in official_rows}
                raw = records(conn, """
                    SELECT * FROM dbo.vw_effective_classifications WHERE session_id=?
                """, part["session_id"])
                raw_by_id = {row["rider_id"]: row for row in raw}
                for rid, matrix in matrices.items():
                    gp_score = matrix[part["short_name"]]
                    if rid not in raw_by_id:
                        if not non_scoring:
                            missing.append({"session_id": part["session_id"], "rider_id": rid,
                                            "official_points": str(gp_score)})
                        continue
                    row = raw_by_id[rid]
                    target = Decimal(0) if non_scoring else gp_score
                    # A matrix dash is a score, not proof of a DNS or race participation.
                    # Only existing classifications can receive corrected numeric scores.
                    if rid not in official_by_id and target != 0:
                        raise ValueError("A positively scoring imported rider is absent from the official race API")
                    before = None if row["points"] is None else Decimal(str(row["points"]))
                    if before is not None:
                        totals_before[rid] += before
                    totals_after[rid] += target
                    if before == target:
                        continue
                    audit["reviews"].append({
                        "season": year, "category": category,
                        "session_id": part["session_id"], "rider_id": rid,
                        "review_kind": "non-scoring-part" if non_scoring else "corrected-score",
                        "points": str(target), "original_effective": row,
                        "current_official_classification": official_by_id.get(rid),
                        "evidence_url": official["file"], "evidence_hash": final_hash,
                        "classification_url": classification_url,
                        "classification_hash": classification_hash,
                        "review_note": (
                            "Abandoned first race part; official final per-GP matrix awards "
                            "the championship score to the restart only." if non_scoring else
                            "Existing race entry's title points corrected to the official final "
                            "per-GP matrix; raw position, status and timings unchanged."
                        ),
                    })
            expected.append({"event_id": event, "session_id": final_sid,
                             "points": {rid: str(matrix[parts[-1]["short_name"]])
                                        for rid, matrix in matrices.items()}})
        missing_riders = {row["rider_id"] for row in missing}
        for row in riders:
            rid = row["rider"]["id"]
            if rid not in missing_riders and totals_after[rid] != Decimal(str(row["points"])):
                raise ValueError("Complete repaired scoring does not match the independent final matrix")
        audit["scopes"].append({
            "season": year, "category": category, "standings": riders,
            "standings_url": stored[0]["source_url"], "evidence_url": official["file"],
            "evidence_hash": final_hash, "calendar": columns, "expected_gp_scores": expected,
            "missing": missing, "before": {rid: str(value) for rid, value in totals_before.items()},
            "after": {rid: str(value) for rid, value in totals_after.items()},
            "omitted_zero_point_riders": sorted(omitted_ids),
        })
        print(f"Verified {year} {category}: {len(calendar)} GP columns", flush=True)
    return audit


def verify(conn, audit):
    for scope in audit["scopes"]:
        rows = records(conn, """
            SELECT e.event_id,c.rider_id,SUM(c.points) points,COUNT(c.points) known
            FROM dbo.vw_championship_classifications c
            JOIN sessions s ON s.session_id=c.session_id JOIN events e ON e.event_id=s.event_id
            WHERE e.season_year=? AND REPLACE(s.category,N'™',N'')=?
                AND s.session_type='RAC' AND s.status='FINISHED'
            GROUP BY e.event_id,c.rider_id
        """, scope["season"], scope["category"])
        actual = {(row["event_id"], row["rider_id"]): Decimal(str(row["points"]))
                  for row in rows if row["points"] is not None}
        missing = {(row["session_id"], row["rider_id"]) for row in scope["missing"]}
        for gp in scope["expected_gp_scores"]:
            for rid, score in gp["points"].items():
                if (gp["session_id"], rid) in missing:
                    continue
                if actual.get((gp["event_id"], rid)) != Decimal(score):
                    raise ValueError("Persisted GP scoring differs from the independent official matrix")


def persist(conn, audit):
    try:
        conn.execute(MIGRATION.read_text(encoding="utf-8"))
        for review in audit["reviews"]:
            sid, rid = review["session_id"], review["rider_id"]
            current = records(conn, """
                SELECT * FROM dbo.vw_effective_classifications WHERE session_id=? AND rider_id=?
            """, sid, rid)
            if len(current) != 1 or current[0] != review["original_effective"]:
                raise ValueError("Raw scoring inputs changed after review")
            scope = conn.execute("""
                SELECT e.season_year,REPLACE(s.category,N'™',N'')
                FROM sessions s JOIN events e ON e.event_id=s.event_id WHERE s.session_id=?
            """, sid).fetchone()
            if tuple(scope or ()) != (review["season"], review["category"]):
                raise ValueError("Reviewed classification changed season/class")
            existing = conn.execute("""
                SELECT review_kind,points,evidence_hash FROM championship_score_reviews
                WHERE session_id=? AND rider_id=?
            """, sid, rid).fetchone()
            wanted = (review["review_kind"], Decimal(review["points"]), review["evidence_hash"])
            if existing:
                if (existing[0], Decimal(str(existing[1])), existing[2]) != wanted:
                    raise ValueError("Existing scoring review conflicts with new evidence")
                continue
            payload = json.dumps({**review, "documents": audit["documents"]}, default=str, sort_keys=True)
            conn.execute("""
                INSERT INTO championship_score_reviews
                    (session_id,rider_id,review_kind,points,evidence_url,evidence_hash,review_note,source_payload)
                VALUES (?,?,?,?,?,?,?,?)
            """, sid, rid, review["review_kind"], Decimal(review["points"]),
                         review["evidence_url"], review["evidence_hash"], review["review_note"], payload)
        verify(conn, audit)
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
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--odbc-driver", default="ODBC Driver 18 for SQL Server",
                        choices=("ODBC Driver 17 for SQL Server", "ODBC Driver 18 for SQL Server"))
    args = parser.parse_args()
    conn = connect_to_sql(driver=args.odbc_driver)
    try:
        audit = collect(conn)
        args.output.write_text(json.dumps(audit, default=str, indent=2), encoding="utf-8")
        if args.apply:
            persist(conn, audit)
        print(json.dumps({"applied": args.apply, "review_count": len(audit["reviews"]),
                          "scopes": len(audit["scopes"]),
                          "preserved_missing_records": sum(len(scope["missing"]) for scope in audit["scopes"])},
                         indent=2))
    finally:
        conn.close()


if __name__ == "__main__":
    main()
