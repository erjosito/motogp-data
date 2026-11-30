import unittest

import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal

from classic_reliability_evidence import dnf_source_evidence, reliability_contributors


class ClassicReliabilityEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.rows = pd.DataFrame([
            ("e1", 2024, "MotoGP", "r1", "RAC", "id2", "Same", "INSTND", None, "CANCELLED", "live"),
            ("e2", 2024, "MotoGP", "r2", "RAC", "id1", "Same", "OUTSTND", 0, "FINISHED", "archive"),
            ("e3", 2025, "MotoGP", "r3", "RAC", "id1", "Same", "NOTFINISHFIRST", None, "FINISHED", None),
            ("e4", 2025, "MotoGP", "r4", "RAC", "id2", "Same", "NOTSTARTED", None, "FINISHED", "live"),
            ("e5", 2025, "MotoGP", "r5", "RAC", "id1", "Same", "FINISHEDTHRUPITS", None, "FINISHED", "live"),
            ("e6", 2025, "MotoGP", "r6", "RAC", "id1", "Same", "DISQUALIFIED", None, "FINISHED", "live"),
            ("e7", 2025, "MotoGP", "r7", "RAC", "id1", "Same", None, None, "FINISHED", "live"),
            ("e8", 2025, "MotoGP", "r8", "RAC", "id1", "Same", "UNKNOWN", None, "FINISHED", "live"),
            ("e9", 2025, "MotoGP", "s1", "SPR", "id1", "Same", "INSTND", 12, "FINISHED", "live"),
            ("e9", 2025, "MotoGP", "r9", "RAC", "id3", "Other Rider", "INSTND", 25, "FINISHED", "live"),
        ], columns=[
            "event_id", "season_year", "category", "session_id", "session_type",
            "rider_id", "rider", "status", "points", "session_status", "source_kind",
        ])

    def test_literal_parent_counts_and_record_filters(self):
        status_map = {
            "INSTND": "Finished", "OUTSTND": "DNF",
            "NOTFINISHFIRST": "DNF Lap 1", "NOTSTARTED": "DNS",
        }
        original = self.rows.copy(deep=True)
        for years in ([], [2024], [2025], [2024, 2025]):
            for rider in ("Same", "Other Rider", "Absent"):
                selected = self.rows[
                    self.rows["season_year"].isin(years) & self.rows["session_type"].eq("RAC")
                    & self.rows["rider"].eq(rider)
                ]
                grouped = selected.groupby(["rider", "status"], dropna=False).size().reset_index(name="cnt")
                grouped["outcome"] = grouped["status"].map(status_map).fillna("Other")
                count = int(grouped["cnt"].sum())
                finished = int(grouped.loc[grouped["outcome"].eq("Finished"), "cnt"].sum())
                chart = grouped[grouped["outcome"].ne("Other")]
                for outcome in (None, "Finished", "DNF", "DNF Lap 1", "DNS", "Other"):
                    with self.subTest(years=years, rider=rider, outcome=outcome):
                        result = reliability_contributors(self.rows, seasons=years, rider=rider, outcome=outcome)
                        outcomes = selected["status"].map(status_map).fillna("Other")
                        expected = selected if outcome is None else selected[outcomes.eq(outcome)]
                        assert_frame_equal(result["records"], expected)
                        self.assertEqual(result["race_count"], count)
                        self.assertEqual(result["finished_count"], finished)
                        if count:
                            expected_pct = (pd.Series([finished]) / count * 100).round(1).iloc[0]
                            self.assertEqual(result["finish_pct"], expected_pct)
                        else:
                            self.assertTrue(np.isnan(result["finish_pct"]))
                        self.assertEqual(result["chart_count"], int(chart["cnt"].sum()))
                        self.assertEqual(result["chart_dnf_count"], int(chart.loc[
                            chart["outcome"].isin(["DNF", "DNF Lap 1", "DNS"]), "cnt"
                        ].sum()))
                        self.assertEqual(result["summary_eligible"], count >= 3)
                        self.assertEqual(result["chart_eligible"], chart["cnt"].sum() >= 3)
                        self.assertEqual(result["name_group_rider_ids"], sorted(selected["rider_id"].unique()))
        assert_frame_equal(self.rows, original)

    def test_asymmetric_eligibility_and_name_collisions(self):
        result = reliability_contributors(self.rows, seasons=[2025], rider="Same", outcome="Other")
        self.assertEqual((result["race_count"], result["chart_count"], result["chart_dnf_count"]), (6, 2, 2))
        self.assertTrue(result["summary_eligible"])
        self.assertFalse(result["chart_eligible"])
        self.assertEqual(result["name_group_rider_ids"], ["id1", "id2"])
        self.assertEqual(result["records"]["status"].tolist(), ["FINISHEDTHRUPITS", "DISQUALIFIED", None, "UNKNOWN"])

    def test_pandas_rounding_at_boundary(self):
        row = self.rows.iloc[[0]]
        rows = pd.concat([row] * 2000, ignore_index=True)
        rows.loc[23:, "status"] = "OUTSTND"
        result = reliability_contributors(rows, seasons=[2024], rider="Same", outcome=None)
        self.assertEqual(result["finish_pct"], (pd.Series([23]) / 2000 * 100).round(1).iloc[0])

    def test_invalid_inputs(self):
        args = dict(seasons=[2024], rider="Same", outcome=None)
        for key, value in [
            ("seasons", "2024"), ("seasons", [True]), ("seasons", [2024.0]),
            ("rider", ""), ("rider", None), ("outcome", "DNF lap 1"), ("outcome", pd.NA),
        ]:
            with self.subTest(key=key, value=value), self.assertRaises((TypeError, ValueError)):
                reliability_contributors(self.rows, **{**args, key: value})
        with self.assertRaises(TypeError):
            reliability_contributors([], **args)
        with self.assertRaises(ValueError):
            reliability_contributors(self.rows.drop(columns="status"), **args)
        with self.assertRaises(ValueError):
            reliability_contributors(pd.concat([self.rows, self.rows[["status"]]], axis=1), **args)
        missing_id = self.rows.copy()
        missing_id.loc[0, "rider_id"] = None
        with self.assertRaises(ValueError):
            reliability_contributors(missing_id, **args)

    def test_dnf_sources_preserve_both_denominators_and_unknown_outcomes(self):
        rows = self.rows[self.rows["session_type"].eq("RAC")].copy()
        sessions = rows.drop_duplicates("session_id")[["season_year", "session_id", "session_type"]]
        sessions = pd.concat([sessions, pd.DataFrame([
            dict(season_year=2025, session_id="no-classification", session_type="RAC"),
        ])], ignore_index=True)
        counts = rows.groupby(["season_year", "status"], dropna=False).size().reset_index(name="cnt")
        result = dnf_source_evidence(rows, sessions, counts, 8, year=2025)
        self.assertEqual(result["classification_count"], 7)
        self.assertEqual(result["non_finished_count"], 6)
        self.assertEqual(result["retirement_count"], 1)
        self.assertEqual(result["non_finished_pct"], 85.7)
        self.assertEqual(result["retirements_per_session"], 0.12)
        self.assertTrue(result["classifications"]["points"].isna().iloc[:6].all())
        self.assertFalse(result["sessions"].set_index("session_id").loc["no-classification", "has_classification_input"])

    def test_dnf_sources_reject_changed_counts_or_duplicate_session_denominators(self):
        rows = self.rows[self.rows["session_type"].eq("RAC")].copy()
        sessions = rows.drop_duplicates("session_id")[["season_year", "session_id", "session_type"]]
        counts = rows.groupby(["season_year", "status"], dropna=False).size().reset_index(name="cnt")
        changed = rows.copy()
        changed.loc[changed["session_id"].eq("r3"), "status"] = "NOTSTARTED"
        with self.assertRaisesRegex(ValueError, "classification counts"):
            dnf_source_evidence(changed, sessions, counts, 7, year=2025)
        duplicated = pd.concat([sessions, sessions[sessions["session_id"].eq("r3")]], ignore_index=True)
        with self.assertRaisesRegex(ValueError, "unique"):
            dnf_source_evidence(rows, duplicated, counts, 8, year=2025)


if __name__ == "__main__":
    unittest.main()
