import unittest

import pandas as pd

from classic_championship_evidence import championship_contributors


class ChampionshipEvidenceTests(unittest.TestCase):
    def inputs(self):
        parents = pd.DataFrame([
            ("g1", "POR", "2026-03-01", "Shared Name", "a", 25, 2),
            ("g2", "POR", "2026-03-01", "Shared Name", "b", 12, 1),
            ("g3", "USA", "2026-04-01", "Other", "c", -1, 1),
        ], columns=["championship_input_group_id", "short_name", "date_end",
                    "rider", "rider_id", "race_pts", "source_count"])
        rows = pd.DataFrame([
            dict(championship_input_group_id=group, event_id=event, season_year=2026, category="MotoGP",
                 session_id=session, session_type=kind, rider_id=identity, rider=name, points=points,
                 status="opaque", session_status="CANCELLED", source_kind="external")
            for group, event, session, kind, identity, name, points in [
                ("g1", "por", "por-race", "RAC", "a", "Shared Name", 25),
                ("g1", "por", "por-sprint", "SPR", "a", "Shared Name", 0),
                ("g2", "por", "por-race", "RAC", "b", "Shared Name", 12),
                ("g3", "usa", "usa-restarted", "RAC", "c", "Other", -1),
            ]
        ])
        return rows, parents

    def test_complete_groups_preserve_zero_negative_colliding_names_and_raw_metadata(self):
        rows, parents = self.inputs()
        result = championship_contributors(rows, parents)
        pd.testing.assert_frame_equal(result["records"], rows)
        points = result["rider_points"].set_index("rider")
        self.assertEqual(points.loc["Shared Name", "points"], 37)
        self.assertEqual(points.loc["Shared Name", "rider_ids"], ["a", "b"])
        self.assertEqual(points.loc["Other", "points"], -1)
        self.assertEqual(result["rider_ids"], ["a", "b", "c"])

    def test_missing_zero_rows_wrong_identity_and_unavailable_scores_block_evidence(self):
        rows, parents = self.inputs()
        with self.assertRaisesRegex(ValueError, "COUNT"):
            championship_contributors(rows[rows["points"].ne(0)], parents)
        with self.assertRaisesRegex(ValueError, "rider identity"):
            championship_contributors(rows.assign(rider_id=["foreign", "a", "b", "c"]), parents)
        with self.assertRaisesRegex(ValueError, "finite"):
            championship_contributors(rows.assign(points=[None, 0, 12, -1]), parents)
        with self.assertRaisesRegex(ValueError, "duplicate source"):
            championship_contributors(pd.concat([rows, rows.iloc[:1]]), parents)


if __name__ == "__main__":
    unittest.main()
