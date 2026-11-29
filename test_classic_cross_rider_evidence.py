import unittest

import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal

from archive_analytics import nominal_maximum, points_efficiency
from classic_cross_rider_evidence import (
    career_efficiency_evidence, top_rider_efficiency_evidence, pilot_ranking_evidence,
)


class CrossRiderEfficiencyEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.rows = pd.DataFrame([
            ("g1", "e1", "r1", "id1", 2024, "MotoGP", "RAC", 25.0, "Rider", "live"),
            ("g1", "e1", "s1", "id2", 2024, "MotoGP", "SPR", 12.0, "RIDER", "archive"),
            ("g1", "e2", "r2", "id1", 2024, "MotoGP", "RAC", 0.0, "Rider", "live"),
            ("g1", "e1", "q1", "id3", 2024, "MotoGP", "Q", 99.0, "rider ", "live"),
        ], columns=[
            "rider_season_group_id", "event_id", "session_id", "rider_id",
            "season_year", "category", "session_type", "points", "raw_name", "source_kind",
        ])

    def parent(self, rows, points_column):
        racing = rows[rows["session_type"].isin(["RAC", "SPR"])]
        pts = racing["points"].sum(min_count=len(racing)) if len(racing) else np.nan
        return pd.DataFrame([{
            "rider_season_group_id": "g1", "season_year": 2024, "rider": "Rider",
            points_column: pts, "source_count": len(rows),
            "point_count": racing["points"].count(),
            "races": int(racing["session_type"].eq("RAC").sum()),
            "sprints": int(racing["session_type"].eq("SPR").sum()),
        }])

    def test_parent_parity_and_sql_assigned_name_membership(self):
        for helper, column, rows in (
            (top_rider_efficiency_evidence, "total_pts", self.rows.iloc[:3]),
            (career_efficiency_evidence, "pts", self.rows),
        ):
            with self.subTest(helper=helper.__name__):
                parent = self.parent(rows, column)
                before, parent_before = rows.copy(deep=True), parent.copy(deep=True)
                result = helper(rows, parent)
                maximum = float(nominal_maximum(2024, 2, 1))
                self.assertEqual(result["points"], 37)
                self.assertEqual(result["max_points"], maximum)
                self.assertEqual(result["efficiency_pct"], float(points_efficiency(37, maximum)))
                self.assertEqual(result["missing_points"], 0)
                self.assertTrue(result["efficiency_available"])
                self.assertEqual(result["name_group_rider_ids"], sorted(rows["rider_id"].unique()))
                assert_frame_equal(result["source_rows"], rows)
                assert_frame_equal(result["classification_inputs"], rows[rows["session_type"].isin(["RAC", "SPR"])])
                assert_frame_equal(rows, before)
                assert_frame_equal(parent, parent_before)

    def test_missing_race_points_and_q_only_are_preserved(self):
        rows = self.rows.copy()
        rows.loc[0, "points"] = np.nan
        for helper, column, selected in (
            (top_rider_efficiency_evidence, "total_pts", rows.iloc[:3]),
            (career_efficiency_evidence, "pts", rows),
        ):
            result = helper(selected, self.parent(selected, column))
            self.assertEqual(result["missing_points"], 1)
            self.assertTrue(np.isnan(result["points"]))
            self.assertEqual(result["max_points"], 62)
            self.assertFalse(result["efficiency_available"])
            self.assertTrue(pd.isna(result["classification_inputs"].iloc[0]["points"]))
        q_only = rows.iloc[[3]]
        result = career_efficiency_evidence(q_only, self.parent(q_only, "pts"))
        self.assertEqual(len(result["source_rows"]), 1)
        self.assertTrue(result["classification_inputs"].empty)
        self.assertEqual(result["name_group_rider_ids"], ["id3"])
        self.assertTrue(np.isnan(result["points"]))
        self.assertTrue(np.isnan(result["max_points"]))
        self.assertFalse(result["efficiency_available"])

    def test_unsupported_scoring_and_impossible_numerator(self):
        rows = self.rows.iloc[:3].copy()
        for year in (1992, 2022):
            selected = rows.assign(season_year=year)
            parent = self.parent(selected, "total_pts").assign(season_year=year)
            result = top_rider_efficiency_evidence(selected, parent)
            self.assertEqual(result["points"], 37)
            self.assertTrue(np.isnan(result["max_points"]))
            self.assertFalse(result["efficiency_available"])
        rows.loc[0, "points"] = 100
        result = top_rider_efficiency_evidence(rows, self.parent(rows, "total_pts"))
        self.assertEqual(result["points"], 112)
        self.assertEqual(result["max_points"], 62)
        self.assertFalse(result["efficiency_available"])
        rows.loc[0, "points"] = -20
        rows.loc[1, "points"] = 0
        result = top_rider_efficiency_evidence(rows, self.parent(rows, "total_pts"))
        self.assertEqual(result["points"], -20)
        self.assertFalse(result["efficiency_available"])

    def test_zero_is_scored_and_pre_1993_races_are_unsupported(self):
        rows = self.rows.iloc[[2]].copy()
        result = top_rider_efficiency_evidence(rows, self.parent(rows, "total_pts"))
        self.assertEqual(result["points"], 0)
        self.assertEqual(result["efficiency_pct"], 0)
        self.assertTrue(result["efficiency_available"])
        historical = rows.assign(season_year=1992)
        parent = self.parent(historical, "total_pts").assign(season_year=1992)
        result = top_rider_efficiency_evidence(historical, parent)
        self.assertEqual(result["points"], 0)
        self.assertTrue(np.isnan(result["max_points"]))
        self.assertFalse(result["efficiency_available"])

    def test_invalid_or_partial_membership_is_rejected(self):
        rows = self.rows.copy()
        parent = self.parent(rows, "pts")
        for broken, message in (
            (rows.iloc[1:], "membership count"),
            (pd.concat([rows, rows.iloc[[0]]]), "duplicate source"),
            (rows.assign(rider_season_group_id="other"), "SQL group"),
            (rows.assign(season_year=2023), "seasons"),
            (rows.assign(session_type="FP"), "session types"),
            (rows.assign(rider_id=None), "identities"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                career_efficiency_evidence(broken, parent)
        for column, value, message in (
            ("source_count", 3, "membership count"),
            ("point_count", 2, "point count"),
            ("races", 1, "session counts"),
            ("pts", 36, "SQL points"),
        ):
            with self.subTest(column=column), self.assertRaisesRegex(ValueError, message):
                career_efficiency_evidence(rows, parent.assign(**{column: value}))
        rows.loc[0, "points"] = np.nan
        parent = self.parent(rows, "pts").assign(pts=12)
        with self.assertRaisesRegex(ValueError, "must be NULL"):
            career_efficiency_evidence(rows, parent)
        with self.assertRaisesRegex(ValueError, "session types"):
            top_rider_efficiency_evidence(self.rows, self.parent(self.rows, "total_pts"))


class PilotRankingEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.rows = pd.DataFrame([
            ("fp", "fp-only", 2024, "FP", None, 1, 1000, "INSTND"),
            ("race", "a", 2025, "RAC", None, 1, 25, "INSTND"),
            ("dnf", "b", 2025, "RAC", None, 5, 10, "OUTSTND"),
            ("dns", "a", 2026, "RAC", None, None, 0, "NOTSTARTED"),
            ("other", "a", 2026, "RAC", None, 2, 20, "UNMAPPED"),
            ("sprint", "b", 2026, "SPR", None, 1, 12, "INSTND"),
            ("q-win", "q-only", 2026, "Q", 2, 1, 999, "INSTND"),
            ("q-other", "q-other", 2026, "Q", 2, 2, None, "INSTND"),
        ], columns=["session_id", "rider_id", "season_year", "session_type",
                    "session_number", "position", "points", "status"]).assign(
            rider_group_id="g", event_id="e", category="MotoGP", raw_alias="ALICE ",
        )
        self.titles = pd.DataFrame([dict(
            rider_group_id="g", season_year=2025, category="MotoGP", rider_id="title-only",
            nationality="IT", is_final=True, position=1, source_url="stored-source",
        )])
        self.parent = pd.DataFrame([dict(
            rider_group_id="g", rider="Alice", nationality="ES", source_count=8, point_count=5,
            race_starts=4, sprint_starts=1, race_wins=1, sprint_wins=1, race_podiums=2,
            sprint_podiums=1, qualifying_entries=2, poles=1, race_finishes=1, dnfs=1,
            seasons=3, first_year=2024, last_year=2026, championships=1,
            total_pts=67, max_pts=112, pts_pct=59.8, win_pct=25.0, podium_pct=50.0, finish_pct=25.0,
        )])

    def test_complete_membership_keeps_all_types_rate_denominators_and_separate_titles(self):
        before, title_before = self.rows.copy(deep=True), self.titles.copy(deep=True)
        result = pilot_ranking_evidence(self.rows, self.titles, self.parent, 2013)
        self.assertEqual(len(result["metric_inputs"]["total_pts"]), 5)
        self.assertEqual(set(result["metric_inputs"]["total_wins"]["session_id"]), {"race", "sprint"})
        self.assertEqual(len(result["metric_inputs"]["finish_pct"]), 4)
        self.assertEqual(len(result["metric_inputs"]["poles"]), 2)
        self.assertEqual(result["metric_inputs"]["poles"]["pole_input"].tolist(), [True, False])
        self.assertEqual(len(result["metric_inputs"]["pts_pct"]), 8)
        self.assertEqual(result["source_rows"].loc[result["source_rows"]["first_year_input"], "session_id"].tolist(), ["fp"])
        self.assertFalse(result["source_rows"].iloc[0]["points_input"])
        self.assertIn("title-only", result["rider_ids"])
        self.assertIn("fp-only", result["rider_ids"])
        assert_frame_equal(result["title_rows"], self.titles)
        assert_frame_equal(self.rows, before)
        assert_frame_equal(self.titles, title_before)

    def test_null_points_and_original_first_year_maximum_stay_unavailable(self):
        rows = self.rows.copy()
        rows.loc[1, "points"] = None
        parent = self.parent.assign(point_count=4, total_pts=np.nan, pts_pct=np.nan)
        result = pilot_ranking_evidence(rows, self.titles, parent, 2013)
        self.assertTrue(result["metric_inputs"]["total_pts"]["points"].isna().any())
        rows["season_year"] = rows["season_year"].replace(2024, 1992)
        parent = parent.assign(first_year=1992, max_pts=np.nan)
        pilot_ranking_evidence(rows, self.titles, parent, 2013)
        with self.assertRaisesRegex(ValueError, "max_pts"):
            pilot_ranking_evidence(rows, self.titles, parent.assign(max_pts=112), 2013)
        rows = self.rows[self.rows["session_type"].eq("FP")]
        parent = self.parent.assign(
            source_count=1, point_count=0, race_starts=0, sprint_starts=0, race_wins=0,
            sprint_wins=0, race_podiums=0, sprint_podiums=0, qualifying_entries=0, poles=np.nan,
            race_finishes=0, dnfs=0, seasons=1, last_year=2024, total_pts=np.nan,
            max_pts=np.nan, pts_pct=np.nan, win_pct=0.0, podium_pct=0.0, finish_pct=0.0,
        )
        result = pilot_ranking_evidence(rows, self.titles, parent, 2013)
        self.assertTrue(result["metric_inputs"]["total_pts"].empty)
        self.assertTrue(result["metric_inputs"]["poles"].empty)

    def test_partial_wrong_group_duplicate_and_parent_mismatches_are_rejected(self):
        for rows, titles, parent, message in (
            (self.rows.iloc[1:], self.titles, self.parent, "membership count"),
            (self.rows.assign(rider_group_id="other"), self.titles, self.parent, "SQL group"),
            (pd.concat([self.rows, self.rows.iloc[[0]]]), self.titles, self.parent, "duplicate"),
            (self.rows, self.titles.iloc[:0], self.parent, "title inputs"),
            (self.rows, self.titles.assign(is_final=False), self.parent, "title inputs"),
            (self.rows, self.titles, self.parent.assign(total_pts=66), "total_pts"),
            (self.rows, self.titles, self.parent.assign(race_finishes=3), "race_finishes"),
        ):
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                pilot_ranking_evidence(rows, titles, parent, 2013)
        pilot_ranking_evidence(self.rows, self.titles.iloc[:0], self.parent.assign(championships=0), 2013)


if __name__ == "__main__":
    unittest.main()
