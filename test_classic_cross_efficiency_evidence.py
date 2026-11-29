import unittest

import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal

from archive_analytics import nominal_maximum, points_efficiency
from classic_cross_efficiency_evidence import cross_efficiency_evidence


class CrossEfficiencyEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.rows = pd.DataFrame([
            ("g1", "e1", "r1", "a", 2026, "MotoGP", "RAC", 25.0, "INSTND"),
            ("g1", "e1", "s1", "b", 2026, "MotoGP", "SPR", 12.0, "NOTSTARTED"),
            ("g2", "e2", "r2", "c", 2026, "MotoGP", "RAC", 0.0, "OUTSTND"),
            ("g3", "e3", "r3", "d", 2026, "MotoGP", "RAC", 20.0, "INSTND"),
            ("g4", "e4", "r4", "e", 2026, "MotoGP", "RAC", 10.0, "INSTND"),
        ], columns=[
            "rider_season_group_id", "event_id", "session_id", "rider_id", "season_year",
            "category", "session_type", "points", "status",
        ])
        self.conc = pd.DataFrame([
            ("g1", 2026, "Alice", 37.0, 1, 1, 2, 2),
            ("g2", 2026, "Bob", 0.0, 1, 0, 1, 1),
            ("g3", 2026, "Cara", 20.0, 1, 0, 1, 1),
            ("g4", 2026, "Other", 10.0, 1, 0, 1, 1),
        ], columns=[
            "rider_season_group_id", "season_year", "rider", "pts", "races",
            "sprints", "source_count", "point_count",
        ])
        self.official = pd.DataFrame([
            ("champion-id", "Alice", 400.0, True),
            ("c", "Cara", 350.0, True),
            ("b", "Bob", 300.0, True),
            ("e", "Other", 250.0, True),
        ], columns=["rider_id", "rider", "points", "is_final"])

    def run_evidence(self, rows=None, conc=None, official=None, **kwargs):
        return cross_efficiency_evidence(
            self.rows if rows is None else rows,
            self.conc if conc is None else conc,
            self.official if official is None else official,
            season=kwargs.get("season", 2026), needs_verification=kwargs.get("needs_verification", False),
        )

    def test_literal_parent_parity_and_traceable_groups(self):
        rows_before, conc_before, official_before = self.rows.copy(), self.conc.copy(), self.official.copy()
        result = self.run_evidence()
        grp = self.conc.copy()
        grp["max_pts"] = nominal_maximum(grp["season_year"], grp["races"], grp["sprints"])
        top = self.official.head(3).rename(columns={"points": "official_pts"}).merge(
            grp, on="rider", how="left"
        )
        efficiencies = pd.Series(points_efficiency(top["pts"], top["max_pts"]))
        self.assertTrue(result["eligible"])
        self.assertEqual(result["champion_points"], 400)
        self.assertEqual(result["champion_pct"], efficiencies.iloc[0])
        self.assertEqual(result["top3_avg_pct"], efficiencies.mean())
        self.assertEqual(result["rider_efficiencies"]["name_group_rider_ids"].tolist(),
                         [["a", "b"], ["d"], ["c"]])
        self.assertEqual(result["classification_inputs"]["rider_id"].tolist(), ["a", "b", "c", "d"])
        self.assertEqual(result["rider_efficiencies"].iloc[0]["rider_id"], "champion-id")
        self.assertNotIn("champion-id", result["rider_efficiencies"].iloc[0]["name_group_rider_ids"])
        assert_frame_equal(self.rows, rows_before)
        assert_frame_equal(self.conc, conc_before)
        assert_frame_equal(self.official, official_before)

    def test_missing_match_and_ineligible_standings_are_not_finality_proof(self):
        official = self.official.copy()
        official.loc[1, "rider"] = "Unmatched"
        result = self.run_evidence(official=official)
        self.assertTrue(np.isnan(result["top3_avg_pct"]))
        self.assertFalse(result["rider_efficiencies"].iloc[1]["efficiency_available"])
        self.assertEqual(result["rider_efficiencies"].iloc[1]["name_group_rider_ids"], [])
        self.assertFalse(self.run_evidence(needs_verification=True)["eligible"])
        official["is_final"] = False
        self.assertFalse(self.run_evidence(official=official)["eligible"])
        self.assertFalse(self.run_evidence(official=self.official.iloc[:0])["eligible"])
        self.assertTrue(np.isnan(self.run_evidence(official=self.official.iloc[:2])["top3_avg_pct"]))

    def test_scoring_system_and_invalid_numerator_match_parent(self):
        rows = self.rows.assign(season_year=2022)
        conc = self.conc.assign(season_year=2022)
        result = self.run_evidence(rows=rows, conc=conc, season=2022)
        self.assertTrue(np.isnan(result["champion_max"]))
        self.assertTrue(np.isnan(result["champion_pct"]))
        self.assertTrue(np.isnan(result["top3_avg_pct"]))
        rows = self.rows.copy()
        conc = self.conc.copy()
        rows.loc[0, "points"] = 100
        conc.loc[0, "pts"] = 112
        result = self.run_evidence(rows=rows, conc=conc)
        self.assertTrue(np.isnan(result["champion_pct"]))
        self.assertFalse(result["rider_efficiencies"].iloc[0]["efficiency_available"])
        result = self.run_evidence(rows=self.rows.assign(season_year=2023),
                                   conc=self.conc.assign(season_year=2023), season=2023)
        self.assertEqual(result["champion_pct"], 100)

    def test_unmatched_null_parent_rider_label_is_retained(self):
        conc = self.conc.copy()
        conc.loc[3, "rider"] = None
        result = self.run_evidence(conc=conc)
        self.assertTrue(result["eligible"])
        self.assertEqual(len(result["classification_inputs"]), 4)

    def test_invalid_or_incomplete_memberships_fail(self):
        with self.assertRaisesRegex(ValueError, "COUNT"):
            self.run_evidence(rows=self.rows.drop(index=1))
        with self.assertRaisesRegex(ValueError, "duplicate source"):
            self.run_evidence(rows=pd.concat([self.rows, self.rows.iloc[[0]]]))
        rows = self.rows.copy()
        rows.loc[0, "rider_season_group_id"] = None
        with self.assertRaisesRegex(ValueError, "cannot be null"):
            self.run_evidence(rows=rows)
        rows = self.rows.copy()
        rows.loc[0, "points"] = None
        with self.assertRaisesRegex(ValueError, "HAVING"):
            self.run_evidence(rows=rows)
        conc = self.conc.copy()
        conc.loc[0, "sprints"] = 0
        with self.assertRaisesRegex(ValueError, "session counts"):
            self.run_evidence(conc=conc)
        conc = self.conc.copy()
        conc.loc[0, "pts"] = 36
        with self.assertRaisesRegex(ValueError, "SQL points"):
            self.run_evidence(conc=conc)
        with self.assertRaises(ValueError):
            self.run_evidence(season=1992)


if __name__ == "__main__":
    unittest.main()
