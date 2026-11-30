import unittest

import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal

from archive_analytics import complete_points
from classic_constructor_evidence import constructor_contributors


class ConstructorEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.rows = pd.DataFrame([
            ("g1", "e1", 2026, "MotoGP", "r1", "RAC", "id1", "Alice", 25.0, "Maker", None),
            ("g1", "e1", 2026, "MotoGP", "s1", "SPR", "id2", "ALICE ", 12.0, "maker ", None),
            ("g1", "e2", 2026, "MotoGP", "r2", "RAC", "id2", "alice", 0.0, "maker ", None),
            ("g2", "e2", 2026, "MotoGP", "r2", "RAC", "id3", None, 0.0, "Maker", None),
            ("g3", "e2", 2026, "MotoGP", "s2", "SPR", "id4", "Bob", 5.0, "MAKER", "fallback"),
            ("g4", "e3", 2026, "MotoGP", "r3", "RAC", "id5", "Unknown", None, "", "ignored"),
        ], columns=[
            "rider_name_group_id", "event_id", "season_year", "category", "session_id",
            "session_type", "rider_id", "rider", "points", "constructor_name", "team_constructor",
        ])
        self.parents = pd.DataFrame([
            ("g1", "bucket1", "Maker", "Alice", 37.0, 3),
            ("g2", "bucket1", "Maker", None, 0.0, 1),
            ("g3", "bucket2", "MAKER", "Bob", 5.0, 1),
            ("g4", "blank", "", "Unknown", None, 1),
        ], columns=[
            "rider_name_group_id", "constructor_group_id", "Constructor", "Rider", "Points", "source_count",
        ])

    def test_exact_parent_buckets_and_group_disclosure(self):
        source = self.rows.copy(deep=True)
        parents = self.parents.copy(deep=True)
        result = constructor_contributors(self.rows, self.parents, constructor_group_id="bucket1")
        assert_frame_equal(result["records"], self.rows.iloc[:4])
        self.assertEqual(result["rider_ids"], ["id1", "id2", "id3"])
        self.assertEqual(result["rider_groups"]["rider_ids"].tolist(), [["id1", "id2"], ["id3"]])
        expected = self.parents[self.parents["Constructor"].eq("Maker")]
        self.assertEqual(result["total_points"], complete_points(expected["Points"]))
        self.assertEqual(result["rider_count"], expected["Rider"].nunique())
        self.assertEqual(result["avg_per_rider"],
                         (pd.Series([complete_points(expected["Points"]) / len(expected)]).round(1).iloc[0]))
        self.assertEqual(result["avg_per_rider"], 18.5)
        separate = constructor_contributors(self.rows, self.parents, constructor_group_id="bucket2")
        self.assertEqual(separate["rider_ids"], ["id4"])
        self.assertEqual(separate["total_points"], 5)
        blank = constructor_contributors(self.rows, self.parents, constructor_group_id="blank")
        self.assertTrue(np.isnan(blank["total_points"]))
        self.assertTrue(np.isnan(blank["avg_per_rider"]))
        self.assertEqual(blank["records"].iloc[0]["constructor_name"], "")
        assert_frame_equal(self.rows, source)
        assert_frame_equal(self.parents, parents)

    def test_missing_points_poison_complete_constructor(self):
        rows = self.rows.copy()
        parents = self.parents.copy()
        rows.loc[0, "points"] = np.nan
        parents.loc[0, "Points"] = np.nan
        result = constructor_contributors(rows, parents, constructor_group_id="bucket1")
        self.assertTrue(np.isnan(result["total_points"]))
        self.assertTrue(np.isnan(result["avg_per_rider"]))

    def test_average_uses_pandas_rounding(self):
        rows = self.rows.copy()
        parents = self.parents.copy()
        rows.loc[0, "points"] = 2.3
        rows.loc[1, "points"] = 0.0
        parents.loc[0, "Points"] = 2.3
        result = constructor_contributors(rows, parents, constructor_group_id="bucket1")
        self.assertEqual(result["avg_per_rider"], pd.Series([2.3 / 2]).round(1).iloc[0])

    def test_missing_or_duplicate_memberships_fail(self):
        with self.assertRaisesRegex(ValueError, "COUNT"):
            constructor_contributors(self.rows.drop(index=2), self.parents, constructor_group_id="bucket1")
        with self.assertRaisesRegex(ValueError, "duplicate source"):
            constructor_contributors(pd.concat([self.rows, self.rows.iloc[[0]]]),
                                     self.parents, constructor_group_id="bucket1")
        with self.assertRaisesRegex(ValueError, "group IDs must be unique"):
            constructor_contributors(self.rows, pd.concat([self.parents, self.parents.iloc[[0]]]),
                                     constructor_group_id="bucket1")
        bad_rows = self.rows.copy()
        bad_rows.loc[0, "rider_name_group_id"] = None
        with self.assertRaisesRegex(ValueError, "cannot be null"):
            constructor_contributors(bad_rows, self.parents, constructor_group_id="bucket1")
        bad_rows.loc[0, "rider_name_group_id"] = "unmatched"
        with self.assertRaisesRegex(ValueError, "do not match"):
            constructor_contributors(bad_rows, self.parents, constructor_group_id="bucket1")

    def test_bad_values_and_inconsistent_bucket_labels_fail(self):
        bad = self.parents.copy()
        bad.loc[0, "Points"] = 36
        with self.assertRaisesRegex(ValueError, "do not match"):
            constructor_contributors(self.rows, bad, constructor_group_id="bucket1")
        bad.loc[0, "Points"] = np.nan
        with self.assertRaisesRegex(ValueError, "do not match"):
            constructor_contributors(self.rows, bad, constructor_group_id="bucket1")
        bad = self.parents.copy()
        bad.loc[2, "constructor_group_id"] = "bucket1"
        with self.assertRaisesRegex(ValueError, "one-to-one"):
            constructor_contributors(self.rows, bad, constructor_group_id="bucket1")
        with self.assertRaisesRegex(ValueError, "not present"):
            constructor_contributors(self.rows, self.parents, constructor_group_id="missing")
        with self.assertRaises(ValueError):
            constructor_contributors(self.rows.assign(session_type="Q"), self.parents,
                                     constructor_group_id="bucket1")


if __name__ == "__main__":
    unittest.main()
