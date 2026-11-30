from decimal import Decimal
import unittest
from unittest.mock import Mock, patch

import repair_championship_scores as repair
import test_repair_2016_moto2 as initial_repair_tests


class MatrixReviewTests(unittest.TestCase):
    def rider(self, position=1, name="Jake Dixon", points=Decimal("18.5")):
        return {"position": position, "points": points,
                "rider": {"id": "rider", "full_name": name}}

    def test_fractional_scores_are_read_from_matrix_not_position_scale(self):
        text = "Points Leader Previous QAT THA VAL\n1 DIXON Jake GBR 18.5 0 0 5 6.5 7"
        calendar = repair.matrix_calendar(text, ["QAT", "THA", "VAL"])
        self.assertEqual(repair.matrix_rider(text, self.rider(), calendar),
                         {"QAT": Decimal(5), "THA": Decimal("6.5"), "VAL": Decimal(7)})

    def test_joined_legacy_columns_aliases_and_zero_unrun_round_are_validated(self):
        self.assertEqual(repair.matrix_calendar("Rider Nation Points JPNBRAMOTVAL",
                                               ["JPN", "RIO", "PAC", "VAL"]),
                         ["JPN", "RIO", "PAC", "VAL"])
        self.assertEqual(repair.matrix_calendar("Points Leader Previous QAT SPA ANC VAL",
                                               ["SPA", "ANC", "VAL"]),
                         ["QAT", "SPA", "ANC", "VAL"])
        with self.assertRaises(ValueError):
            repair.matrix_calendar("Points Leader QAT ANC SPA VAL", ["SPA", "ANC", "VAL"])

    def test_identity_and_matrix_sum_must_match_independent_official_total(self):
        for text in ("1 DIXON Jake GBR 18.5 5 6.5 8",
                     "1 OTHER Jake GBR 18.5 5 6.5 7",
                     "1 DIXON Jake GBR 19.5 5 6.5 7",
                     "1 DIXON Jake GBR 18.5 5 missing 7"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                repair.matrix_rider(text, self.rider(), ["QAT", "THA", "VAL"])
        self.assertEqual(repair.matrix_rider("1 DIXON Jake GBR 18.5 5 6.5 7",
                                            self.rider(), ["QAT", "THA", "VAL"])["THA"],
                         Decimal("6.5"))

    def test_verification_rejects_partial_or_incorrect_persisted_scoring(self):
        audit = {"scopes": [{
            "season": 2022, "category": "Moto2", "missing": [],
            "expected_gp_scores": [{"event_id": "event", "session_id": "final",
                                    "points": {"rider": "6.5"}}],
        }]}
        with patch.object(repair, "records", return_value=[
                {"event_id": "event", "rider_id": "rider", "points": 13}]):
            with self.assertRaises(ValueError):
                repair.verify(Mock(), audit)
        with patch.object(repair, "records", return_value=[
                {"event_id": "event", "rider_id": "rider", "points": 6.5}]):
            repair.verify(Mock(), audit)


class NumericScoreOverlayTests(unittest.TestCase):
    setUp = initial_repair_tests.ChampionshipReviewTests.setUp
    raw = initial_repair_tests.ChampionshipReviewTests.raw

    def test_corrected_fractional_scores_do_not_change_race_positions_status_or_timings(self):
        self.raw("shortened", "rider", 13, position=4)
        before = self.db.execute("SELECT * FROM dbo.vw_effective_classifications").fetchall()
        self.db.execute("""
            INSERT INTO dbo.championship_score_reviews VALUES
                ('shortened','rider','corrected-score',6.5,'https://resources.motogp.com/matrix.pdf')
        """)
        result = self.db.execute("""
            SELECT position,points,raw_points,status,total_laps,best_lap_time,source_kind,review_kind
            FROM dbo.vw_championship_classifications
        """).fetchone()
        self.assertEqual(result, (4, 6.5, 13, "INSTND", 3, "1:52.000",
                                  "official-reviewed", "corrected-score"))
        self.assertEqual(before, self.db.execute("SELECT * FROM dbo.vw_effective_classifications").fetchall())

    def test_upgrade_and_reapplied_base_view_keep_fractional_scores_and_source_fields(self):
        self.raw("shortened", "rider", 13, position=4)
        self.db.execute("""
            INSERT INTO dbo.championship_score_reviews VALUES
                ('shortened','rider','corrected-score',6.5,'https://resources.motogp.com/matrix.pdf')
        """)
        for migration in (repair.MIGRATION, initial_repair_tests.repair.MIGRATION):
            sql = migration.read_text(encoding="utf-8")
            body = sql.split("EXEC(N'", 1)[1].rsplit("');", 1)[0].replace("''", "'")
            self.db.execute("DROP VIEW dbo.vw_championship_classifications")
            self.db.execute(body.replace("CREATE OR ALTER VIEW", "CREATE VIEW"))
            cursor = self.db.execute("SELECT * FROM dbo.vw_championship_classifications")
            row = dict(zip([column[0] for column in cursor.description], cursor.fetchone()))
            self.assertEqual((row["points"], row["raw_points"], row["review_kind"]),
                             (6.5, 13, "corrected-score"))
            self.assertEqual(row["source_url"], "https://resources.motogp.com/matrix.pdf")

    def test_numeric_review_cannot_create_an_absent_classification_or_dns(self):
        self.db.execute("""
            INSERT INTO dbo.championship_score_reviews VALUES
                ('absent','rider','corrected-score',0,'https://resources.motogp.com/matrix.pdf')
        """)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM dbo.vw_championship_classifications").fetchone()[0], 0)
        self.assertEqual(self.db.execute("SELECT COUNT(*) FROM dbo.vw_effective_classifications").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
