import unittest
import sqlite3
import re
import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pyodbc
from fastapi.testclient import TestClient

import preview_api

READ_LIFECYCLES = preview_api.lifecycle_for_standings
READ_STATUS = preview_api.read_season_status


def raw_standing(year=2032, category="MotoGP", rider="one", position=1, points=100):
    return {
        "season": year, "category": category, "rider_id": rider, "rider": rider, "number": None,
        "position": position, "points": points, "constructor_id": None, "constructor_name": "Bike",
        "constructor": "Bike", "source_url": "https://www.motogp.com/results", "source_json": "{}",
        "is_final": True,
    }


def reviewed_status(rows):
    digest = preview_api.standings_digest([
        (row["rider_id"], row["position"], row["points"], row["constructor_id"],
         row["constructor_name"], row["source_url"], row["source_json"]) for row in rows
    ])
    return {"status": "official_final", "evidence": {
        "url": "https://www.motogp.com/results", "sha256": "a" * 64,
        "review_note": "Test fixture: reviewed exact season/class standings.",
        "confirmed_at": "2032-11-28T12:00:00Z", "standings_sha256": digest,
        "import_kind": "standings", "import_sha256": "b" * 64,
    }}


class LifecyclePresentationTests(unittest.TestCase):
    def setUp(self):
        self.connection = MagicMock()
        connect = patch.object(preview_api, "connect_to_sql", return_value=self.connection)
        connect.start()
        self.addCleanup(connect.stop)
        reader = patch.object(preview_api, "read_season_status", return_value={"status": "unknown", "evidence": None})
        self.reader = reader.start()
        self.addCleanup(reader.stop)

    def test_matching_complete_display_snapshot_is_final_but_stale_display_is_unknown(self):
        rows = [raw_standing(), raw_standing(rider="two", position=2, points=99.5)]
        status = reviewed_status(rows)
        self.reader.return_value = status
        self.assertEqual(READ_LIFECYCLES(rows), {(2032, "MotoGP"): status})
        self.reader.assert_called_with(self.connection, 2032, "MotoGP")
        rows[1]["points"] = 99
        self.assertEqual(READ_LIFECYCLES(rows), {(2032, "MotoGP"): {"status": "unknown", "evidence": None}})

    def test_missing_schema_and_legacy_final_flags_cannot_confirm_finality(self):
        self.connection.execute.return_value.fetchone.return_value = (None,)
        with patch.object(preview_api, "read_season_status", READ_STATUS):
            statuses = READ_LIFECYCLES([raw_standing()])
        self.assertEqual(statuses[(2032, "MotoGP")], {"status": "unknown", "evidence": None})
        self.connection.execute.assert_called_once()
        self.assertFalse(READ_LIFECYCLES([]))

    def test_standings_headlines_name_the_result_in_each_category_and_language(self):
        client = TestClient(preview_api.app)
        for category, actual_class in (("premier", "MotoGP"), ("intermediate", "Moto2"),
                                       ("lightweight", "Moto3"), ("80cc", "80cc")):
            rows = [raw_standing(category=actual_class, rider="Leader", points=100),
                    raw_standing(category=actual_class, rider="Rival", position=2, points=89.5)]
            for final in (False, True):
                self.reader.return_value = reviewed_status(rows) if final else {"status": "unknown", "evidence": None}
                expected = {
                    "en": ("Leader won the 2032 championship." if final else "Leader: officially ranked first.",
                           "10.5 points ahead of Rival."),
                    "es": ("Leader ganó el campeonato de 2032." if final else "Leader: primer puesto en la clasificación.",
                           "10,5 puntos por delante de Rival."),
                    "it": ("Leader ha vinto il campionato 2032." if final else "Leader: primo in classifica.",
                           "10,5 punti di vantaggio su Rival."),
                }
                for prefix in ("", "/paddock"):
                    for language, (headline, accent) in expected.items():
                        with self.subTest(category=category, final=final, prefix=prefix, language=language), \
                             patch.object(preview_api, "query", side_effect=[rows, []]):
                            response = client.get(
                                f"{prefix}/api/championship?season=2032&category={category}&lang={language}"
                            )
                            self.assertEqual(response.status_code, 200)
                            data = response.json()
                            self.assertEqual(data["story"]["headline"], headline)
                            self.assertEqual(data["story"]["accent"], accent)
                            self.assertEqual(data["story"]["metric"], 100)
                            self.assertEqual([row["points"] for row in data["standings"]], [100, 89.5])

    def test_single_rider_and_narrow_snapshot_do_not_invent_a_winning_margin(self):
        client = TestClient(preview_api.app)
        rows = [raw_standing(rider="Leader", points=99.5)]
        for final in (False, True):
            self.reader.return_value = reviewed_status(rows) if final else {"status": "unknown", "evidence": None}
            with patch.object(preview_api, "query", side_effect=[rows, []]):
                story = client.get("/api/championship?season=2032").json()["story"]
            self.assertEqual(story["accent"], "99.5 points in the standings.")
            self.assertEqual(story["metric"], 99.5)
            self.assertNotIn("ahead", story["accent"])
        rows.append(raw_standing(rider="Rival", position=2, points=99))
        self.reader.return_value = {"status": "unknown", "evidence": None}
        with patch.object(preview_api, "query", side_effect=[rows, []]):
            story = client.get("/api/championship?season=2032").json()["story"]
        self.assertEqual(story["headline"], "Leader: officially ranked first.")
        self.assertEqual(story["accent"], "0.5 points ahead of Rival.")
        self.assertEqual(story["kind"], "standings")

    def test_future_year_and_exact_classes_are_independent(self):
        gp, moto2 = raw_standing(), raw_standing(category="Moto2")
        final = reviewed_status([gp])
        self.reader.side_effect = [final, {"status": "unknown", "evidence": None}]
        statuses = READ_LIFECYCLES([gp, moto2])
        self.assertEqual(statuses[(2032, "MotoGP")], final)
        self.assertEqual(statuses[(2032, "Moto2")]["status"], "unknown")
        self.assertEqual([item.args[1:] for item in self.reader.call_args_list], [(2032, "MotoGP"), (2032, "Moto2")])

    def test_api_refresh_transitions_both_mounts_without_changing_points_or_archive_coverage(self):
        rows = [raw_standing(), raw_standing(rider="two", position=2, points=99.5)]
        client = TestClient(preview_api.app)
        for prefix in ("", "/paddock"):
            for status in ({"status": "unknown", "evidence": None}, reviewed_status(rows),
                           {"status": "unknown", "evidence": None}):
                self.reader.return_value = status
                with patch.object(preview_api, "query", side_effect=[rows, []]):
                    response = client.get(f"{prefix}/api/championship?season=2032&category=premier")
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual(data["lifecycle"], status)
                self.assertEqual(data["season_activity"], "unknown")
                self.assertEqual(data["is_final"], status["status"] == "official_final")
                self.assertEqual([(row["position"], row["points"]) for row in data["standings"]], [(1, 100), (2, 99.5)])
                self.assertEqual((data["rounds"], data["gp_results"]), ([], 0))
                self.assertNotIn("source_json", data["standings"][0])
                if data["is_final"]:
                    self.assertEqual(data["story"]["kind"], "close-finish")
                else:
                    self.assertIn("official source order", data["story"]["summary"])
                    self.assertNotIn("verified", data["story"]["summary"])

    def test_season_ended_is_independent_of_standings_finality_and_availability(self):
        client = TestClient(preview_api.app)
        for season, rows in ((1969, [raw_standing(1969, "500cc")]),
                             (2026, [raw_standing(2026, "MotoGP")]), (2026, [])):
            with self.subTest(season=season, rows=len(rows)):
                results = [rows] if season < 1990 else [rows, []]
                with patch.object(preview_api, "query", side_effect=results), \
                     patch.object(preview_api, "championship_coverage", return_value={}):
                    response = client.get(f"/api/championship?season={season}")
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual(data["season_activity"], "ended")
                self.assertEqual(data["lifecycle"]["status"], "unknown")
                self.assertFalse(data["is_final"])

    def test_operational_lifecycle_failure_is_not_a_success_shaped_unknown_response(self):
        self.reader.side_effect = pyodbc.OperationalError("08001", "Database unavailable")
        for prefix in ("", "/paddock"):
            with patch.object(preview_api, "query", return_value=[raw_standing()]):
                response = TestClient(preview_api.app).get(f"{prefix}/api/championship?season=2032")
            self.assertEqual(response.status_code, 503)

    def test_historical_correction_digests_original_rows_and_keeps_separate_provenance(self):
        rows = [raw_standing(1970, "350cc", "ea0101ee-6b38-4d39-a466-fa83d2e1b36f", 1, 9),
                raw_standing(1970, "350cc", "b3668951-07a4-43f1-962a-8c4fde9dfe7a", 2, 28),
                raw_standing(1970, "350cc", "pasolini", 3, 46)]
        self.reader.return_value = reviewed_status(rows)
        with patch.object(preview_api, "query", return_value=rows):
            data = TestClient(preview_api.app).get("/api/championship?season=1970&category=350cc").json()
        self.assertTrue(data["is_final"])
        self.assertEqual([row["points"] for row in data["standings"]], [90, 58, 46])
        self.assertEqual([row.get("source_points") for row in data["standings"]], [9, 28, None])
        self.assertEqual(data["lifecycle"]["evidence"]["standings_sha256"], reviewed_status(rows)["evidence"]["standings_sha256"])
        self.assertIn("best six", data["points_correction"]["note"])
        self.assertEqual([row["points"] for row in rows], [9, 28, 46])

    def test_reviewed_future_rank_one_season_works_without_the_legacy_final_flag(self):
        row = raw_standing()
        row.update(is_final=False, lifecycle=reviewed_status([row]))
        data = preview_api.build_rider_profile({"rider_id": "one", "rider": "One Rider"}, [], [row])
        self.assertEqual(data["totals"]["titles"], 1)
        self.assertEqual(data["seasons"][0]["lifecycle"]["status"], "official_final")
        self.assertIn("1 title.", data["headline"])

    def test_rider_api_binds_full_class_snapshot_not_just_selected_riders_points(self):
        rows = [raw_standing(), raw_standing(rider="two", position=2, points=99.5)]
        for prefix in ("", "/paddock"):
            for status in (reviewed_status(rows), {"status": "unknown", "evidence": None}):
                self.reader.return_value = status
                with patch.object(preview_api, "query", side_effect=[
                    [{"rider_id": "one", "rider": "One Rider", "number": 1}], [], rows, [],
                ]):
                    response = TestClient(preview_api.app).get(f"{prefix}/api/riders/ONE")
                self.assertEqual(response.status_code, 200)
                data = response.json()
                self.assertEqual(len(data["seasons"]), 1)
                self.assertEqual(data["seasons"][0]["lifecycle"], status)
                self.assertEqual((data["totals"]["titles"], data["seasons"][0]["points"]), (1, 100))
                self.assertNotIn("source_json", data["seasons"][0])

    def test_other_requested_year_or_composite_exact_classes_cannot_inherit_confirmation(self):
        client = TestClient(preview_api.app)
        for rows, year in [([raw_standing()], 2033),
                           ([raw_standing(), raw_standing(category="MotoGP™")], 2032)]:
            self.reader.side_effect = lambda _conn, requested_year, source_category: reviewed_status([
                row for row in rows if row["season"] == requested_year and row["category"] == source_category
            ])
            with patch.object(preview_api, "query", side_effect=[rows, []]):
                data = client.get(f"/api/championship?season={year}").json()
            self.assertFalse(data["is_final"])
            self.assertEqual(data["lifecycle"], {"status": "unknown", "evidence": None})


def result(session, rider, points, position, kind="RAC"):
    return {
        "session_id": session, "event_id": session.split("-")[0],
        "short_name": session, "session_type": kind, "session_label": kind,
        "session_date": None, "date_end": "2026-06-01",
        "rider_id": rider, "rider": rider, "number": 93 if rider == preview_api.MARC_ID else 1,
        "team": "Team", "constructor": "Bike", "position": position, "points": points,
    }


class ChampionshipTests(unittest.TestCase):
    def test_contender_progression_uses_top_eight_displayed_ids_and_keeps_missing_scores_rider_specific(self):
        standings = [{"rider_id": f"rider-{index}"} for index in range(10)]
        rows = [result("first-race", f"rider-{index}", index, index + 1) for index in range(10)]
        rows += [result("last-race", f"rider-{index}", None if index == 7 else 25, index + 1) for index in range(10)]
        evidence = preview_api.contender_points_history(rows, standings)
        self.assertEqual(evidence["rider_ids"], [f"rider-{index}" for index in range(8)])
        self.assertEqual(evidence["history"][0]["points"]["rider-0"], 0)
        self.assertEqual(evidence["history"][-1]["points"]["rider-0"], 25)
        self.assertEqual(evidence["history"][0]["points"]["rider-7"], 7)
        self.assertIsNone(evidence["history"][-1]["points"]["rider-7"])
        self.assertEqual(evidence["missing_scores"], [{"rider_id": "rider-7", "session_id": "last-race"}])
        pair = preview_api.leading_pair_history(evidence)
        self.assertEqual([point["margin"] for point in pair["history"]], [-1, -1])
        self.assertEqual(pair["missing_scores"], [])

    def test_leading_pair_uses_displayed_ids_and_gp_endpoints_with_sprint_and_restart_scores(self):
        rows = [
            result("first-original", "second", 0, 1), result("first-original", "first", 0, 2),
            result("first-restart", "second", 12.5, 1), result("first-restart", "first", 10, 2),
            result("middle-sprint", "first", 5, 1, "SPR"), result("middle-sprint", "second", 0, 2, "SPR"),
            result("middle-race", "first", 10, 2), result("middle-race", "second", 12.5, 1),
            result("last-race", "first", 25, 1), result("last-race", "second", 20, 2),
        ]
        standings = [{"rider_id": "first", "points": 50}, {"rider_id": "second", "points": 45}]
        evidence = preview_api.leading_pair_history(preview_api.contender_points_history(rows, standings))
        self.assertEqual(evidence["rider_ids"], ["first", "second"])
        self.assertEqual([point["margin"] for point in evidence["history"]], [-2.5, 0, 5])
        self.assertEqual([point["session_id"] for point in evidence["history"]],
                         ["first-restart", "middle-race", "last-race"])
        self.assertEqual([point["leader_points"] for point in evidence["history"]], [10, 25, 50])
        self.assertEqual([len(point["sessions"]) for point in evidence["history"]], [2, 2, 1])
        self.assertEqual(evidence["missing_scores"], [])

    def test_leading_pair_does_not_carry_missing_scores_forward_as_zero(self):
        rows = [
            result("first-race", "first", 0, None), result("first-race", "second", 10, 2),
            result("middle-race", "first", None, 2), result("middle-race", "second", 25, 1),
            result("last-race", "first", 25, 1), result("last-race", "second", 0, None),
            result("empty-race", None, None, None),
        ]
        evidence = preview_api.leading_pair_history(preview_api.contender_points_history(rows, [{"rider_id": "first"}, {"rider_id": "second"}]))
        self.assertEqual([point["margin"] for point in evidence["history"]], [-10, None, None, None])
        self.assertEqual([point["runner_up_points"] for point in evidence["history"]], [10, 35, 35, None])
        self.assertEqual(evidence["missing_scores"], [
            {"session_id": "middle-race", "rider_id": "first"},
            {"session_id": "empty-race", "rider_id": "first"},
            {"session_id": "empty-race", "rider_id": "second"},
        ])
        self.assertIsNone(preview_api.leading_pair_history(preview_api.contender_points_history(rows, [{"rider_id": "first"}])))

    def test_comeback_tracks_102_point_low_and_recovery_after_sprint_and_race(self):
        marc, rival = preview_api.MARC_ID, "rival"
        rows = [
            result("ITA-race", rival, 102, 1),
            result("ITA-race", marc, 0, None),
            result("HUN-sprint", marc, 12, 1, "SPR"),
            result("HUN-sprint", rival, 7, 3, "SPR"),
            result("HUN-race", marc, 25, 1),
            result("HUN-race", rival, 0, None),
        ]
        data = preview_api.build_championship(rows, 2026)
        story = data["comeback"]
        self.assertEqual(story["max_deficit"], 102)
        self.assertEqual([point["margin"] for point in story["history"]], [-102, -97, -72])
        self.assertEqual(story["recovered"], 30)
        self.assertTrue(story["verified_102"])
        self.assertEqual(data["gp_results"], 2)

    def test_margin_turns_positive_when_marc_takes_the_lead(self):
        rows = [
            result("one", preview_api.MARC_ID, 20, 2),
            result("one", "rival", 25, 1),
            result("two", preview_api.MARC_ID, 25, 1),
            result("two", "rival", 0, None),
        ]
        story = preview_api.build_championship(rows, 2026)["comeback"]
        self.assertEqual(story["current_margin"], 20)
        self.assertEqual(story["recovered"], 25)

    def test_points_ties_use_grand_prix_countback_not_sprint_wins(self):
        rows = [
            result("race", "rider-a", 25, 1),
            result("race", "rider-b", 20, 2),
            result("sprint", "rider-b", 5, 1, "SPR"),
            result("sprint", "rider-a", 0, None, "SPR"),
        ]
        standings = preview_api.build_championship(rows, 2026)["standings"]
        self.assertEqual([rider["rider_id"] for rider in standings], ["rider-a", "rider-b"])
        self.assertEqual(standings[1]["wins"], 0)

    def test_empty_season_does_not_invent_a_comeback(self):
        data = preview_api.build_championship([], 1990)
        self.assertIsNone(data["comeback"])
        self.assertEqual(data["standings"], [])

    def test_sprint_only_weekend_counts_without_inventing_a_grand_prix_result(self):
        data = preview_api.build_championship([
            result("JPN-race", "rider", 25, 1),
            result("AUS-sprint", "rider", 12, 1, "SPR"),
        ], 2026)
        self.assertEqual(data["weekends"], 2)
        self.assertEqual(data["gp_results"], 1)
        self.assertEqual(data["standings"][0]["points"], 37)

    def test_restart_retains_source_timeline_without_awarding_a_phantom_gp_win(self):
        data = preview_api.build_championship([
            result("CAT-original", "rider-a", 0, 1),
            result("CAT-original", "rider-b", 0, 2),
            result("CAT-restart", "rider-b", 25, 1),
            result("CAT-restart", "rider-a", 20, 2),
        ], 2026)
        self.assertEqual(len(data["rounds"]), 2)
        self.assertEqual(data["scoring_sessions"], 1)
        self.assertEqual(data["gp_results"], 1)
        self.assertEqual(data["standings"][1]["wins"], 0)

    def test_missing_or_placeholder_points_do_not_invent_historical_standings(self):
        data = preview_api.build_championship([
            result("old-race", preview_api.MARC_ID, None, 1),
            result("old-race", "rival", 0, 2),
        ], 1975)
        self.assertEqual(data["standings"], [])
        self.assertIsNone(data["comeback"])
        self.assertEqual(data["scoring_sessions"], 0)
        self.assertEqual(len(data["rounds"]), 1)

    def test_marc_features_are_scoped_to_premier_even_for_a_shared_rider_id(self):
        rows = [result("one", "rival", 102, 1), result("one", preview_api.MARC_ID, 0, 2)]
        data = preview_api.build_championship(rows, 2026, "intermediate")
        data["standings_source"] = "computed"
        self.assertIsNone(data["comeback"])
        self.assertNotEqual(preview_api.season_story(data)["headline"], "102 points behind.")


class PreviewApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(preview_api.app)
        lifecycle = patch.object(preview_api, "lifecycle_for_standings", return_value={})
        lifecycle.start()
        self.addCleanup(lifecycle.stop)

    def test_official_pair_history_preserves_scores_without_replacing_standings_or_legacy_series(self):
        official = [raw_standing(year=2026, rider="first", points=302.5),
                    raw_standing(year=2026, rider="second", position=2, points=302)]
        rows = [result("first-race", "first", 10, 2), result("first-race", "second", 12.5, 1),
                result("last-race", None, None, None)]
        with patch.object(preview_api, "query", side_effect=[official, rows]) as query:
            data = self.client.get("/api/championship?season=2026&category=intermediate").json()
        self.assertEqual([rider["points"] for rider in data["standings"]], [302.5, 302])
        self.assertEqual([rider["series"] for rider in data["standings"]], [[], []])
        self.assertEqual([point["margin"] for point in data["leading_pair"]["history"]], [-2.5, None])
        self.assertIn("FROM sessions s", query.call_args_list[1].args[0])
        self.assertIn("LEFT JOIN dbo.vw_championship_classifications", query.call_args_list[1].args[0])
        self.assertIn("s.status = 'FINISHED'", query.call_args_list[1].args[0])

    def test_finish_comparison_uses_elapsed_durations_without_reordering_source_ranks(self):
        rows = [
            {"position": 1, "time_ms": "41:30.802", "gap_first": "0.000", "total_laps": 25, "status": "INSTND"},
            {"position": 2, "time_ms": "41:34.647", "gap_first": "3.845", "total_laps": 25, "status": "INSTND"},
            {"position": 3, "time_ms": "41:34.647", "gap_first": "+3.845", "total_laps": 25, "status": "INSTND"},
        ]
        preview_api.add_finish_gaps("RAC", rows)
        self.assertEqual([row["finish_gap_seconds"] for row in rows], [0, 3.845, 3.845])
        self.assertEqual([row["position"] for row in rows], [1, 2, 3])
        rows[1]["time_ms"], rows[1]["gap_first"] = "41:30.802", "0.000"
        preview_api.add_finish_gaps("SPR", rows)
        self.assertEqual(rows[1]["finish_gap_seconds"], 0)

    def test_finish_comparison_rejects_missing_lapped_nonfinish_and_conflicting_records(self):
        winner = {"position": 1, "time_ms": "41:30.802", "gap_first": "0.000", "total_laps": 25, "status": "INSTND"}
        second = {**winner, "position": 2, "time_ms": "41:34.647", "gap_first": "3.845"}
        for changes in [
            {"time_ms": None}, {"time_ms": "nan"}, {"time_ms": "00:00.000"},
            {"time_ms": "41:60.000"}, {"total_laps": 24, "gap_first": "1 Lap"},
            {"total_laps": None}, {"status": "DNF"}, {"status": None},
            {"time_ms": "41:29.802", "gap_first": "-1.000"},
            {"gap_first": "Penalty"}, {"gap_first": "9.000"}, {"position": None},
        ]:
            with self.subTest(changes=changes):
                rows = [winner.copy(), {**second, **changes}]
                preview_api.add_finish_gaps("RAC", rows)
                self.assertIsNone(rows[1]["finish_gap_seconds"])
                self.assertTrue(rows[1]["finish_gap_reason"])
        for kind, rows in [
            ("Q2", [winner.copy(), second.copy()]),
            ("RAC", [second.copy()]),
            ("RAC", [winner.copy(), winner.copy(), second.copy()]),
            ("RAC", [{**winner, "time_ms": None}, second.copy()]),
            ("RAC", [{**winner, "gap_first": "Penalty"}, second.copy()]),
        ]:
            with self.subTest(kind=kind, rows=rows):
                preview_api.add_finish_gaps(kind, rows)
                self.assertTrue(all(row["finish_gap_seconds"] is None for row in rows))

    def test_analysis_exposes_comparison_without_changing_original_gap_labels(self):
        for prefix in ("", "/paddock"):
            rows = [
                {"position": 1, "time_ms": "41:30.802", "gap_first": "0.000", "total_laps": 25, "status": "INSTND", "best_lap_time": None},
                {"position": 2, "time_ms": "41:34.647", "gap_first": "+3.845", "total_laps": 25, "status": "INSTND", "best_lap_time": None},
            ]
            with patch("preview_api.query", side_effect=[[{"session_type": "RAC", "category": "MotoGP",
                                                            "circuit_name": None, "circuit_place": None}], rows, []]):
                response = self.client.get(f"{prefix}/api/sessions/portugal/analysis")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["results"][1]["finish_gap_seconds"], 3.845)
            self.assertEqual(response.json()["results"][1]["gap_first"], "+3.845")

    def test_circuit_context_uses_only_sourced_current_reference(self):
        with patch("preview_api.query") as query:
            for prefix in ["", "/paddock"]:
                data = self.client.get(f"{prefix}/api/circuit-context?name=Circuito%20de%20Jerez").json()
                circuit = data["circuit"]
                self.assertEqual(circuit["reference_season"], 2026)
                self.assertEqual(circuit["length_km"], 4.423)
                self.assertEqual(circuit["turns"], 13)
                self.assertEqual(circuit["outline"][0], circuit["outline"][-1])
                self.assertTrue(all(16 <= v <= 304 for point in circuit["outline"] for v in point))
                self.assertIn("openstreetmap.org", circuit["outline_source"])
                self.assertNotIn("sectors", circuit)
                self.assertEqual(self.client.get(f"{prefix}/api/circuit-context?name=Unknown").json(),
                                 {"status": "not_collected", "circuit": None})
                self.assertEqual(self.client.get(f"{prefix}/api/circuits/jerez/context").json(), data)
                for key in ["jerez%3Aotherplace", "circuitodejerez", "unknown%3Acity"]:
                    self.assertEqual(self.client.get(f"{prefix}/api/circuits/{key}/context").json(),
                                     {"status": "not_collected", "circuit": None})
            query.assert_not_called()

    def test_number_identity_uses_verified_stable_rider_asset_on_both_mounts(self):
        asset = {"season": 2024, "category": "MotoGP", "number": 93, "source_url": "https://example.com/design"}
        with patch("preview_api.read_identity_number", return_value=(asset, b"verified-png")) as read, patch("preview_api.query") as query:
            for prefix in ["", "/paddock"]:
                path = f"{prefix}/api/riders/rider/number-identity"
                response = self.client.get(path + "?season=1970&category=350cc&number=1")
                self.assertEqual(response.status_code, 200)
                item = response.json()["artwork"][0]
                self.assertEqual((item["season"], item["number"]), (2024, 93))
                image = self.client.get(prefix + item["url"])
                self.assertEqual(image.status_code, 200)
                self.assertEqual(image.content, b"verified-png")
                self.assertEqual(image.headers["content-type"], "image/png")
            self.assertTrue(all(call.args == ("rider",) for call in read.call_args_list))
            query.assert_not_called()
        with patch("preview_api.read_identity_number", return_value=None):
            self.assertEqual(self.client.get("/api/riders/missing/number-identity").json(), {"artwork": []})
            self.assertEqual(self.client.get("/api/riders/missing/number-identity/image").status_code, 404)
        with patch("preview_api.read_identity_number", side_effect=ValueError("private hash mismatch")):
            response = self.client.get("/api/riders/rider/number-identity")
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("private hash", response.text)

    def test_portrait_api_serves_only_approved_local_same_season_media(self):
        with patch("preview_api.query") as query:
            for prefix in ["", "/paddock"]:
                path = f"{prefix}/api/riders/{preview_api.MARC_ID}/portrait"
                response = self.client.get(f"{path}?season=2026&category=premier")
                self.assertEqual(response.status_code, 200)
                portrait = response.json()["portrait"]
                self.assertEqual(portrait["license"], "CC-BY-SA-4.0")
                self.assertIn("Denkmit", portrait["credit"])
                self.assertTrue(portrait["changes"])
                for image in portrait["images"]:
                    data = self.client.get(prefix + image["url"])
                    self.assertEqual(data.status_code, 200)
                    self.assertEqual(data.headers["content-type"], "image/webp")
                    self.assertIn('rel="license"', data.headers["link"])
                    self.assertLess(len(data.content), 60000)
                for scope in ["season=2025&category=premier", "season=2026&category=intermediate"]:
                    self.assertEqual(self.client.get(f"{path}?{scope}").json(),
                                     {"status": "not_collected", "portrait": None})
                    self.assertEqual(self.client.get(f"{path}/320?{scope}").status_code, 404)
                self.assertEqual(self.client.get(f"{path}/999?season=2026").status_code, 404)
                self.assertEqual(self.client.get(f"{path}?season=2026&category=unsupported").status_code, 422)
            self.assertEqual(self.client.get("/api/riders/unpictured/portrait?season=2026").json()["status"],
                             "not_collected")
            query.assert_not_called()

    def test_corrupt_portrait_fails_explicitly_without_exposing_file_details(self):
        with patch("preview_api.read_portrait", side_effect=ValueError("private-path/hash mismatch")):
            response = self.client.get(f"/api/riders/{preview_api.MARC_ID}/portrait?season=2026")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private-path", response.text)

    def test_rider_enrichment_reads_a_separate_catalog_without_sql(self):
        from rider_profiles import write_json

        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "profiles.json"
            profile = {"rider_id": preview_api.MARC_ID, "biography": {"height_cm": 169}}
            write_json(path, {"format_version": 1, "profiles": [profile]})
            with patch.dict(os.environ, {"MOTOGP_RIDER_CATALOG": str(path)}), \
                    patch("preview_api.query") as query:
                response = self.client.get(f"/api/riders/{preview_api.MARC_ID}/enrichment")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {"status": "available", "profile": profile})
                self.assertEqual(
                    self.client.get("/api/riders/uncollected/enrichment").json()["status"], "not_collected"
                )
                query.assert_not_called()

    def test_invalid_season_and_unknown_session_report_errors(self):
        self.assertEqual(self.client.get("/api/championship?season=invalid").status_code, 422)
        with patch.object(preview_api, "query", return_value=[]):
            self.assertEqual(self.client.get("/api/sessions/missing/analysis").status_code, 404)

    def test_database_failure_is_explicit_and_does_not_expose_details(self):
        with patch.object(preview_api, "query", side_effect=pyodbc.OperationalError("private detail")):
            response = self.client.get("/api/seasons")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private detail", response.text)

    def test_numeric_timing_handles_minutes_sectors_and_invalid_source_values(self):
        self.assertEqual(preview_api.seconds("1'02.345"), 62.345)
        self.assertEqual(preview_api.seconds("32.125"), 32.125)
        for value in [None, "", "P", "nan", "inf", "1:65", "-1", "0"]:
            self.assertIsNone(preview_api.seconds(value))

    def test_prefixed_apis_and_canonical_redirect_preserve_query(self):
        self.assertEqual(self.client.get("/paddock/api/health").json(), {"status": "ok"})
        with patch.object(preview_api, "query", return_value=[{"season": 2025}]):
            self.assertEqual(self.client.get("/paddock/api/seasons").json(), [2025])
        response = self.client.get("/paddock?season=2025&view=laps", follow_redirects=False)
        self.assertEqual(response.status_code, 308)
        self.assertEqual(response.headers["location"], "/paddock/?season=2025&view=laps")

    def test_historical_story_preserves_official_tied_ranks_and_has_no_curve(self):
        rows = [
            {"position": 1, "rider_id": "ago", "rider": "Giacomo Agostini", "number": None,
             "points": 46, "constructor": "MV Agusta", "source_url": "https://example.com"},
            {"position": 2, "rider_id": "hailwood", "rider": "Mike Hailwood", "number": None,
             "points": 46, "constructor": "Honda", "source_url": "https://example.com"},
        ]
        with patch.object(preview_api, "query", return_value=rows):
            data = self.client.get("/paddock/api/championship?season=1967").json()
        self.assertEqual([r["rider_id"] for r in data["standings"]], ["ago", "hailwood"])
        self.assertEqual(data["standings_source"], "official")
        self.assertEqual(data["story"]["headline"], "Equal points.")
        self.assertEqual(data["story"]["metric"], 0)
        self.assertFalse(data["official_points_inconsistent"])
        self.assertIsNone(data["points_warning"])
        self.assertEqual([row["gap"] for row in data["standings"]], [0, 0])
        self.assertEqual(data["rounds"], [])
        self.assertIsNone(data["standings"][0]["wins"])

    def test_season_stories_follow_the_data_rather_than_always_claiming_a_comeback(self):
        rows = [
            result("one", preview_api.MARC_ID, 25, 1),
            result("one", "rival", 20, 2),
            result("two", preview_api.MARC_ID, 25, 1),
            result("two", "rival", 20, 2),
        ]
        data = preview_api.build_championship(rows, 2025)
        data["standings_source"] = "computed"
        story = preview_api.season_story(data)
        self.assertEqual(story["accent"], "Victory became the pattern.")
        self.assertIsNone(story["context_url"])
        data["standings"][0].update(rider="Marc Marquez", wins=11)
        story = preview_api.season_story(data)
        self.assertEqual(story["headline"], "Back to the summit.")
        self.assertEqual(story["metric"], 11)
        self.assertIn("motogp.com", story["context_url"])

    def test_last_imported_session_turnaround_does_not_claim_a_completed_archive(self):
        data = preview_api.build_championship([
            result("one", "rival", 25, 1),
            result("one", "winner", 20, 2),
            result("two", "winner", 25, 1),
            result("two", "rival", 18, 3),
        ], 2015)
        data["standings_source"] = "computed"
        story = preview_api.season_story(data)
        self.assertEqual(story["headline"], "The latest imported race changed the lead.")
        self.assertEqual(story["metric_label"], "LATEST IMPORTED MARGIN")
        self.assertIn("last imported session", story["metric_note"])

    def test_imported_standings_fallback_states_the_margin_not_a_season_victory(self):
        data = preview_api.build_championship([
            result("one", "Leader", 100, 4),
            result("one", "Rival", 70, 5),
        ], 2032)
        data.update(standings_source="computed", is_final=True)
        story = preview_api.season_story(data)
        self.assertEqual(story["kind"], "standings")
        self.assertEqual(story["headline"], "Leader leads the imported standings.")
        self.assertEqual(story["accent"], "30 points ahead of Rival.")
        self.assertEqual(story["metric"], 100)


class CategoryApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(preview_api.app)
        lifecycle = patch.object(preview_api, "lifecycle_for_standings", return_value={})
        self.lifecycle_mock = lifecycle.start()
        self.addCleanup(lifecycle.stop)
        self.db = sqlite3.connect(":memory:", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            ATTACH DATABASE ':memory:' AS dbo;
            CREATE TABLE events (event_id TEXT, season_year INT, short_name TEXT,
                event_name TEXT, circuit_name TEXT, country_name TEXT, date_end TEXT);
            ALTER TABLE events ADD COLUMN circuit_place TEXT;
            CREATE TABLE sessions (session_id TEXT, event_id TEXT, category TEXT,
                session_type TEXT, session_label TEXT, session_date TEXT, session_number INT,
                status TEXT, weather TEXT, air_temp TEXT, ground_temp TEXT);
            CREATE TABLE riders (rider_id TEXT, full_name TEXT, number INT);
            CREATE TABLE teams (team_id TEXT, season_year INT, team_name TEXT, constructor TEXT);
            CREATE TABLE dbo.vw_effective_classifications (
                session_id TEXT, rider_id TEXT, position INT, team_id TEXT,
                total_laps INT, time_ms INT, time_text TEXT, gap_first TEXT, gap_prev TEXT,
                best_lap_number INT, best_lap_time TEXT, top_speed REAL, points REAL,
                status TEXT, constructor_id TEXT, constructor_name TEXT, rider_number INT, source_kind TEXT);
            CREATE TABLE laps (session_id TEXT, rider_id TEXT, lap_number INT, lap_time TEXT,
                t1 TEXT, t2 TEXT, t3 TEXT, t4 TEXT, speed_kmh REAL, is_pit INT,
                run_number INT, front_tyre TEXT, rear_tyre TEXT);
            CREATE TABLE championship_standings (season_year INT, category TEXT, position INT,
                rider_id TEXT, points REAL, constructor_name TEXT, source_url TEXT, is_final INT);
            CREATE TABLE dbo.external_classifications (session_id TEXT, rider_id TEXT, candidate_id TEXT);
            CREATE TABLE dbo.external_candidates (candidate_id TEXT, evidence_url TEXT);
            CREATE VIEW dbo.vw_championship_classifications AS
                SELECT c.*, NULL AS source_url, c.points AS raw_points, NULL AS review_kind
                FROM vw_effective_classifications c;
            INSERT INTO events(event_id,season_year,short_name,event_name,circuit_name,country_name,date_end)
                VALUES ('gp',2026,'GP','Grand Prix',NULL,NULL,'2026-06-01');
            INSERT INTO riders VALUES ('rider','Shared rider',99);
            INSERT INTO teams VALUES ('team',2026,'Team','Bike');
        """)
        for index, category in enumerate(["MotoGP™", " Moto2™ ", "Moto3", "350cc", "50cc", "80cc"]):
            self.db.execute("INSERT INTO sessions VALUES (?, 'gp', ?, 'RAC', 'Race', NULL, ?, 'FINISHED', NULL, NULL, NULL)",
                            (f"session-{index}", category, index))
            self.db.execute("INSERT INTO dbo.vw_effective_classifications VALUES (?, 'rider', 1, 'team', 1, NULL, NULL, NULL, NULL, NULL, '1:02.345', NULL, ?, NULL, NULL, 'Bike', ?, ?)",
                            (f"session-{index}", 10 + index, 20 + index, "official-api+external" if index == 1 else "official-api"))
        self.db.execute("INSERT INTO laps VALUES ('session-1','rider',1,'1:02.345',NULL,NULL,NULL,NULL,NULL,0,1,NULL,NULL)")
        self.db.execute("INSERT INTO championship_standings VALUES (2026,'Moto2',1,'rider',123,'Bike','https://example.com/standings',0)")
        self.mock = patch.object(preview_api, "query", side_effect=self.query)
        self.mock.start()
        self.addCleanup(self.mock.stop)
        self.addCleanup(self.db.close)

    def query(self, sql, params=()):
        sql = re.sub(r"\bN'", "'", sql)
        sql = sql.replace("cs.constructor_id AS constructor_id", "NULL AS constructor_id")
        sql = sql.replace("cs.source_json AS source_json", "'{}' AS source_json")
        return [dict(row) for row in self.db.execute(sql, params)]

    def test_championship_sources_include_entire_prefix_with_raw_null_zero_negative_and_declared_parts(self):
        self.db.execute("INSERT INTO riders VALUES ('second','Second',7)")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,points) VALUES ('session-1','second',2,0)")
        self.db.execute("INSERT INTO events(event_id,season_year,short_name,date_end) VALUES ('last',2026,'LAST','2026-11-29')")
        for sid, kind, part in (("sprint", "SPR", 1), ("z-race", "RAC", 1), ("a-restart", "RAC", 2)):
            self.db.execute("INSERT INTO sessions VALUES (?, 'last','Moto2',?, ?,NULL,?,'FINISHED',NULL,NULL,NULL)",
                            (sid, kind, kind, part))
            for rid, pts in (("rider", -2 if kind == "SPR" else 0), ("second", None if sid == "z-race" else 3)):
                self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,points) VALUES (?,?,1,?)",
                                (sid, rid, pts))
        for prefix in ("", "/paddock"):
            url = f"{prefix}/api/championship/source-evidence?season=2026&category=intermediate&metric=cumulative&riders=rider,second&through=a-restart"
            response = self.client.get(url + "&limit=3")
            self.assertEqual(response.status_code, 200, response.text)
            first = response.json()
            rest = self.client.get(url + "&limit=100&offset=3").json()
            records = first["records"] + rest["records"]
            self.assertEqual(first["total"], 8)
            self.assertEqual([row["session_id"] for row in records],
                             ["session-1", "session-1", "sprint", "sprint", "z-race", "z-race", "a-restart", "a-restart"])
            self.assertEqual(len({row["id"] for row in records}), 8)
            self.assertIn(-2, [row["points"] for row in records])
            self.assertIn(0, [row["points"] for row in records])
            missing = next(row for row in records if row["missing_score"])
            self.assertIsNone(missing["points"])
            self.assertFalse(missing["contributes"])
            self.assertTrue(all(row["class"] == "Moto2" for row in records))
            self.assertTrue(all(not row["derived"] for row in records))
            self.assertEqual(self.client.get(url.replace("a-restart", "session-0")).status_code, 404)
            self.assertEqual(self.client.get(url.replace("rider,second", "unknown")).status_code, 404)
            self.assertEqual(self.client.get(url.replace("rider,second", "")).json()["records"], [])

    def test_cumulative_sources_mark_absent_classifications_including_empty_finished_races(self):
        self.db.execute("INSERT INTO riders VALUES ('second','Second',7)")
        self.db.execute("INSERT INTO events(event_id,season_year,short_name,date_end) VALUES ('last',2026,'LAST','2026-11-30')")
        self.db.execute("INSERT INTO sessions VALUES ('empty','last','Moto2','RAC','Race',NULL,1,'FINISHED',NULL,NULL,NULL)")
        for prefix in ("", "/paddock"):
            base = f"{prefix}/api/championship/source-evidence?season=2026&category=intermediate&metric=cumulative&riders=rider,second"
            early = self.client.get(base + "&through=session-1").json()
            self.assertEqual(early["total"], 2)
            missing = next(row for row in early["records"] if row["rider_id"] == "second")
            self.assertEqual(missing["kind"], "missing-classification")
            self.assertIsNone(missing["points"])
            self.assertIsNone(missing["source_kind"])
            self.assertFalse(missing["contributes"])
            final = self.client.get(base + "&through=empty").json()
            self.assertEqual(final["total"], 4)
            self.assertEqual(len({row["id"] for row in final["records"]}), 4)
            self.assertTrue(all(row["kind"] == "missing-classification" and row["missing_score"]
                                for row in final["records"][-2:]))
            self.assertEqual(final["records"][0]["points"], 11)

    def test_source_win_predicate_and_snapshot_scores_do_not_substitute_race_totals(self):
        self.db.execute("INSERT INTO sessions VALUES ('zero','gp','Moto2','RAC','Zero',NULL,10,'FINISHED',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,points) VALUES ('zero','rider',1,0)")
        self.db.execute("INSERT INTO sessions VALUES ('sprint','gp','Moto2','SPR','Sprint',NULL,11,'FINISHED',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,points) VALUES ('sprint','rider',1,12)")
        for prefix in ("", "/paddock"):
            base = f"{prefix}/api/championship/source-evidence?season=2026&category=intermediate&riders=rider"
            wins = self.client.get(base + "&metric=gp_wins").json()
            self.assertEqual([(r["session_id"], r["points"]) for r in wins["records"]], [("session-1", 11)])
            standing = self.client.get(base + "&metric=standings").json()["records"][0]
            self.assertEqual(standing["points"], 123)
            self.assertEqual(standing["raw_points"], 123)
            self.assertEqual(standing["source_url"], "https://example.com/standings")
            combined = self.client.get(base + "&metric=standings_and_wins").json()
            self.assertEqual([r["kind"] for r in combined["records"]], ["standing", "gp-win"])
            self.assertEqual(self.client.get(base + "&metric=standings&through=zero").status_code, 422)

    def test_coverage_sources_retain_empty_finished_sessions_and_count_all_session_types(self):
        self.db.execute("INSERT INTO sessions VALUES ('empty','gp','Moto2','FP','Practice',NULL,7,'FINISHED',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO sessions VALUES ('future','gp','Moto2','RAC','Race',NULL,8,'NOTSTARTED',NULL,NULL,NULL)")
        for prefix in ("", "/paddock"):
            base = f"{prefix}/api/championship/source-evidence?season=2026&category=intermediate"
            self.assertEqual([r["session_id"] for r in self.client.get(base + "&metric=coverage_without").json()["records"]], ["empty"])
            self.assertEqual(self.client.get(base + "&metric=coverage_with").json()["total"], 1)
            self.assertEqual(self.client.get(base + "&metric=coverage_classifications").json()["total"], 1)
            laps = self.client.get(base + "&metric=coverage_laps").json()
            self.assertEqual(laps["total"], 1)
            self.assertEqual(laps["records"][0]["lap_time"], "1:02.345")

    def test_coverage_sources_count_and_fetch_only_stable_sql_pages_for_the_exact_cohort(self):
        for rid in ("alpha", "beta"):
            self.db.execute("INSERT INTO riders VALUES (?, 'Same display name', NULL)", (rid,))
        self.db.execute("INSERT INTO events(event_id,season_year,date_end) VALUES ('early',2026,'2026-01-01')")
        self.db.execute("INSERT INTO events(event_id,season_year,date_end) VALUES ('old',2025,'2026-01-01')")
        for sid, event, status, date in (
            ("early", "early", "FINISHED", None), ("empty", "gp", "FINISHED", None),
            ("middle", "gp", "FINISHED", "2026-06-01T12:00:00"),
            ("future", "gp", "NOTSTARTED", None), ("old", "old", "FINISHED", None),
        ):
            self.db.execute("INSERT INTO sessions VALUES (?,?,'Moto2','FP','Practice',?,1,?,NULL,NULL,NULL)",
                            (sid, event, date, status))
        for sid, rid, points in (
            ("early", "alpha", None), ("early", "beta", -2),
            ("middle", "alpha", 0), ("middle", "beta", 3),
            ("future", "alpha", 25), ("old", "alpha", 25),
        ):
            self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,points,source_kind) VALUES (?,?,1,?,'external')",
                            (sid, rid, points))
        for sid, rid, number, time, pit in (
            ("early", "alpha", 1, None, 0), ("early", "alpha", 2, "0.000", 0),
            ("early", "beta", 1, "bad", 0), ("empty", "alpha", 1, None, 0),
            ("middle", "beta", 1, "1:10.000", 0), ("middle", "beta", 2, "1:20.000", 1),
            ("future", "alpha", 1, "1:00.000", 0), ("old", "alpha", 1, "1:00.000", 0),
            ("session-0", "alpha", 1, "1:00.000", 0),
        ):
            self.db.execute("INSERT INTO laps VALUES (?,?,?,?,NULL,NULL,NULL,NULL,NULL,?,1,NULL,NULL)",
                            (sid, rid, number, time, pit))
        expected = {
            "coverage_classifications": ["early:alpha:", "early:beta:", "session-1:rider:", "middle:alpha:", "middle:beta:"],
            "coverage_laps": ["early:alpha:1", "early:alpha:2", "early:beta:1", "empty:alpha:1",
                              "session-1:rider:1", "middle:beta:1", "middle:beta:2"],
            "coverage_with": ["early", "session-1", "middle"],
            "coverage_without": ["empty"],
        }
        calls = []

        def capture(sql, params=()):
            rows = self.query(sql, params)
            calls.append((sql, tuple(params), len(rows)))
            return rows

        query_patch = patch.object(preview_api, "query", side_effect=capture)
        query_patch.start()
        self.addCleanup(query_patch.stop)
        for prefix in ("", "/paddock"):
            for metric, ids in expected.items():
                records = []
                for offset in [*range(0, len(ids), 2), 100]:
                    with self.subTest(prefix=prefix, metric=metric, offset=offset):
                        calls.clear()
                        response = self.client.get(f"{prefix}/api/championship/source-evidence?season=2026&category=intermediate&metric={metric}&limit=2&offset={offset}")
                        self.assertEqual(response.status_code, 200, response.text)
                        body = response.json()
                        self.assertEqual(body["total"], len(ids))
                        self.assertEqual([row["id"] for row in body["records"]], ids[offset:offset + 2])
                        self.assertEqual(len(calls), 2)
                        self.assertEqual([call[2] for call in calls], [1, len(body["records"])])
                        self.assertEqual(calls[0][1], (2026,))
                        self.assertEqual(calls[1][1], (2026, offset, offset + 2))
                        self.assertIn("ROW_NUMBER() OVER", calls[1][0])
                        self.assertIn(calls[0][0].split(" AS total ", 1)[1], calls[1][0])
                        records.extend(body["records"])
                self.assertEqual(len({row["id"] for row in records}), len(ids))
                self.assertTrue(all(row["class"] == "Moto2" and not row["derived"] and row["contributes"] for row in records))
                if metric == "coverage_laps":
                    self.assertEqual([row["lap_time"] for row in records[:3]], [None, "0.000", "bad"])
                elif metric == "coverage_classifications":
                    self.assertEqual([row["points"] for row in records], [None, -2, 11, 0, 3])
                    self.assertEqual(records[0]["source_kind"], "external")
            for metric in expected:
                calls.clear()
                empty = self.client.get(f"{prefix}/api/championship/source-evidence?season=1949&category=intermediate&metric={metric}&limit=2").json()
                self.assertEqual((empty["total"], empty["records"]), (0, []))
                self.assertEqual([call[2] for call in calls], [1, 0])

    def test_declared_race_parts_order_gp_provenance_despite_missing_dates_and_reversed_ids(self):
        self.db.execute("INSERT INTO riders VALUES ('second','Second rider',28)")
        self.db.execute("INSERT INTO championship_standings VALUES (2026,'Moto2',2,'second',120,'Bike','https://example.com',0)")
        self.db.execute("INSERT INTO events(event_id,season_year,short_name,date_end) VALUES ('parts',2026,'PARTS','2026-11-29')")
        for sid, number, label in [("z-original", 1, "Race"), ("a-restart", 2, "Race 2")]:
            self.db.execute("INSERT INTO sessions VALUES (?, 'parts','Moto2','RAC',?,NULL,?,'FINISHED',NULL,NULL,NULL)",
                            (sid, label, number))
            for rid, position, score in [("rider", 1, 0 if number == 1 else 12.5),
                                         ("second", 2, 0 if number == 1 else 10)]:
                self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,points) VALUES (?,?,?,?)",
                                (sid, rid, position, score))
        for original_date, restart_date in [(None, None), ("2026-11-29T12:00:00", None),
                                            (None, "2026-11-29T12:30:00")]:
            self.db.execute("UPDATE sessions SET session_date=? WHERE session_id='z-original'", (original_date,))
            self.db.execute("UPDATE sessions SET session_date=? WHERE session_id='a-restart'", (restart_date,))
            for prefix in ("", "/paddock"):
                with self.subTest(original_date=original_date, restart_date=restart_date, prefix=prefix):
                    baseline_rows = self.query("""
                        SELECT s.session_id, s.session_type, s.session_label, s.session_date,
                               e.event_id, e.short_name, e.date_end, c.rider_id,
                               r.full_name AS rider, COALESCE(c.rider_number,r.number) AS number,
                               c.position,c.points,c.source_kind,t.team_name AS team,
                               COALESCE(c.constructor_name,t.constructor) AS constructor
                        FROM sessions s JOIN events e ON e.event_id=s.event_id
                        JOIN dbo.vw_effective_classifications c ON c.session_id=s.session_id
                        JOIN riders r ON r.rider_id=c.rider_id
                        LEFT JOIN teams t ON t.team_id=c.team_id AND t.season_year=e.season_year
                        WHERE e.season_year=2026 AND s.category IN ('Moto2',' Moto2™ ')
                        ORDER BY e.date_end,s.session_date,
                                 CASE WHEN s.session_type='SPR' THEN 0 ELSE 1 END,s.session_id,c.position
                    """)
                    legacy = preview_api.build_championship(baseline_rows, 2026, "intermediate")
                    data = self.client.get(f"{prefix}/api/championship?season=2026&category=intermediate").json()
                    self.assertEqual(data["rounds"], legacy["rounds"])
                    for key in ("gp_results", "weekends", "scoring_sessions", "comeback"):
                        self.assertEqual(data[key], legacy[key])
                    self.assertEqual([rider["points"] for rider in data["standings"]], [123, 120])
                    self.assertEqual([rider["series"] for rider in data["standings"]], [[], []])
                    for evidence_key in ("contender_points", "leading_pair"):
                        endpoint = data[evidence_key]["history"][-1]
                        self.assertEqual(endpoint["session_id"], "a-restart")
                        self.assertEqual(endpoint["label"], "PARTS / Race 2")
                        self.assertEqual(endpoint["event_id"], "parts")
                        self.assertEqual([part["session_id"] for part in endpoint["sessions"]], ["z-original", "a-restart"])
                    self.assertEqual(data["contender_points"]["history"][-1]["points"]["rider"], 23.5)
                    with patch.object(preview_api, "query", side_effect=lambda sql, params=():
                                      [] if "FROM championship_standings" in sql else self.query(sql, params)):
                        computed = self.client.get(f"{prefix}/api/championship?season=2026&category=intermediate").json()
                    self.assertEqual(computed["standings"], legacy["standings"])
                    self.assertEqual(computed["rounds"], legacy["rounds"])

    def test_pair_inventory_keeps_finished_empty_gp_but_excludes_unfinished_and_other_classes(self):
        self.db.execute("INSERT INTO riders VALUES ('second','Second rider',28)")
        self.db.execute("INSERT INTO championship_standings VALUES (2026,'Moto2',2,'second',120,'Bike','https://example.com',0)")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,points) VALUES ('session-1','second',2,10)")
        self.db.execute("INSERT INTO events(event_id,season_year,short_name,date_end) VALUES ('last',2026,'LAST','2026-11-29')")
        self.db.execute("INSERT INTO sessions VALUES ('empty','last','Moto2','RAC','Race',NULL,1,'FINISHED',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO sessions VALUES ('future','last','Moto2','RAC','Race 2',NULL,2,'NOTSTARTED',NULL,NULL,NULL)")
        for prefix in ("", "/paddock"):
            data = self.client.get(f"{prefix}/api/championship?season=2026&category=intermediate").json()
            evidence = data["leading_pair"]
            self.assertEqual(evidence["rider_ids"], ["rider", "second"])
            self.assertEqual(evidence["session_count"], 2)
            self.assertEqual([point["session_id"] for point in evidence["history"]], ["session-1", "empty"])
            self.assertEqual([point["margin"] for point in evidence["history"]], [1, None])
            self.assertEqual(evidence["history"][-1]["leader_points"], None)
            self.assertEqual(evidence["missing_scores"], [
                {"session_id": "empty", "rider_id": "rider"},
                {"session_id": "empty", "rider_id": "second"},
            ])
            self.assertEqual(data["standings"][0]["points"], 123)
            self.assertEqual(data["contender_points"]["history"][0]["points"], {"rider": 11, "second": 10})
            self.assertEqual(data["contender_points"]["history"][-1]["points"], {"rider": None, "second": None})
            self.assertEqual(data["gp_results"], 1)
            self.assertEqual([round["session_id"] for round in data["rounds"]], ["session-1"])

    def test_every_family_isolates_sessions_and_both_mounts(self):
        for prefix in ["", "/paddock"]:
            for index, family in enumerate(preview_api.CATEGORY_FAMILIES):
                with self.subTest(prefix=prefix, family=family):
                    query = f"?category={family}"
                    self.assertEqual(self.client.get(f"{prefix}/api/seasons{query}").json(), [2026])
                    events = self.client.get(f"{prefix}/api/events?season=2026&category={family}").json()
                    self.assertEqual([event["event_id"] for event in events], ["gp"])
                    sessions = self.client.get(f"{prefix}/api/events/gp/sessions{query}").json()
                    self.assertEqual([session["session_id"] for session in sessions], [f"session-{index}"])
                    response = self.client.get(f"{prefix}/api/sessions/session-{index}/analysis{query}")
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json()["results"][0]["number"], 20 + index)
                    self.assertEqual(self.client.get(f"{prefix}/api/sessions/session-{(index + 1) % 6}/analysis{query}").status_code, 404)
        self.assertEqual(self.client.get("/api/sessions/session-1/analysis").status_code, 404)

    def test_event_completion_is_operator_declared_for_exact_valencia_event(self):
        event_id = "723031d1-27bd-4467-b59c-4cb8f7e081ab"
        self.db.execute("UPDATE events SET event_id=? WHERE event_id='gp'", (event_id,))
        self.db.execute("UPDATE sessions SET event_id=? WHERE event_id='gp'", (event_id,))
        for prefix in ("", "/paddock"):
            result = self.client.get(f"{prefix}/api/events?season=2026&category=premier").json()
            self.assertEqual(result[0]["completion_status"], "operator_declared_complete")
        self.db.execute("UPDATE events SET season_year=2025")
        result = self.client.get("/api/events?season=2025&category=premier").json()
        self.assertEqual(result[0]["completion_status"], "unknown")

    def test_identity_numbers_use_latest_known_number_and_rossi_46_without_rewriting_races(self):
        self.db.execute("UPDATE riders SET number=NULL WHERE rider_id='rider'")
        self.db.execute("UPDATE dbo.vw_effective_classifications SET rider_number=7 WHERE session_id='session-0'")
        self.db.execute("UPDATE dbo.vw_effective_classifications SET rider_number=42 WHERE session_id='session-4'")
        self.db.execute("UPDATE dbo.vw_effective_classifications SET rider_number=NULL WHERE session_id='session-5'")
        self.db.execute("INSERT INTO riders VALUES ('640859bc-3f12-44fe-949a-4eab1f48f02a','Valentino Rossi',NULL)")
        self.db.execute("INSERT INTO championship_standings VALUES (2001,'500cc',1,'640859bc-3f12-44fe-949a-4eab1f48f02a',325,NULL,'https://example.com',1)")
        for prefix in ("", "/paddock"):
            directory = {row["rider_id"]: row for row in self.client.get(prefix + "/api/riders").json()}
            self.assertEqual(directory["rider"]["number"], 42)
            self.assertEqual(directory["rider"]["number_source"], "latest-classification")
            self.assertEqual(directory["rider"]["number_season"], 2026)
            self.assertEqual(directory["rider"]["number_category"], "50cc")
            self.assertEqual(directory["640859bc-3f12-44fe-949a-4eab1f48f02a"]["number"], 46)
            self.assertEqual(self.client.get(prefix + "/api/riders/rider").json()["rider"]["number"], 42)
            self.assertEqual(self.client.get(prefix + "/api/riders/640859bc-3f12-44fe-949a-4eab1f48f02a").json()["rider"]["number"], 46)
            race = self.client.get(prefix + "/api/sessions/session-0/analysis").json()
            self.assertEqual(race["results"][0]["number"], 7)
        self.assertIsNone(self.db.execute("SELECT number FROM riders WHERE rider_id='rider'").fetchone()[0])
        self.db.execute("UPDATE dbo.vw_effective_classifications SET rider_number=NULL")
        for prefix in ("", "/paddock"):
            directory = {row["rider_id"]: row for row in self.client.get(prefix + "/api/riders").json()}
            self.assertIsNone(directory["rider"]["number"])
            self.assertIsNone(self.client.get(prefix + "/api/riders/rider").json()["rider"]["number"])

    def test_rider_profile_keeps_gp_sprints_and_final_titles_distinct(self):
        self.db.execute("INSERT INTO sessions VALUES ('sprint','gp','MotoGP','SPR','Sprint',NULL,10,'FINISHED',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications (session_id,rider_id,position,points) VALUES ('sprint','rider',1,12)")
        self.db.execute("INSERT INTO championship_standings VALUES (1970,'350cc',1,'rider',9,'Bike','https://example.com/final',1)")
        self.db.execute("INSERT INTO championship_standings VALUES (1970,' 350cc™ ',1,'rider',9,'Bike','https://example.com/final',1)")
        self.db.execute("INSERT INTO championship_standings VALUES (1970,'350cc™',2,'rider',5,'Bike','https://example.com/to-date',0)")
        self.db.execute("UPDATE events SET circuit_name='Circuit'")
        for prefix in ["", "/paddock"]:
            directory = self.client.get(f"{prefix}/api/riders").json()
            self.assertEqual([row["rider_id"] for row in directory], ["rider"])
            data = self.client.get(f"{prefix}/api/riders/rider").json()
            self.assertEqual(data["totals"], {"titles": 1, "gp_appearances": 6, "gp_wins": 6,
                                             "gp_podiums": 6, "sprint_wins": 1, "sprint_appearances": 1})
            self.assertEqual(data["titles"][0]["season"], 1970)
            self.assertEqual(data["titles"][0]["points"], 9)
            self.assertEqual(data["venues"], [{"venue": "Circuit", "appearances": 6, "wins": 6, "podiums": 6,
                                                "circuits": [{"circuit_key": "circuit:", "appearances": 6, "wins": 6, "podiums": 6}]}])
            self.assertEqual(len(data["seasons"]), 7)
            self.assertEqual(data["latest_season"], 2026)
            self.assertEqual(self.client.get(f"{prefix}/api/riders/missing").status_code, 404)

    def test_rider_profile_accepts_standings_only_and_does_not_invent_race_counts(self):
        self.db.execute("INSERT INTO riders VALUES ('archival','Archival Rider',NULL)")
        self.db.execute("INSERT INTO championship_standings VALUES (1967,'500cc',2,'archival',46,NULL,'https://example.com',1)")
        data = self.client.get("/api/riders/archival").json()
        self.assertEqual(data["totals"]["titles"], 0)
        self.assertEqual(data["totals"]["gp_appearances"], 0)
        self.assertIsNone(data["best_season"])
        self.assertEqual(data["seasons"][0]["position"], 2)
        self.assertEqual(data["venues"], [])
        self.assertIsNone(data["seasons"][0]["gp_poles"])
        self.assertEqual(data["seasons"][0]["gp_poles_q2_events"], 0)
        self.assertIn("archival", [row["rider_id"] for row in self.client.get("/api/riders").json()])

    def test_rider_season_poles_use_classified_supported_q2_on_both_mounts(self):
        for index, (category, position, status, stage) in enumerate([
            ("MotoGP", 1, "FINISHED", 2), (" MotoGP\u2122 ", 1, "FINISHED", 2),
            ("Moto2", 3, "FINISHED", 2), ("Moto3", None, "FINISHED", 2),
            ("350cc", 1, "FINISHED", 2), ("MotoGP", 1, "NOTSTARTED", 2),
            ("Moto3", 1, "FINISHED", 1),
        ]):
            self.db.execute(
                "INSERT INTO sessions(session_id,event_id,category,session_type,session_number,status) "
                "VALUES (?, 'gp', ?, 'Q', ?, ?)", (f"q-{index}", category, stage, status),
            )
            self.db.execute(
                "INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position) "
                "VALUES (?, 'rider', ?)", (f"q-{index}", position),
            )
        self.db.execute("INSERT INTO events(event_id,season_year) VALUES ('old',2012)")
        self.db.execute("INSERT INTO sessions(session_id,event_id,category,session_type,session_number,status) "
                        "VALUES ('old-q','old','MotoGP','Q',2,'FINISHED')")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position) "
                        "VALUES ('old-q','rider',1)")
        self.db.execute("INSERT INTO championship_standings VALUES "
                        "(2012,'MotoGP',2,'rider',10,NULL,'https://example.test',1)")
        for prefix in ["", "/paddock"]:
            data = self.client.get(f"{prefix}/api/riders/rider").json()
            seasons = {(row["season"], row["category"]): row for row in data["seasons"]}
            self.assertEqual(seasons[(2026, "premier")]["gp_poles"], 1)
            self.assertEqual(seasons[(2026, "premier")]["gp_poles_q2_events"], 1)
            self.assertEqual(seasons[(2026, "intermediate")]["gp_poles"], 0)
            self.assertEqual(seasons[(2026, "intermediate")]["gp_poles_q2_events"], 1)
            for key in [(2026, "lightweight"), (2026, "350cc"), (2012, "premier")]:
                self.assertIsNone(seasons[key]["gp_poles"])
                self.assertEqual(seasons[key]["gp_poles_q2_events"], 0)
            self.assertTrue(all(row["gp_poles_method"] == "recorded_q2_wins" for row in data["seasons"]))
            self.assertEqual(data["totals"]["gp_appearances"], 6)
            self.assertEqual(data["totals"]["gp_wins"], 6)

    def test_title_headline_has_no_recorded_qualifier_on_either_mount(self):
        self.db.execute("INSERT INTO riders VALUES ('champion','Champion Rider',NULL)")
        for season in range(1966, 1981):
            self.db.execute("INSERT INTO championship_standings VALUES (?,'500cc',1,'champion',9,NULL,'https://example.com',1)", (season,))
        for prefix in ["", "/paddock"]:
            data = self.client.get(f"{prefix}/api/riders/champion").json()
            self.assertEqual(data["headline"], "15 rank-one seasons. One remarkable rider.")
            self.assertEqual(data["totals"]["titles"], 15)
            self.assertEqual(data["totals"]["gp_appearances"], 0)

    def test_rider_profile_excludes_practice_and_unfinished_sessions_and_counts_dnf_as_appearance(self):
        self.db.execute("UPDATE sessions SET session_type='FP1' WHERE session_id='session-0'")
        self.db.execute("UPDATE sessions SET status='NOTSTARTED' WHERE session_id='session-1'")
        self.db.execute("UPDATE dbo.vw_effective_classifications SET position=NULL WHERE session_id='session-2'")
        self.db.execute("UPDATE dbo.vw_effective_classifications SET position=0 WHERE session_id='session-3'")
        data = self.client.get("/api/riders/rider").json()
        self.assertEqual(data["totals"]["gp_appearances"], 4)
        self.assertEqual(data["totals"]["gp_wins"], 2)
        self.assertEqual(data["totals"]["gp_podiums"], 2)
        self.db.execute("INSERT INTO riders VALUES ('empty','Empty Rider',NULL)")
        self.assertEqual(self.client.get("/api/riders/empty").status_code, 404)

    def test_rider_profile_does_not_count_non_scoring_modern_restarts_as_wins(self):
        self.db.execute("UPDATE dbo.vw_effective_classifications SET points=0 WHERE session_id='session-0'")
        data = self.client.get("/api/riders/rider").json()
        self.assertEqual(data["totals"]["gp_wins"], 5)
        self.db.execute("UPDATE events SET season_year=1969")
        historical = self.client.get("/api/riders/rider").json()
        self.assertEqual(historical["totals"]["gp_wins"], 6)

    def test_rider_race_evidence_matches_profile_and_preserves_exact_context(self):
        self.db.execute("UPDATE events SET circuit_name='Unknown Circuit', circuit_place='Town A'")
        self.db.execute("UPDATE dbo.vw_effective_classifications SET position=2, points=NULL, status='OUTSTND' WHERE session_id='session-0'")
        self.db.execute("INSERT INTO riders VALUES ('other','Other',NULL)")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,points) VALUES ('session-0','other',1,25)")
        self.db.execute("UPDATE dbo.vw_effective_classifications SET points=0 WHERE session_id='session-1'")
        self.db.execute("INSERT INTO sessions VALUES ('restart','gp','MotoGP','RAC','Race restart',NULL,8,'FINISHED',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,points) VALUES ('restart','rider',1,0)")
        self.db.execute("INSERT INTO sessions VALUES ('sprint','gp','MotoGP','SPR','Sprint',NULL,9,'FINISHED',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,points,source_kind) VALUES ('sprint','rider',1,12,'external')")
        self.db.execute("INSERT INTO dbo.external_classifications VALUES ('sprint','rider','source')")
        self.db.execute("INSERT INTO dbo.external_candidates VALUES ('source','https://example.test/evidence')")
        self.db.execute("INSERT INTO events(event_id,season_year,event_name,circuit_name,circuit_place) VALUES ('old',1969,'Old GP','Unknown Circuit','Town B')")
        self.db.execute("INSERT INTO sessions VALUES ('old-race','old','500cc','RAC','Old race',NULL,1,'FINISHED',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,points,source_kind) VALUES ('old-race','rider',1,NULL,'official-api')")
        self.db.execute("INSERT INTO sessions VALUES ('unfinished','gp','MotoGP','RAC','Race',NULL,10,'NOTSTARTED',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,points) VALUES ('unfinished','rider',1,25)")
        for prefix in ("", "/paddock"):
            profile = self.client.get(prefix + "/api/riders/rider").json()
            for metric in ("gp_wins", "gp_podiums", "gp_appearances", "sprint_wins", "sprint_appearances"):
                response = self.client.get(prefix + f"/api/riders/rider/race-evidence?metric={metric}&limit=2")
                self.assertEqual(response.status_code, 200, response.text)
                page = response.json()
                self.assertEqual(page["total"], profile["totals"][metric])
                ids = [row["session_id"] for row in page["records"]]
                for offset in range(2, page["total"], 2):
                    more = self.client.get(prefix + f"/api/riders/rider/race-evidence?metric={metric}&limit=2&offset={offset}").json()
                    self.assertEqual(more["total"], page["total"])
                    ids.extend(row["session_id"] for row in more["records"])
                self.assertEqual(len(ids), len(set(ids)))
                self.assertNotIn("restart", ids)
                self.assertNotIn("unfinished", ids)
            other = self.client.get(prefix + "/api/riders/rider/race-evidence?metric=gp_other_podiums&season=2026&category=premier&class=MotoGP").json()
            self.assertEqual(other["total"], 1)
            record = other["records"][0]
            self.assertEqual((record["event_id"], record["session_id"], record["class"], record["circuit_key"]), ("gp", "session-0", "MotoGP", "unknowncircuit:towna"))
            self.assertIsNone(record["points"])
            self.assertEqual(record["status"], "OUTSTND")
            sprint = self.client.get(prefix + "/api/riders/rider/race-evidence?metric=sprint_wins&session=sprint").json()["records"][0]
            self.assertEqual((sprint["source_kind"], sprint["source_url"]), ("external", "https://example.test/evidence"))
            old = self.client.get(prefix + "/api/riders/rider/race-evidence?circuit=unknowncircuit%3Atownb").json()
            self.assertEqual([row["session_id"] for row in old["records"]], ["old-race"])
            self.assertIsNone(old["records"][0]["points"])
            self.assertEqual(old["records"][0]["class"], "500cc")
            venue = next(row for row in profile["venues"] if row["venue"] == "Unknown Circuit")
            self.assertEqual({row["circuit_key"] for row in venue["circuits"]}, {"unknowncircuit:towna", "unknowncircuit:townb"})
            self.assertEqual(self.client.get(prefix + "/api/riders/rider/race-evidence?offset=999").json()["records"], [])
            self.assertEqual(self.client.get(prefix + "/api/riders/rider/race-evidence?metric=bad").status_code, 422)
            self.assertEqual(self.client.get(prefix + "/api/riders/rider/race-evidence?category=premier&class=Moto2").status_code, 422)
            self.assertEqual(self.client.get(prefix + "/api/riders/rider/race-evidence?class=motogp").status_code, 422)
            self.assertEqual(self.client.get(prefix + "/api/riders/rider/race-evidence?limit=101").status_code, 422)
            self.assertEqual(self.client.get(prefix + "/api/riders/missing/race-evidence").status_code, 404)

    def test_classification_evidence_follows_each_aggregate_scope(self):
        self.db.execute("UPDATE dbo.vw_effective_classifications SET points=NULL, status='OUTSTND', constructor_id='bike-id' WHERE session_id='session-0'")
        self.db.execute("INSERT INTO sessions VALUES ('unfinished','gp','MotoGP','RAC','Race',NULL,10,'NOTSTARTED',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,team_id,points,status,constructor_name,source_kind) VALUES ('unfinished','rider',2,'team',10,NULL,NULL,'external')")
        self.db.execute("INSERT INTO sessions VALUES ('sprint','gp','MotoGP','SPR','Sprint',NULL,11,'FINISHED',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,team_id,points,source_kind) VALUES ('sprint','rider',1,'team',12,'official-api')")
        self.db.execute("INSERT INTO sessions VALUES ('practice','gp','MotoGP','FP','Practice',NULL,12,'FINISHED',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,points) VALUES ('practice','rider',1,25)")
        self.db.execute("INSERT INTO sessions VALUES ('qualifying','gp','MotoGP','Q','Q2',NULL,2,'FINISHED',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,points) VALUES ('qualifying','rider',1,NULL)")
        expected = {
            "reliability": {"session-0", "unfinished"},
            "team_points": {"unfinished", "sprint"},
            "constructor_points": {"session-0", "unfinished", "sprint"},
            "constructor_wins": {"session-0"},
            "coverage_classifications": {"session-0"},
            "qualifying_input": {"qualifying"},
            "grid_race_input": {"session-0", "sprint"},
            "classic_career_sessions": {"session-0", "unfinished", "sprint", "practice", "qualifying"},
            "classic_gp_appearances": {"session-0", "unfinished"},
            "classic_gp_wins": {"session-0"},
            "classic_gp_podiums": {"session-0", "unfinished"},
            "classic_sprint_appearances": {"sprint"},
            "classic_sprint_wins": {"sprint"},
        }
        for prefix in ("", "/paddock"):
            for metric, ids in expected.items():
                url = prefix + f"/api/evidence/classifications?metric={metric}&season=2026&category=premier&limit=1"
                first = self.client.get(url).json()
                self.assertEqual(first["total"], len(ids))
                rows = first["records"] + [
                    self.client.get(url + f"&offset={offset}").json()["records"][0]
                    for offset in range(1, len(ids))
                ]
                self.assertEqual({row["session_id"] for row in rows}, ids)
                self.assertTrue(all(row["rider_id"] == "rider" and row["class"] == "MotoGP" for row in rows))
            constructor = self.client.get(prefix + "/api/evidence/classifications?metric=constructor_points&season=2026&constructor=bike-id").json()
            self.assertEqual(constructor["total"], 1)
            self.assertIsNone(constructor["records"][0]["points"])
            self.assertEqual(constructor["records"][0]["aggregate_constructor"], "Bike")
            self.assertEqual(self.client.get(prefix + "/api/evidence/classifications?metric=team_points&season=2026&team=team&rider=rider&event=gp&session=sprint").json()["total"], 1)
            self.assertEqual(self.client.get(prefix + "/api/evidence/classifications?metric=reliability&season=2026&outcome=dnf").json()["total"], 1)
            self.assertEqual(self.client.get(prefix + "/api/evidence/classifications?metric=reliability&season=2026&outcome=other").json()["total"], 1)
            self.assertEqual(self.client.get(prefix + "/api/evidence/classifications?metric=team_points&season=2026&outcome=dnf").status_code, 422)
            self.assertEqual(self.client.get(prefix + "/api/evidence/classifications?metric=coverage_classifications&season=2026&class=Moto2").status_code, 422)
            self.assertEqual(self.client.get(prefix + "/api/evidence/classifications?metric=invalid&season=2026").status_code, 422)

    def test_lap_evidence_distinguishes_timing_and_archive_coverage(self):
        self.db.execute("INSERT INTO laps VALUES ('session-0','rider',1,'1:03.123','15','16','17','18',300,1,1,NULL,NULL)")
        self.db.execute("INSERT INTO laps VALUES ('session-0','rider',2,NULL,'15','16','17',NULL,NULL,0,1,NULL,NULL)")
        self.db.execute("INSERT INTO sessions VALUES ('unfinished','gp','MotoGP','FP','Practice',NULL,20,'NOTSTARTED',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO laps VALUES ('unfinished','rider',1,'1:10.000','1','2','3','4',NULL,0,1,NULL,NULL)")
        for prefix in ("", "/paddock"):
            for metric, count in (("timing_laps", 3), ("coverage_laps", 2), ("coverage_sectors", 1)):
                response = self.client.get(prefix + f"/api/evidence/laps?season=2026&metric={metric}&category=premier&limit=1")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["total"], count)
            row = self.client.get(prefix + "/api/evidence/laps?season=2026&metric=coverage_sectors&session=session-0&rider=rider").json()["records"][0]
            self.assertEqual((row["session_id"], row["rider_id"], row["lap_number"], row["t4"]), ("session-0", "rider", 1, "18"))
            self.assertTrue(row["is_pit"])
            self.assertIsNone(self.client.get(prefix + "/api/evidence/laps?season=2026&metric=coverage_laps&session=session-0&offset=1").json()["records"][0]["lap_time"])
            self.assertEqual(self.client.get(prefix + "/api/evidence/laps?season=2026&metric=invalid").status_code, 422)

    def test_standings_coverage_preserves_source_and_legacy_final_flag(self):
        self.db.execute("INSERT INTO riders VALUES ('archival','Archival Rider',NULL)")
        self.db.execute("INSERT INTO championship_standings VALUES (1969,'500cc',2,'archival',46,NULL,'https://example.com/archive',1)")
        for prefix in ("", "/paddock"):
            result = self.client.get(prefix + "/api/evidence/standings?season=1969&category=premier&class=500cc&rider=archival").json()
            self.assertEqual(result["total"], 1)
            self.assertEqual(result["metric"], "coverage_standings")
            row = result["records"][0]
            self.assertEqual((row["rider_id"], row["class"], row["points"], row["source_url"]), ("archival", "500cc", 46, "https://example.com/archive"))
            self.assertEqual(row["is_final"], 1)
            self.assertNotIn("lifecycle", row)
            self.assertEqual(self.client.get(prefix + "/api/evidence/standings?season=1969&category=lightweight&class=500cc").status_code, 422)

    def test_circuit_history_keeps_physical_identity_and_session_ids(self):
        self.db.execute("UPDATE events SET circuit_name='Unknown Circuit', circuit_place='Town A'")
        self.db.execute("INSERT INTO events(event_id,season_year,event_name,circuit_name,circuit_place) VALUES ('old',1969,'Old GP','Unknown Circuit','Town A')")
        self.db.execute("INSERT INTO sessions VALUES ('old-race','old','500cc','RAC','Old race',NULL,1,'FINISHED',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,points) VALUES ('old-race','rider',1,NULL)")
        self.db.execute("INSERT INTO events(event_id,season_year,event_name,circuit_name,circuit_place) VALUES ('other',1968,'Other GP','Unknown Circuit','Town B')")
        self.db.execute("INSERT INTO sessions VALUES ('other-race','other','500cc','RAC','Race',NULL,1,'FINISHED',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position) VALUES ('other-race','rider',1)")
        for prefix in ("", "/paddock"):
            url = prefix + "/api/circuits/unknowncircuit%3Atowna/events?category=premier&limit=1"
            first = self.client.get(url).json()
            second = self.client.get(url + "&offset=1").json()
            self.assertEqual(first["total"], 2)
            self.assertEqual([first["events"][0]["event_id"], second["events"][0]["event_id"]], ["old", "gp"])
            self.assertEqual(first["events"][0]["sessions"][0]["session_id"], "old-race")
            self.assertEqual(first["events"][0]["sessions"][0]["class"], "500cc")
            self.assertEqual(second["events"][0]["sessions"][0]["session_id"], "session-0")
            self.assertEqual(self.client.get(url + "&class=500cc").json()["total"], 1)
            self.assertEqual(self.client.get(url + "&season=2026").json()["total"], 1)
            self.assertEqual(self.client.get(prefix + "/api/circuits/unknowncircuit%3Atownb/events").json()["total"], 1)
            self.assertEqual(self.client.get(url + "&class=Moto2").status_code, 422)

    def test_grid_evidence_validates_full_starter_and_qualifying_cohorts(self):
        for i in range(14):
            self.db.execute("INSERT INTO riders VALUES (?, ?, NULL)", (f"r{i}", f"Rider {i}"))
        for stage in (1, 2):
            self.db.execute("INSERT INTO sessions VALUES (?, 'gp', 'MotoGP', 'Q', ?, NULL, ?, 'FINISHED', NULL, NULL, NULL)",
                            (f"q{stage}", f"Q{stage}", stage))
        for stage, riders in ((1, [0, 1, 12, 13]), (2, list(range(12)))):
            for position, rider in enumerate(riders, 1):
                self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,source_kind) VALUES (?, ?, ?, 'official-api')",
                                (f"q{stage}", f"r{rider}", position))
        self.db.execute("DELETE FROM dbo.vw_effective_classifications WHERE session_id='session-0'")
        for rider, finish, status in ((0, 1, "INSTND"), (1, None, "OUTSTND"), (12, 3, "INSTND"), (13, None, "NOTSTARTED")):
            self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,status,source_kind) VALUES ('session-0', ?, ?, ?, 'official-api')",
                            (f"r{rider}", finish, status))
        self.db.execute("INSERT INTO sessions VALUES ('sprint','gp','MotoGP','SPR','Sprint',NULL,3,'FINISHED',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,status) VALUES ('sprint','rider',1,'INSTND')")
        for prefix in ("", "/paddock"):
            base = prefix + "/api/events/gp/qualifying-grid-evidence?class=MotoGP"
            first = self.client.get(base + "&limit=2").json()
            self.assertEqual(first["total"], 3)
            self.assertEqual(first["qualifying_session_ids"], {"1": ["q1"], "2": ["q2"]})
            self.assertEqual(first["unavailable_sessions"], ["sprint"])
            rows = first["records"] + self.client.get(base + "&limit=2&offset=2").json()["records"]
            self.assertEqual({row["rider_id"]: row["grid_pos"] for row in rows}, {"r0": 1, "r1": 2, "r12": 13})
            self.assertIsNone(next(row for row in rows if row["rider_id"] == "r1")["finish_pos"])
            self.assertEqual(self.client.get(base + "&metric=finishers&max_grid=13&max_finish=3").json()["total"], 2)
            self.assertEqual(self.client.get(base + "&metric=starters&max_grid=2").json()["total"], 2)
            self.assertEqual(self.client.get(base + "&session=sprint").json()["records"], [])
            self.assertEqual(self.client.get(base + "&rider=r1").json()["total"], 1)
            self.assertEqual(self.client.get(base + "&metric=finishers").status_code, 422)
            self.assertEqual(self.client.get(base + "&category=intermediate").status_code, 422)
        self.db.execute("DELETE FROM dbo.vw_effective_classifications WHERE session_id='q2' AND rider_id='r11'")
        self.assertEqual(self.client.get(base).json()["total"], 0)
        self.assertEqual(set(self.client.get(base).json()["unavailable_sessions"]), {"session-0", "sprint"})

    def test_rider_q2_evidence_matches_profile_deduplication_and_conflicts(self):
        self.db.execute("INSERT INTO events(event_id,season_year,event_name) VALUES ('gp2',2026,'Second GP')")
        for sid, event_id, position in (("q-one", "gp", 1), ("q-duplicate", "gp", 1),
                                        ("q-invalid", "gp", 0), ("q-second", "gp2", 3)):
            self.db.execute("INSERT INTO sessions VALUES (?, ?, 'MotoGP', 'Q', 'Q2', NULL, 2, 'FINISHED', NULL, NULL, NULL)",
                            (sid, event_id))
            self.db.execute("INSERT INTO dbo.vw_effective_classifications(session_id,rider_id,position,source_kind) VALUES (?, 'rider', ?, 'official-api')",
                            (sid, position))
        for prefix in ("", "/paddock"):
            base = prefix + "/api/riders/rider/q2-evidence?season=2026&category=premier"
            profile = self.client.get(prefix + "/api/riders/rider").json()
            season = next(row for row in profile["seasons"] if row["season"] == 2026 and row["category"] == "premier")
            poles = self.client.get(base).json()
            self.assertEqual((poles["total"], poles["observed_events"]), (season["gp_poles"], season["gp_poles_q2_events"]))
            self.assertEqual(poles["records"][0]["event_id"], "gp")
            self.assertEqual({row["session_id"] for row in poles["records"][0]["classifications"] if row["contributes"]},
                             {"q-one", "q-duplicate"})
            self.assertEqual(self.client.get(base + "&session=q-invalid").json()["total"], 0)
            self.assertEqual(self.client.get(base + "&metric=observed&limit=1&offset=1").json()["records"][0]["event_id"], "gp2")
            self.assertEqual(self.client.get(base + "&class=500cc").json()["total"], 0)
        self.db.execute("UPDATE dbo.vw_effective_classifications SET position=2 WHERE session_id='q-duplicate'")
        self.assertEqual(self.client.get(base).json()["total"], 0)
        observed = self.client.get(base + "&metric=observed").json()
        self.assertEqual((observed["total"], observed["observed_events"]), (1, 1))

    def test_timing_evidence_preserves_each_consumer_filter_and_sector_ties(self):
        for rider in ("one", "two"):
            self.db.execute("INSERT INTO riders VALUES (?, ?, NULL)", (rider, rider))
        laps = [
            ("one", 1, "100", "20", "25", "30", "25", 0),
            ("one", 2, "100", "20", "24", None, "26", 0),
            ("one", 3, "115", "21", "24", "29", "25", 0),
            ("one", 4, "10", "1", "1", "1", "1", 1),
            ("one", 5, None, "1", "1", "1", "1", 0),
            ("one", 6, "100", None, None, None, None, 0),
            ("one", 7, "116", None, None, None, None, 0),
            ("two", 1, "200", "22", "26", "32", "25", 0),
            ("two", 2, "200", "23", "26", "32", "26", 0),
            ("two", 3, "230", "24", "27", "32", "27", 0),
        ]
        for rider, number, time, t1, t2, t3, t4, pit in laps:
            self.db.execute("INSERT INTO laps VALUES ('session-0',?,?,?,?,?,?,?,?,?,1,NULL,NULL)",
                            (rider, number, time, t1, t2, t3, t4, None, pit))
        for prefix in ("", "/paddock"):
            base = prefix + "/api/sessions/session-0/timing-evidence?"
            timed = self.client.get(base + "metric=paddock_timed_laps&limit=2").json()
            self.assertEqual(timed["total"], 7)
            self.assertEqual(len(timed["records"]), 2)
            self.assertEqual(self.client.get(base + "metric=paddock_timed_laps&riders=").json()["total"], 0)
            one = self.client.get(base + "metric=paddock_timed_laps&riders=one").json()
            self.assertEqual([row["lap_number"] for row in one["records"]], [1, 2, 3, 6])
            self.assertEqual(self.client.get(base + "metric=paddock_timed_laps&exclude_slow=0").json()["total"], 8)
            self.assertEqual(self.client.get(base + "metric=paddock_timed_laps&exclude_pit=0&exclude_slow=0").json()["total"], 9)
            classic = self.client.get(base + "metric=classic_clean_laps").json()
            self.assertEqual(classic["total"], 5)
            self.assertEqual({row["rider_id"] for row in classic["records"]}, {"one"})
            self.assertEqual(self.client.get(base + "metric=classic_clean_laps&riders=two").json()["total"], 0)
            best = self.client.get(base + "metric=paddock_sector_best&riders=one&sector=2").json()
            self.assertEqual([row["lap_number"] for row in best["records"]], [2, 3])
            self.assertTrue(all(row["contributing_sectors"] == [2] for row in best["records"]))
            benchmark = self.client.get(base + "metric=paddock_sector_benchmark&sector=4").json()
            self.assertEqual({(row["rider_id"], row["lap_number"]) for row in benchmark["records"]},
                             {("one", 1), ("one", 3), ("two", 1)})
            self.assertEqual(self.client.get(base + "metric=paddock_sector_benchmark&riders=one").status_code, 422)
            self.assertEqual(self.client.get(base + "metric=classic_clean_laps&exclude_slow=0").status_code, 422)
            self.assertEqual(self.client.get(base + "metric=paddock_timed_laps&sector=1").status_code, 422)
            self.assertEqual(self.client.get(base + "category=intermediate").status_code, 404)
        self.db.execute("DELETE FROM laps WHERE session_id='session-0' AND rider_id='two'")
        boundary = self.client.get("/api/sessions/session-0/timing-evidence?metric=classic_clean_laps").json()
        self.assertEqual([row["lap_number"] for row in boundary["records"]], [1, 2, 6])

    def test_classic_sector_evidence_discloses_name_groups_and_nonfinite_values(self):
        for rider, name in (("id1", "Shared Name"), ("id2", "Shared Name"), ("id3", "Other")):
            self.db.execute("INSERT INTO riders VALUES (?, ?, NULL)", (rider, name))
        for rider, t1, t2, t3, t4 in (("id1", "7", "inf", "-inf", "nan"),
                                      ("id2", "2", "inf", "2", None),
                                      ("id3", "3", "9", "3", "4")):
            self.db.execute("INSERT INTO laps VALUES ('session-0',?,1,'100',?,?,?,?,NULL,0,1,NULL,NULL)",
                            (rider, t1, t2, t3, t4))
        for prefix in ("", "/paddock"):
            base = prefix + "/api/sessions/session-0/timing-evidence?"
            self.assertEqual(self.client.get(base + "metric=classic_sector_best&sector=1&riders=id1").status_code, 422)
            result = self.client.get(base + "metric=classic_sector_best&sector=1&riders=id1,id2").json()
            self.assertEqual(result["total"], 1)
            self.assertEqual(result["records"][0]["rider_id"], "id2")
            self.assertEqual(result["records"][0]["name_group_rider_ids"], ["id1", "id2"])
            self.assertEqual(result["records"][0]["contributing_sectors"], [1])
            infinity = self.client.get(base + "metric=classic_sector_best&sector=2&riders=id1,id2").json()
            self.assertEqual(infinity["total"], 2)
            self.assertEqual(infinity["records"][0]["sector_nonfinite"][1], "positive_infinity")
            self.assertIsNone(infinity["records"][0]["sectors"][1])
            negative = self.client.get(base + "metric=classic_sector_benchmark&sector=3").json()
            self.assertEqual(negative["total"], 1)
            self.assertEqual(negative["records"][0]["sector_nonfinite"][2], "negative_infinity")
            distribution = self.client.get(base + "metric=classic_sector_distribution&sector=4").json()
            self.assertEqual([row["rider_id"] for row in distribution["records"]], ["id3"])
            self.assertEqual(self.client.get(base + "metric=classic_sector_distribution").status_code, 422)
            self.assertEqual(self.client.get(base + "metric=classic_sector_benchmark&riders=id1").status_code, 422)
            self.assertEqual(self.client.get(base + "metric=classic_sector_best&riders=").json()["total"], 0)

    def test_unsupported_keys_are_rejected_before_database_access(self):
        with patch.object(preview_api, "query") as query:
            for endpoint in ["/seasons", "/events?season=2026", "/events/gp/sessions",
                             "/championship?season=2026", "/sessions/session-1/analysis"]:
                separator = "&" if "?" in endpoint else "?"
                for key in ["Moto2", "unknown", "premier' OR 1=1", ""]:
                    response = self.client.get(f"/api{endpoint}{separator}category={key}")
                    self.assertEqual(response.status_code, 422)
            query.assert_not_called()

    def test_official_current_standings_are_independent_not_a_final_title(self):
        data = self.client.get("/api/championship?season=2026&category=intermediate").json()
        self.assertEqual(data["standings"][0]["points"], 123)
        self.assertFalse(data["is_final"])
        self.assertEqual(data["standings_source"], "official")
        self.assertEqual(data["standings"][0]["series"], [])
        self.assertEqual(data["standings"][0]["wins"], 1)
        self.assertEqual(data["standings"][0]["number"], 21)
        self.assertIsNone(data["comeback"])
        self.assertIn("official source order", data["story"]["summary"])
        self.assertNotIn("verified", data["story"]["summary"])
        self.assertTrue(data["external_sources_used"])
        premier = self.client.get("/api/championship?season=2026").json()
        self.assertEqual(premier["standings"][0]["points"], 10)

    def test_external_supplementation_and_laps_preserve_source_specific_number(self):
        data = self.client.get("/api/sessions/session-1/analysis?category=intermediate").json()
        self.assertEqual(data["results"][0]["source_kind"], "official-api+external")
        self.assertEqual(data["laps"][0]["number"], 21)
        self.assertEqual(data["laps"][0]["lap_seconds"], 62.345)
        self.assertTrue({"time_ms", "gap_prev", "best_lap_number", "constructor_id",
                         "rider_number", "source_kind"}.issubset(data["results"][0]))
        self.db.execute("UPDATE dbo.vw_effective_classifications SET source_kind='external' WHERE session_id='session-1'")
        self.assertEqual(self.client.get("/api/sessions/session-1/analysis?category=intermediate").json()["results"][0]["source_kind"], "external")

    def test_historical_lineages_do_not_mix_with_distinct_extinct_classes(self):
        for index, label in enumerate(["500cc", "250cc", "125cc"]):
            self.db.execute("UPDATE sessions SET category=? WHERE session_id=?", (label, f"session-{index}"))
        for index, family in enumerate(["premier", "intermediate", "lightweight"]):
            rows = self.client.get(f"/api/events/gp/sessions?category={family}").json()
            self.assertEqual([row["session_id"] for row in rows], [f"session-{index}"])

    def test_official_current_table_does_not_hide_verified_premier_comeback(self):
        self.db.execute("INSERT INTO riders VALUES (?, 'Marc Marquez',93)", (preview_api.MARC_ID,))
        self.db.execute("UPDATE dbo.vw_effective_classifications SET points=102 WHERE session_id='session-0'")
        self.db.execute("INSERT INTO dbo.vw_effective_classifications VALUES ('session-0', ?, 2, 'team', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, 0, NULL, NULL, 'Bike', 93, 'official-api')",
                        (preview_api.MARC_ID,))
        self.db.execute("INSERT INTO championship_standings VALUES (2026,'MotoGP',1,'rider',102,'Bike','https://example.com',0)")
        self.db.execute("INSERT INTO championship_standings VALUES (2026,'MotoGP',2,?,0,'Bike','https://example.com',0)",
                        (preview_api.MARC_ID,))
        data = self.client.get("/api/championship?season=2026").json()
        self.assertTrue(data["comeback"]["verified_102"])
        self.assertEqual(data["story"]["headline"], "102 points behind.")
        self.assertFalse(data["is_final"])
        self.db.execute("UPDATE championship_standings SET points=200 WHERE category='MotoGP' AND position=2")
        data = self.client.get("/api/championship?season=2026").json()
        self.assertTrue(data["official_points_inconsistent"])
        self.assertEqual([row["points"] for row in data["standings"]], [102, 200])
        self.assertEqual([row["gap"] for row in data["standings"]], [None, None])
        self.assertIsNone(data["comeback"])
        self.assertEqual(data["story"]["metric_label"], "OFFICIAL RANK")
        self.assertEqual(data["story"]["kind"], "standings")
        self.assertNotEqual(data["story"]["headline"], "102 points behind.")
        self.assertFalse(data["is_final"])

    def test_non_monotonic_historical_points_preserve_ranks_without_a_winning_margin(self):
        for rider, name in [("ago", "Giacomo Agostini"), ("carruthers", "Kel Carruthers"),
                            ("pasolini", "Renzo Pasolini")]:
            self.db.execute("INSERT INTO riders VALUES (?,?,NULL)", (rider, name))
        for position, rider, points in [(1, "ago", 9), (2, "carruthers", 28), (3, "pasolini", 46)]:
            self.db.execute("INSERT INTO championship_standings VALUES (1970,'350cc',?,?,?,'Bike','https://example.com',1)",
                            (position, rider, points))
        for prefix in ["", "/paddock"]:
            data = self.client.get(f"{prefix}/api/championship?season=1970&category=350cc").json()
            self.assertTrue(data["official_points_inconsistent"])
            self.assertFalse(data["is_final"])
            self.assertEqual([(row["position"], row["rider_id"], row["points"]) for row in data["standings"]],
                             [(1, "ago", 9), (2, "carruthers", 28), (3, "pasolini", 46)])
            self.assertEqual([row["gap"] for row in data["standings"]], [None, None, None])
            self.assertIsNone(data["comeback"])
            self.assertIn("source verification", data["points_warning"])
            self.assertIn("Period scoring or source discrepancies", data["points_warning"])
            self.assertEqual(data["story"]["metric_label"], "OFFICIAL RANK")
            self.assertEqual(data["story"]["metric"], 1)
            self.assertEqual(data["story"]["metric_note"], "Official rank")
            self.assertNotIn("verification", str(data["story"]))
            self.assertNotIn("discrepancies", str(data["story"]))
            self.assertNotIn("-19", str(data["story"]))
            self.assertNotIn("a narrow crown", str(data["story"]))
        self.db.execute("UPDATE championship_standings SET points=46 WHERE rider_id='ago'")
        self.db.execute("UPDATE championship_standings SET points=9 WHERE rider_id='carruthers'")
        self.db.execute("UPDATE championship_standings SET points=28 WHERE rider_id='pasolini'")
        data = self.client.get("/api/championship?season=1970&category=350cc").json()
        self.assertTrue(data["official_points_inconsistent"])
        self.assertEqual([row["gap"] for row in data["standings"]], [None, None, None])

    def test_sourced_1970_correction_preserves_raw_official_points_and_suppresses_margins(self):
        for rider, name, position, points in [
            ("ea0101ee-6b38-4d39-a466-fa83d2e1b36f", "Giacomo Agostini", 1, 9),
            ("b3668951-07a4-43f1-962a-8c4fde9dfe7a", "Kel Carruthers", 2, 28),
            ("pasolini", "Renzo Pasolini", 3, 46),
        ]:
            self.db.execute("INSERT INTO riders VALUES (?,?,NULL)", (rider, name))
            self.db.execute(
                "INSERT INTO championship_standings VALUES (1970,'350cc',?,?,?,'Bike','https://example.com',1)",
                (position, rider, points),
            )
        for prefix in ("", "/paddock"):
            data = self.client.get(f"{prefix}/api/championship?season=1970&category=350cc").json()
            self.assertEqual([row["points"] for row in data["standings"]], [90, 58, 46])
            self.assertEqual([row.get("source_points") for row in data["standings"]], [9, 28, None])
            self.assertTrue(data["official_points_inconsistent"])
            self.assertTrue(all(row["gap"] is None for row in data["standings"]))
            self.assertIn("best six", data["points_correction"]["note"])
            for language, caption in (("es", "seis mejores carreras"), ("it", "sei migliori gare")):
                translated = self.client.get(f"{prefix}/api/championship?season=1970&category=350cc&lang={language}").json()
                self.assertIn(caption, translated["points_correction"]["note"])
                self.assertEqual(translated["standings"], data["standings"])
                self.assertEqual(translated["points_correction"]["source_url"], data["points_correction"]["source_url"])
        self.assertEqual(
            [row["points"] for row in self.db.execute(
                "SELECT points FROM championship_standings WHERE season_year=1970 AND category='350cc' ORDER BY position"
            )],
            [9, 28, 46],
        )

    def test_official_2025_table_preserves_evidence_backed_marc_story(self):
        self.db.execute("UPDATE events SET season_year=2025")
        self.db.execute("UPDATE riders SET rider_id=?, full_name='Marc Marquez'", (preview_api.MARC_ID,))
        self.db.execute("UPDATE dbo.vw_effective_classifications SET rider_id=?", (preview_api.MARC_ID,))
        for index in range(1, 11):
            self.db.execute("INSERT INTO sessions VALUES (?, 'gp', 'MotoGP', 'RAC', 'Race', NULL, ?, 'FINISHED', NULL, NULL, NULL)",
                            (f"race-{index}", index))
            self.db.execute("INSERT INTO dbo.vw_effective_classifications VALUES (?, ?, 1, 'team', 1, NULL, NULL, NULL, NULL, NULL, NULL, NULL, 25, NULL, NULL, 'Bike', 93, 'official-api')",
                            (f"race-{index}", preview_api.MARC_ID))
        self.db.execute("INSERT INTO championship_standings VALUES (2025,'MotoGP',1,?,500,'Bike','https://example.com',1)",
                        (preview_api.MARC_ID,))
        data = self.client.get("/api/championship?season=2025").json()
        self.assertFalse(data["is_final"])
        self.assertEqual(data["standings"][0]["points"], 500)
        self.assertEqual(data["story"]["headline"], "Back to the summit.")
        self.assertIn("motogp.com", data["story"]["context_url"])

    def test_missing_historical_finals_never_become_titles_from_race_points(self):
        self.db.execute("UPDATE events SET season_year=1969")
        self.db.execute("UPDATE sessions SET category='250cc' WHERE session_id='session-1'")
        data = self.client.get("/api/championship?season=1969&category=intermediate").json()
        self.assertEqual(data["standings"], [])
        self.assertFalse(data["is_final"])
        self.assertIn("Official final standings are unavailable", data["story"]["summary"])
        self.assertEqual(data["story"]["kind"], "coverage")
        self.assertEqual(data["coverage"], {
            "sessions": 1, "classified_sessions": 1, "classification_rows": 1, "lap_rows": 1,
        })
        self.assertEqual(len(self.client.get("/api/events?season=1969&category=intermediate").json()), 1)

    def test_coverage_counts_missing_classifications_without_cross_class_or_unfinished_rows(self):
        self.db.execute("UPDATE events SET season_year=1969")
        self.db.execute("INSERT INTO sessions VALUES ('missing','gp','Moto2','FP1','Practice',NULL,7,'FINISHED',NULL,NULL,NULL)")
        self.db.execute("INSERT INTO sessions VALUES ('future','gp','Moto2','RAC','Race',NULL,8,'NOTSTARTED',NULL,NULL,NULL)")
        data = self.client.get("/paddock/api/championship?season=1969&category=intermediate").json()
        self.assertEqual(data["coverage"], {
            "sessions": 2, "classified_sessions": 1, "classification_rows": 1, "lap_rows": 1,
        })
        empty = self.client.get("/paddock/api/championship?season=2000&category=80cc").json()
        self.assertEqual(empty["coverage"], {
            "sessions": 0, "classified_sessions": 0, "classification_rows": 0, "lap_rows": 0,
        })

    def test_historical_official_rank_and_points_win_over_augmented_race_totals(self):
        self.db.execute("UPDATE events SET season_year=1969")
        self.db.execute("UPDATE sessions SET category='125cc' WHERE session_id='session-2'")
        self.db.execute("INSERT INTO championship_standings VALUES (1969,'125cc',1,'rider',46,'Bike','https://example.com',1)")
        data = self.client.get("/api/championship?season=1969&category=lightweight").json()
        self.assertFalse(data["is_final"])
        self.assertEqual(data["standings"][0]["points"], 46)
        self.assertEqual(data["rounds"], [])
        self.assertIsNone(data["standings"][0]["wins"])

    def test_standings_only_season_and_known_empty_family(self):
        self.db.execute("INSERT INTO championship_standings VALUES (1967,'80cc',1,'rider',40,'Bike','https://example.com',1)")
        self.assertEqual(self.client.get("/api/seasons?category=80cc").json(), [2026, 1967])
        self.assertEqual(self.client.get("/api/events?season=2000&category=80cc").json(), [])


class LocalizationTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(preview_api.app)

    def test_language_only_changes_authored_text_not_championship_evidence(self):
        responses = []
        rows = [raw_standing(points=99.5)]
        lifecycle = {(2032, "MotoGP"): {"status": "unknown", "evidence": None}}
        for prefix in ("", "/paddock"):
            for language in ("en", "es", "it"):
                with patch.object(preview_api, "query", side_effect=[rows, []]), \
                     patch.object(preview_api, "lifecycle_for_standings", return_value=lifecycle), \
                     patch.object(preview_api, "season_activity_status", return_value="unknown"):
                    response = self.client.get(f"{prefix}/api/championship?season=2032&category=premier&lang={language}")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers["Content-Language"], language)
                body = response.json()
                if language != "en":
                    self.assertIn("99,5", body["story"]["summary"])
                    self.assertNotEqual(body["story"]["headline"], responses[0]["story"]["headline"])
                self.assertIn("one", body["story"]["headline"])
                responses.append(body)
        for body in responses[1:]:
            self.assertEqual({k: v for k, v in body.items() if k != "story"},
                             {k: v for k, v in responses[0].items() if k != "story"})
            self.assertEqual(body["story"]["kind"], responses[0]["story"]["kind"])
            self.assertEqual(body["story"]["metric"], 99.5)

    def test_invalid_and_repeated_language_reject_before_querying(self):
        with patch.object(preview_api, "query") as query:
            for suffix in ("lang=fr", "lang=es&lang=it", "lang=en&lang=en"):
                self.assertEqual(self.client.get(f"/api/seasons?{suffix}").status_code, 422)
            query.assert_not_called()

    def test_concurrent_languages_are_isolated_and_default_remains_english(self):
        from concurrent.futures import ThreadPoolExecutor
        expected = ["Unsupported category family.", "Familia de categorías no admitida.",
                    "Famiglia di categorie non supportata."]
        with ThreadPoolExecutor(max_workers=3) as pool:
            responses = list(pool.map(
                lambda language: self.client.get(f"/api/seasons?category=wrong&lang={language}").json()["detail"],
                ("en", "es", "it"),
            ))
        self.assertEqual(responses, expected)
        self.assertEqual(self.client.get("/api/seasons?category=wrong").json()["detail"], expected[0])
        self.assertEqual(preview_api.request_language.get(), "en")

    def test_database_error_retains_request_language_after_dependency_teardown(self):
        with patch.object(preview_api, "query", side_effect=pyodbc.Error("fixture failure")), \
             self.assertLogs("preview_api", level="ERROR"):
            response = self.client.get("/paddock/api/seasons?lang=it")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["detail"],
                         "Il servizio dati non è disponibile. Riprova tra un momento.")

    def test_authored_template_coverage_interpolation_and_explicit_fallback(self):
        import ast
        from collections import Counter
        from string import Formatter
        from preview_i18n import MESSAGES, translate
        def fields(text):
            return Counter((name, spec, conversion) for _, name, spec, conversion in Formatter().parse(text)
                           if name is not None)
        for template, entry in MESSAGES.items():
            self.assertEqual(set(entry), {"es", "it"})
            for translation in entry.values():
                self.assertEqual(fields(template), fields(translation), template)
        tree = ast.parse(Path(preview_api.__file__).read_text(encoding="utf-8"))
        for call in ast.walk(tree):
            if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "translate" \
                    and isinstance(call.args[0], ast.Constant):
                self.assertIn(call.args[0].value, MESSAGES)
        template = "After {p0}, Marc Marquez was 102 points behind the strongest rival. His latest margin is {p1:+g} points. The timeline includes every imported Sprint and Grand Prix."
        self.assertIn("-0,5", translate(template, language="es", p0="VAL / Race", p1=-0.5))
        with self.assertLogs("preview_i18n", level="WARNING"):
            self.assertEqual(translate("Uncatalogued {rider}", language="it", rider="{not_recursive}"),
                             "Uncatalogued {not_recursive}")
        with self.assertRaises(KeyError):
            translate(template, language="es", p0="VAL")


if __name__ == "__main__":
    unittest.main()
