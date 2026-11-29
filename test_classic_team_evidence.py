import unittest

import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal

from classic_team_evidence import team_contributors


class TeamEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.rows = pd.DataFrame([
            ("g1", "e1", 2026, "MotoGP", "rac1", "RAC", "id1", "Alice", 25.0, "Team", "t1"),
            ("g1", "e1", 2026, "MotoGP", "spr1", "SPR", "id2", "ALICE ", 12.0, "team ", "t2"),
            ("g2", "e2", 2026, "MotoGP", "rac2", "RAC", "id3", None, 2.5, "Team", "t1"),
            ("g3", "e2", 2026, "MotoGP", "spr2", "SPR", "id1", "Alice", 5.0, "TEAM", "t3"),
            ("g4", "e3", 2026, "MotoGP", "rac3", "RAC", "id4", "Bob", 3.0, None, None),
            ("g5", "e3", 2026, "MotoGP", "spr3", "SPR", "id5", None, 1.0, None, None),
        ], columns=[
            "team_rider_group_id", "event_id", "season_year", "category", "session_id",
            "session_type", "rider_id", "rider", "points", "team_name", "team_id",
        ])
        self.parents = pd.DataFrame([
            ("g1", "b1", "Team", "Alice", 37.0, 2),
            ("g2", "b1", "Team", None, 2.5, 1),
            ("g3", "b2", "TEAM", "Alice", 5.0, 1),
            ("g4", None, None, "Bob", 3.0, 1),
            ("g5", None, None, None, 1.0, 1),
        ], columns=[
            "team_rider_group_id", "team_bucket_id", "Team", "Rider", "Points", "source_count",
        ])

    def test_authoritative_groups_exact_buckets_and_metadata(self):
        source, parents = self.rows.copy(deep=True), self.parents.copy(deep=True)
        totals = self.parents.groupby("Team")["Points"].sum().sort_values(ascending=False)
        for bucket, label, indices, identities in (
            ("b1", "Team", [0, 1, 2], ["id1", "id2", "id3"]),
            ("b2", "TEAM", [3], ["id1"]),
        ):
            result = team_contributors(self.rows, self.parents, team_bucket_id=bucket)
            assert_frame_equal(result["records"], self.rows.iloc[indices])
            self.assertEqual(result["team_total_points"], totals.loc[label])
            self.assertEqual(result["rider_ids"], identities)
        result = team_contributors(self.rows, self.parents, team_bucket_id="b1")
        self.assertEqual(result["rider_groups"]["rider_ids"].tolist(), [["id1", "id2"], ["id3"]])
        assert_frame_equal(result["rider_groups"].drop(columns="rider_ids"), self.parents.iloc[:2])
        self.assertTrue(pd.isna(result["rider_groups"].iloc[1]["Rider"]))
        assert_frame_equal(self.rows, source)
        assert_frame_equal(self.parents, parents)
        with self.assertRaisesRegex(ValueError, "not present"):
            team_contributors(self.rows, self.parents, team_bucket_id="missing")
        with self.assertRaisesRegex(ValueError, "non-empty"):
            team_contributors(self.rows, self.parents, team_bucket_id=None)

    def test_full_membership_counts_and_sums_including_null_teams(self):
        cases = [
            (self.rows.drop(index=1), self.parents, "COUNT"),
            (self.rows.drop(index=5), self.parents, "groups do not match"),
            (self.rows, self.parents.drop(index=4), "groups do not match"),
            (self.rows, self.parents.assign(Points=[37, 2.5, 5, 3, 2]), "points do not match"),
            (self.rows, self.parents.assign(source_count=[1, 1, 1, 1, 1]), "COUNT"),
        ]
        for rows, parents, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                team_contributors(rows, parents, team_bucket_id="b1")
        for count in (None, True, 1.5, 0):
            parents = self.parents.astype({"source_count": object})
            parents.loc[0, "source_count"] = count
            with self.subTest(count=count), self.assertRaisesRegex(ValueError, "positive integers"):
                team_contributors(self.rows, parents, team_bucket_id="b1")

    def test_duplicate_or_ambiguous_membership(self):
        cases = [
            (pd.concat([self.rows, self.rows.iloc[[0]]]), self.parents, "duplicate source"),
            (self.rows, pd.concat([self.parents, self.parents.iloc[[0]]]), "IDs must be unique"),
            (self.rows.assign(team_rider_group_id="unknown"), self.parents, "groups do not match"),
            (self.rows.assign(team_rider_group_id=None), self.parents, "non-empty strings"),
        ]
        for rows, parents, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                team_contributors(rows, parents, team_bucket_id="b1")
        for index, column, value, message in (
            (2, "team_bucket_id", "b1", "one-to-one"),
            (1, "team_bucket_id", "b3", "one-to-one"),
            (3, "team_bucket_id", "null-team", "NULL Team"),
            (0, "team_bucket_id", None, "non-empty"),
            (1, "Rider", "Alice", "duplicate parent"),
        ):
            parents = self.parents.copy()
            parents.loc[index, column] = value
            with self.subTest(column=column, value=value), self.assertRaisesRegex(ValueError, message):
                team_contributors(self.rows, parents, team_bucket_id="b1")

    def test_invalid_positive_points_and_scope(self):
        for frame_name, column in (("rows", "points"), ("parents", "Points")):
            for value in (None, np.nan, np.inf, -np.inf, 0, -1, True, "25", 1j):
                rows, parents = self.rows.copy(), self.parents.copy()
                frame = rows if frame_name == "rows" else parents
                frame[column] = frame[column].astype(object)
                frame.loc[4, column] = value
                with self.subTest(frame=frame_name, value=value):
                    with self.assertRaisesRegex(ValueError, "finite positive numeric"):
                        team_contributors(rows, parents, team_bucket_id="b1")
        for column, value, message in (
            ("session_type", "Q", "RAC or SPR"),
            ("season_year", None, "selected season"),
            ("season_year", 2025, "selected season"),
            ("session_id", None, "identities cannot be null"),
            ("rider_id", None, "identities cannot be null"),
            ("rider_id", "", "non-empty strings"),
        ):
            rows = self.rows.copy()
            rows.loc[4, column] = value
            with self.subTest(column=column, value=value), self.assertRaisesRegex(ValueError, message):
                team_contributors(rows, self.parents, team_bucket_id="b1")

    def test_required_dataframe_shapes(self):
        for rows, parents in (
            (self.rows.drop(columns="points"), self.parents),
            (self.rows, self.parents.drop(columns="source_count")),
            (pd.concat([self.rows, self.rows[["rider"]]], axis=1), self.parents),
            (self.rows, pd.concat([self.parents, self.parents[["Team"]]], axis=1)),
        ):
            with self.assertRaisesRegex(ValueError, "unique columns"):
                team_contributors(rows, parents, team_bucket_id="b1")
        with self.assertRaises(TypeError):
            team_contributors([], self.parents, team_bucket_id="b1")


if __name__ == "__main__":
    unittest.main()
