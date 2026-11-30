import sqlite3
import unittest
from unittest.mock import patch

import pyodbc
from fastapi.testclient import TestClient

import preview_api
import repair_2016_moto2 as repair


# Factual per-GP scores from the official Valencia worldstanding.pdf, not final-total patches.
SCORES = [
    ("Zarco", [4, 25, 16, 11, 0, 25, 25, 20, 25, 25, 5, 0, 13, 8, 20, 4, 25, 25], 7, 276),
    ("Luthi", [25, 9, 9, 10, 16, 13, 11, 0, 0, 13, 0, 25, 10, 13, 25, 25, 10, 20], 20, 234),
    ("Rins", [8, 13, 25, 16, 25, 9, 20, 10, 0, 16, 20, 9, 20, 10, 0, 0, 2, 11], 11, 214),
    ("Morbidelli", [9, 0, 2, 13, 13, 8, 5, 16, 0, 20, 8, 20, 11, 16, 16, 20, 20, 16], 4, 213),
    ("Lowes", [7, 20, 20, 25, 10, 16, 10, 13, 0, 0, 16, 0, 0, 25, 0, 0, 0, 13], 25, 175),
    ("Nakagami", [2, 7, 1, 9, 11, 7, 16, 25, 5, 9, 0, 16, 16, 11, 13, 11, 0, 10], 16, 169),
    ("Folger", [0, 16, 11, 20, 0, 1, 9, 6, 20, 0, 25, 11, 8, 6, 0, 10, 16, 8], 0, 167),
    ("Baldassarri", [0, 3, 0, 0, 0, 20, 2, 11, 11, 8, 0, 10, 25, 9, 0, 13, 13, 2], 13, 127),
]


class ChampionshipReviewTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("ATTACH DATABASE ':memory:' AS dbo")
        self.db.executescript("""
            CREATE TABLE dbo.vw_effective_classifications (
                session_id TEXT, rider_id TEXT, position INT, team_id TEXT, total_laps INT,
                time_ms TEXT, time_text TEXT, gap_first TEXT, gap_prev TEXT, best_lap_number INT,
                best_lap_time TEXT, top_speed REAL, points REAL, status TEXT,
                constructor_id TEXT, constructor_name TEXT, rider_number INT, source_kind TEXT);
            CREATE TABLE dbo.external_classifications (session_id TEXT,rider_id TEXT,candidate_id TEXT);
            CREATE TABLE dbo.external_candidates (candidate_id TEXT,evidence_url TEXT);
            CREATE TABLE dbo.championship_score_reviews (
                session_id TEXT,rider_id TEXT,review_kind TEXT,points REAL,evidence_url TEXT);
        """)
        sql = repair.MIGRATION.read_text(encoding="utf-8")
        body = sql.split("EXEC(N'", 1)[1].rsplit("');", 1)[0].replace("''", "'")
        body = body.replace("CREATE OR ALTER VIEW", "CREATE VIEW")
        self.db.execute(body)

    def raw(self, sid, rid, points, position=1):
        self.db.execute("""
            INSERT INTO dbo.vw_effective_classifications
                (session_id,rider_id,position,points,status,total_laps,best_lap_time,source_kind)
            VALUES (?,?,?,?,'INSTND',3,'1:52.000','official-api')
        """, (sid, rid, position, points))

    def review(self, sid, rid, kind):
        self.db.execute("INSERT INTO dbo.championship_score_reviews VALUES (?,?,?,0,'https://resources.motogp.com/evidence.pdf')",
                        (sid, rid, kind))

    def test_all_eight_gp_curves_match_independent_matrix_without_changing_race_inputs(self):
        standings = [{"rider_id": surname} for surname, _, _, _ in SCORES]
        dates = {}
        for index in range(18):
            sid = f"race-{index}"
            dates[sid] = (index, sid)
            for surname, scores, _, _ in SCORES:
                if (index, surname) in ((0, "Baldassarri"), (10, "Luthi")):
                    self.review(sid, surname, "confirmed-non-start")
                else:
                    self.raw(sid, surname, scores[index])
        dates[repair.PART1] = (5, "race-5")
        for surname, _, provisional, _ in SCORES:
            self.raw(repair.PART1, surname, provisional)
        before = self.db.execute("SELECT * FROM dbo.vw_effective_classifications").fetchall()
        for surname, _, _, _ in SCORES:
            self.review(repair.PART1, surname, "non-scoring-part")
        cursor = self.db.execute("SELECT * FROM dbo.vw_championship_classifications")
        rows = []
        for values in cursor.fetchall():
            row = dict(zip([column[0] for column in cursor.description], values))
            index, event = dates[row["session_id"]]
            row.update(session_type="RAC", session_label="Race", actual_category="Moto2",
                       session_date=f"2016-{index + 1:02d}-01", session_number=None,
                       event_id=event, short_name=event, date_end=f"2016-{index + 1:02d}-01",
                       event_name=event, rider=row["rider_id"], number=None, team=None,
                       constructor=None, classification_status=row["status"])
            if row["session_id"] == repair.PART1:
                row["session_date"] = "2016-06-00"
            rows.append(row)
        rows.sort(key=lambda row: (row["date_end"], row["session_date"]))
        progression = preview_api.contender_points_history(rows, standings)
        self.assertEqual(len(progression["history"]), 18)
        self.assertEqual(progression["missing_scores"], [])
        for surname, scores, _, total in SCORES:
            cumulative = 0
            for index, score in enumerate(scores):
                cumulative += score
                self.assertEqual(progression["history"][index]["points"][surname], cumulative)
            self.assertEqual(progression["history"][-1]["points"][surname], total)
        self.assertEqual(before, self.db.execute("SELECT * FROM dbo.vw_effective_classifications").fetchall())
        # No DNS is introduced into participation, starters, finishers or timing inputs.
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM dbo.vw_effective_classifications WHERE status='DNS'").fetchone()[0], 0)
        dns = [row for row in rows if row["status"] == "DNS"]
        self.assertEqual(len(dns), 2)
        self.assertTrue(all(row["position"] is None and row["total_laps"] is None and
                            row["best_lap_time"] is None for row in dns))
        part = next(row for row in rows if row["session_id"] == repair.PART1 and row["rider_id"] == "Lowes")
        self.assertEqual((part["position"], part["points"], part["raw_points"]), (1, 0, 25))
        source = preview_api.championship_source_records(rows, "cumulative", ["Lowes"])
        reviewed = next(row for row in source if row["session_id"] == repair.PART1)
        self.assertEqual(reviewed["raw_points"], 25)
        self.assertEqual(reviewed["source_kind"], "official-reviewed")
        self.assertIsNotNone(reviewed["source_url"])
        missing = preview_api.championship_source_records(rows, "cumulative", ["unknown"])[0]
        self.assertEqual(missing["kind"], "missing-classification")
        self.assertIsNone(missing["source_url"])
        self.assertIsNone(missing["raw_points"])
        self.assertIsNone(missing["review_kind"])

    def test_unreviewed_unknowns_and_new_authoritative_classifications_are_not_zeroed(self):
        self.raw("unknown", "rider", None)
        self.review("withdrawn", "rider", "confirmed-non-start")
        self.raw("withdrawn", "rider", 5, position=11)
        self.raw("other-season", "rider", 25)
        values = self.db.execute("""
            SELECT session_id,points,source_kind FROM dbo.vw_championship_classifications
            ORDER BY session_id
        """).fetchall()
        self.assertEqual(values, [("other-season", 25, "official-api"),
                                  ("unknown", None, "official-api"),
                                  ("withdrawn", 5, "official-api")])

    def test_matrix_parser_rejects_missing_ambiguous_or_non_numeric_evidence(self):
        for text in ("", "1 ZARCO Johann FRA 25 25\n2 ZARCO Johann FRA 25 25",
                     "1 ZARCO Johann FRA 25 unknown"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                repair.matrix_scores(text, "Zarco", 1)

    def test_missing_scoring_schema_is_an_explicit_error_not_a_raw_score_fallback(self):
        with patch.object(preview_api, "query", side_effect=[
                [], pyodbc.ProgrammingError("42S02", "Invalid object name vw_championship_classifications")]):
            response = TestClient(preview_api.app).get("/api/championship?season=2016&category=intermediate")
        self.assertEqual(response.status_code, 503)
        self.assertIn("detail", response.json())
        self.assertNotIn("contender_points", response.json())


if __name__ == "__main__":
    unittest.main()
