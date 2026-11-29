import unittest
from itertools import product

import numpy as np
import pandas as pd
from pandas.testing import assert_frame_equal

from classic_grid_evidence import grid_contributors


class ClassicGridEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.rows = pd.DataFrame([
            ("a", 2024, "MotoGP", "r1", "RAC", "id1", "INSTND", 1, 1, "Same", "official"),
            ("a", 2024, "MotoGP", "r1", "RAC", "id2", "OUTSTND", 2, None, "Same", None),
            ("a", 2024, "MotoGP", "s1", "SPR", "id1", "DISQUALIFIED", 1, 0, "Same", "official"),
            ("b", 2025, "Moto2", "r2", "RAC", "id2", "INSTND", 3, 2, "Same", "archive"),
            ("b", 2025, "Moto2", "r2", "RAC", "id3", "NOTFINISHFIRST", 4, None, "Other", "archive"),
            ("b", 2025, "Moto2", "r2", "RAC", "id4", "INSTND", None, 1, "Other", "archive"),
        ], columns=[
            "event_id", "season_year", "category", "session_id", "session_type",
            "rider_id", "status", "grid_pos", "finish_pos", "rider_name", "source_kind",
        ])
        self.rows["grid_pos"] = self.rows["grid_pos"].astype("Int64")
        self.rows["finish_pos"] = self.rows["finish_pos"].astype("Int64")

    def test_literal_parent_filter_parity_and_metadata(self):
        original = self.rows.copy(deep=True)
        for seasons, types, grid, finish in product(
            ([], [2024], [2025], [2024, 2025]),
            ([], ["RAC"], ["SPR"], ["RAC", "SPR"]),
            (1, 2, 4), (1, 2, 3),
        ):
            with self.subTest(seasons=seasons, types=types, grid=grid, finish=finish):
                selected = self.rows[
                    self.rows["season_year"].isin(seasons) & self.rows["session_type"].isin(types)
                ]
                starters = selected[selected["grid_pos"] <= grid]
                top = starters[starters["finish_pos"] <= finish]
                result = grid_contributors(
                    self.rows, seasons=seasons, race_types=types, max_grid=grid, max_finish=finish
                )
                assert_frame_equal(result["starters"], starters)
                assert_frame_equal(result["in_top"], top)
                self.assertEqual(result["total"], len(starters))
                self.assertEqual(result["in_top_count"], len(top))
                if len(starters):
                    self.assertEqual(result["pct"], round(len(top) / len(starters) * 100, 1))
                else:
                    self.assertTrue(np.isnan(result["pct"]))
        assert_frame_equal(self.rows, original)

    def test_preserves_distinct_ids_and_does_not_add_status_or_finish_gates(self):
        result = grid_contributors(
            self.rows, seasons=[2024], race_types=["RAC", "SPR"], max_grid=2, max_finish=1
        )
        self.assertEqual(result["starters"]["rider_id"].tolist(), ["id1", "id2", "id1"])
        self.assertEqual(result["starters"]["status"].tolist(), ["INSTND", "OUTSTND", "DISQUALIFIED"])
        self.assertEqual(result["in_top"]["status"].tolist(), ["INSTND", "DISQUALIFIED"])
        self.assertEqual(result["pct"], 66.7)

    def test_invalid_inputs_are_rejected(self):
        args = dict(seasons=[2024], race_types=["RAC"], max_grid=1, max_finish=1)
        for key, value in [
            ("seasons", "2024"), ("seasons", [2024, True]), ("seasons", [2024.0]),
            ("race_types", "RAC"), ("race_types", ["RACE"]), ("race_types", [None]),
            ("max_grid", 0), ("max_grid", True), ("max_grid", 1.5),
            ("max_finish", -1), ("max_finish", None),
        ]:
            with self.subTest(key=key, value=value), self.assertRaises((TypeError, ValueError)):
                grid_contributors(self.rows, **{**args, key: value})
        with self.assertRaises(TypeError):
            grid_contributors([], **args)
        with self.assertRaises(ValueError):
            grid_contributors(self.rows.drop(columns="status"), **args)
        with self.assertRaises(ValueError):
            grid_contributors(pd.concat([self.rows, self.rows[["status"]]], axis=1), **args)


if __name__ == "__main__":
    unittest.main()
