from copy import deepcopy
from datetime import date
from decimal import Decimal
import hashlib
import json
import unittest
from unittest.mock import MagicMock, patch
from urllib.parse import urlencode

import import_standings as standings


def fixture(year=2013):
    season = {"id": "season", "year": year, "current": year == 2026}
    params = {"seasonUuid": "season", "categoryUuid": "category"}
    return {
        "version": 1, "year": year, "category": "MotoGP\u2122",
        "season": season, "source_category": {"id": "category", "name": "MotoGP\u2122"},
        "events": [{
            "id": "event", "season": season, "short_name": "POR",
            "date_end": f"{year}-11-22", "status": "FINISHED", "test": False,
        }],
        "checked_on": "2026-11-27", "fetched_at": "2026-11-27T20:00:00Z",
        "is_final": year != 2026, "params": params,
        "source_url": standings.loader.API_BASE_URL + "/standings?" + urlencode(params),
        "standings_available": True,
        "standings": {
            "file": f"https://resources.motogp.com/files/results/{year}/POR/MotoGP/RAC/worldstanding.pdf",
            "classification": [{
                "rider": {"id": "marc", "full_name": "Marc Marquez", "number": 93},
                "position": 1, "points": 334, "constructor": {"id": "honda", "name": "Honda"},
                "team": {"season": season},
            }],
        },
    }


class StandingsImportTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(standings.season_lifecycle, "_installed", return_value=False)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_sorted_snapshot_cache_round_trip_preserves_query_identity(self):
        data = json.loads(json.dumps(fixture(), sort_keys=True))
        standings.validate_snapshot(data)
        data["source_url"] += "&seasonUuid=other"
        with self.assertRaisesRegex(ValueError, "provenance"):
            standings.validate_snapshot(data)

    def test_current_clinched_title_does_not_make_final_table(self):
        data = fixture(2026)
        data["events"].append({
            "id": "future", "season": data["season"], "short_name": "VAL",
            "date_end": "2026-11-29", "status": "FINISHED", "test": False,
        })
        self.assertEqual(standings.validate_snapshot(data), data)
        data["is_final"] = True
        with self.assertRaisesRegex(ValueError, "marked final"):
            standings.validate_snapshot(data)

    def test_rejects_future_document_even_when_api_calls_event_finished(self):
        data = fixture(2026)
        data["events"][0]["date_end"] = "2026-11-29"
        with self.assertRaisesRegex(ValueError, "future or unknown"):
            standings.validate_snapshot(data)

    def test_explicit_same_day_current_event_requires_matching_race_document(self):
        data = fixture(2026)
        data["checked_on"] = "2026-11-29"
        data["events"][0].update(short_name="VAL", date_end="2026-11-29", status="CURRENT")
        data["standings"]["file"] = data["standings"]["file"].replace("/POR/", "/VAL/")
        with self.assertRaisesRegex(ValueError, "future or unknown"):
            standings.validate_snapshot(data)
        data["operator_current_event"] = {"event_id": "event", "note": "Operator requested event completion"}
        standings.validate_snapshot(data)
        for mutation in ("wrong_event", "future", "cancelled", "sprint", "empty", "no_note"):
            with self.subTest(mutation=mutation):
                invalid = deepcopy(data)
                if mutation == "wrong_event":
                    invalid["operator_current_event"]["event_id"] = "other"
                elif mutation == "future":
                    invalid["events"][0]["date_end"] = "2026-11-30"
                elif mutation == "cancelled":
                    invalid["events"][0]["status"] = "CANCELLED"
                elif mutation == "sprint":
                    invalid["standings"]["file"] = invalid["standings"]["file"].replace("/RAC/", "/SPR/")
                elif mutation == "empty":
                    invalid["standings"]["classification"] = []
                    invalid["standings_available"] = False
                else:
                    invalid["operator_current_event"]["note"] = " "
                with self.assertRaises(ValueError):
                    standings.validate_snapshot(invalid)
        self.assertFalse(data["is_final"])

    def test_current_event_override_allows_only_supported_classes(self):
        data = fixture(2026)
        data["checked_on"] = "2026-11-29"
        data["events"][0].update(short_name="VAL", date_end="2026-11-29", status="CURRENT")
        data["operator_current_event"] = {"event_id": "event", "note": "Operator declaration"}
        for category in ("Moto2", "Moto3"):
            with self.subTest(category=category):
                candidate = deepcopy(data)
                candidate["category"] = candidate["source_category"]["name"] = category
                candidate["standings"]["file"] = candidate["standings"]["file"].replace(
                    "/POR/MotoGP/", f"/VAL/{category}/",
                )
                standings.validate_snapshot(candidate)
                del candidate["operator_current_event"]
                with self.assertRaises(ValueError):
                    standings.validate_snapshot(candidate)

    def test_historical_standings_refresh_preserves_race_snapshot_and_ownership(self):
        data = fixture(2026)
        data["checked_on"] = "2026-11-29"
        data["category"] = data["source_category"]["name"] = "Moto2"
        data["events"][0].update(short_name="VAL", date_end="2026-11-29", status="CURRENT")
        data["standings"]["file"] = data["standings"]["file"].replace("/POR/MotoGP/", "/VAL/Moto2/")
        data["operator_current_event"] = {"event_id": "event", "note": "Operator declaration"}
        old = {
            "year": 2026, "category": "Moto2", "season_id": "season",
            "events": [{"race": "unchanged"}], "skipped_events": [],
            "standings": deepcopy(data["standings"]), "standings_url": data["source_url"],
            "fetched_at": "old",
        }
        old["standings"]["classification"][0]["points"] = 300
        original = deepcopy(old)
        conn = MagicMock()

        def execute(query, *args):
            cursor = MagicMock()
            fingerprint = hashlib.sha256(json.dumps(
                {key: value for key, value in old.items() if key != "fetched_at"},
                ensure_ascii=True, sort_keys=True,
            ).encode("utf-8")).hexdigest()
            cursor.fetchone.return_value = (json.dumps(old), fingerprint) if query.startswith("SELECT source_payload") else None
            cursor.fetchall.return_value = [("marc",)] if query == "SELECT rider_id FROM riders" else []
            return cursor

        conn.execute.side_effect = execute
        def rows(snapshot):
            entry = snapshot["standings"]["classification"][0]
            return [("marc", 1, Decimal(str(entry["points"])), "honda", "Honda",
                     snapshot.get("standings_url", snapshot.get("source_url")), json.dumps(entry))]

        with patch.object(standings.season_lifecycle, "_standing_rows", side_effect=[rows(old), rows(data)]), \
                patch.object(standings, "verify_standings"), \
                patch.object(standings.season_lifecycle, "invalidate_changed_confirmation") as invalidate:
            self.assertEqual(standings.persist_historical_standings(conn, data), "imported")
        update = next(call for call in conn.execute.call_args_list if call.args[0].startswith("UPDATE historical_imports"))
        stored = json.loads(update.args[3])
        self.assertEqual(stored["events"], original["events"])
        self.assertEqual(stored["standings_refresh"]["previous"]["standings"], original["standings"])
        self.assertNotIn("standings_available", stored["standings_refresh"]["previous"])
        self.assertEqual(stored["standings_refresh"]["snapshot"], data)
        self.assertEqual(stored["standings"], data["standings"])
        self.assertNotIn("event_count", update.args[0])
        invalidate.assert_called_once_with(conn, 2026, "Moto2")

        for error in ("missing owner", "bad hash", "conflicting owner"):
            with self.subTest(error=error):
                def rejected_execute(query, *args):
                    cursor = execute(query, *args)
                    if query.startswith("SELECT source_payload"):
                        if error == "missing owner":
                            cursor.fetchone.return_value = None
                        elif error == "bad hash":
                            cursor.fetchone.return_value = (json.dumps(old), "0" * 64)
                    elif query.startswith("SELECT source_hash") and error == "conflicting owner":
                        cursor.fetchone.return_value = ("other owner",)
                    return cursor
                rejected = MagicMock()
                rejected.execute.side_effect = rejected_execute
                with self.assertRaises(ValueError):
                    standings.persist_historical_standings(rejected, data)
                rejected.cursor.assert_not_called()

        for error in ("explicit source gap", "different stored row"):
            with self.subTest(error=error):
                changed = deepcopy(old)
                if error == "explicit source gap":
                    changed["standings_available"] = False

                def changed_execute(query, *args):
                    cursor = execute(query, *args)
                    if query.startswith("SELECT source_payload"):
                        fingerprint = hashlib.sha256(json.dumps(
                            {key: value for key, value in changed.items() if key != "fetched_at"},
                            ensure_ascii=True, sort_keys=True,
                        ).encode("utf-8")).hexdigest()
                        cursor.fetchone.return_value = (json.dumps(changed), fingerprint)
                    return cursor

                rejected = MagicMock()
                rejected.execute.side_effect = changed_execute
                stored_rows = rows(old)
                if error == "different stored row":
                    stored_rows[0] = (*stored_rows[0][:2], Decimal("999"), *stored_rows[0][3:])
                with patch.object(standings.season_lifecycle, "_standing_rows", return_value=stored_rows), \
                        self.assertRaises(ValueError):
                    standings.persist_historical_standings(rejected, data)
                rejected.cursor.assert_not_called()

    def test_historical_document_must_match_last_uncancelled_event(self):
        data = fixture()
        data["events"].append({
            **data["events"][0], "id": "last", "short_name": "VAL", "date_end": "2013-11-29",
        })
        with self.assertRaisesRegex(ValueError, "last uncancelled"):
            standings.validate_snapshot(data)
        data["events"][-1]["status"] = "CANCELLED"
        standings.validate_snapshot(data)

    def test_empty_official_table_is_explicit_source_gap(self):
        data = fixture()
        data["standings"]["classification"] = []
        with self.assertRaisesRegex(ValueError, "source-gap"):
            standings.validate_snapshot(data)
        data["standings_available"] = False
        standings.validate_snapshot(data)

    def test_legacy_xml_document_layout_is_verified_when_pdf_absent(self):
        data = fixture(1990)
        data["category"] = data["source_category"]["name"] = "500cc"
        data["standings"]["file"] = None
        data["standings"]["xmlFile"] = (
            "https://resources.motogp.com/files/results/1990/500cc/POR/world%2Bstanding.xml"
        )
        standings.validate_snapshot(data)

    def test_api_xml_round_takes_precedence_over_stale_legacy_pdf_link(self):
        data = fixture(2000)
        data["category"] = data["source_category"]["name"] = "500cc"
        data["standings"]["file"] = (
            "https://resources.motogp.com/files/results/2000/500cc/VAL/world%2Bstanding.pdf"
        )
        data["standings"]["xmlFile"] = (
            "https://resources.motogp.com/files/results/2000/500cc/POR/world+standing.xml"
        )
        data["events"].append({
            **data["events"][0], "id": "earlier", "short_name": "VAL", "date_end": "2000-09-17",
        })
        standings.validate_snapshot(data)

    def test_latest_race_pdf_takes_precedence_over_stale_modern_xml(self):
        data = fixture()
        data["standings"]["xmlFile"] = (
            "https://resources.motogp.com/files/results/2013/VAL/MotoGP/RAC/worldstanding.XML"
        )
        data["events"].append({
            **data["events"][0], "id": "earlier", "short_name": "VAL", "date_end": "2013-09-17",
        })
        self.assertEqual(standings.document_evidence(data)["event_short"], "POR")
        standings.validate_snapshot(data)

    def test_explicit_2001_xml_rio_country_code_alias_does_not_generalize(self):
        data = fixture(2001)
        data["category"] = data["source_category"]["name"] = "500cc"
        data["standings"]["file"] = None
        data["events"][0]["short_name"] = "RIO"
        data["standings"]["xmlFile"] = (
            "https://resources.motogp.com/files/results/2001/500cc/BRA/world+standing.xml"
        )
        standings.validate_snapshot(data)
        data["standings"]["xmlFile"] = data["standings"]["xmlFile"].replace("/BRA/", "/XYZ/")
        with self.assertRaisesRegex(ValueError, "future or unknown"):
            standings.validate_snapshot(data)

    def test_preserves_official_anomalies_fractional_scores_and_source_payload(self):
        data = fixture()
        entries = data["standings"]["classification"]
        entries[0]["points"] = 9
        entries.append({
            **deepcopy(entries[0]), "rider": {"id": "other", "full_name": "Other"},
            "position": 2, "points": 28.5,
        })
        original = deepcopy(data)
        standings.validate_snapshot(data)
        values = standings.standings_values(data)
        self.assertEqual(values[1][2], Decimal("28.5"))
        self.assertEqual(data, original)

    def test_rejects_wrong_season_category_duplicate_rider_and_invalid_scores(self):
        for mutation in ("season", "category", "duplicate", "points"):
            with self.subTest(mutation=mutation):
                data = fixture()
                if mutation == "season":
                    data["events"][0]["season"] = {"id": "other", "year": 2013}
                elif mutation == "category":
                    data["category"] = "Moto2"
                elif mutation == "duplicate":
                    data["standings"]["classification"].append(
                        deepcopy(data["standings"]["classification"][0]),
                    )
                else:
                    data["standings"]["classification"][0]["points"] = float("nan")
                with self.assertRaises(ValueError):
                    standings.validate_snapshot(data)

    def test_fetch_only_calls_calendar_categories_and_standings(self):
        data = fixture(2026)
        calls = []

        def source(endpoint, params=None):
            calls.append(endpoint)
            return {
                "seasons": [data["season"]],
                "events": data["events"],
                "categories": [data["source_category"]],
                "standings": data["standings"],
            }[endpoint]

        result = standings.fetch_snapshot(2026, source, today=date(2026, 11, 27))
        self.assertFalse(result["is_final"])
        self.assertEqual(calls, ["seasons", "events", "categories", "standings"])

    def test_fetch_uses_declared_current_event_for_lower_class(self):
        data = fixture(2026)
        data["category"] = data["source_category"]["name"] = "Moto2"
        data["events"][0].update(short_name="VAL", date_end="2026-11-29", status="CURRENT")
        data["standings"]["file"] = data["standings"]["file"].replace("/POR/MotoGP/", "/VAL/Moto2/")
        calls = []

        def source(endpoint, params=None):
            calls.append((endpoint, params))
            return {"seasons": [data["season"]], "events": data["events"],
                    "categories": [data["source_category"]], "standings": data["standings"]}[endpoint]

        override = {"event_id": "event", "note": "Operator declaration"}
        result = standings.fetch_snapshot(2026, source, today=date(2026, 11, 29),
                                          category="Moto2", operator_current_event=override)
        self.assertEqual(result["operator_current_event"], override)
        self.assertEqual(calls[2], ("categories", {"eventUuid": "event"}))
        with self.assertRaises(ValueError):
            standings.fetch_snapshot(2026, source, today=date(2026, 11, 28),
                                     category="Moto2", operator_current_event=override)

    def test_persistence_never_calls_race_loaders_or_overwrites_existing_profiles(self):
        data = fixture()
        conn = MagicMock()

        def execute(query, *args):
            cursor = MagicMock()
            cursor.fetchone.return_value = None
            cursor.fetchall.return_value = [("marc",)] if query == "SELECT rider_id FROM riders" else []
            return cursor

        conn.execute.side_effect = execute
        with patch.object(standings, "verify_standings") as verify, \
                patch.object(standings.loader, "upsert_rider") as rider, \
                patch.object(standings.loader, "upsert_event") as event, \
                patch.object(standings.loader, "upsert_session") as session, \
                patch.object(standings.season_lifecycle, "invalidate_changed_confirmation") as invalidate:
            self.assertEqual(standings.persist(conn, data), "imported")
        invalidate.assert_called_once_with(conn, data["year"], data["category"])
        verify.assert_called_once()
        rider.assert_not_called()
        event.assert_not_called()
        session.assert_not_called()
        sql, parameters = conn.cursor.return_value.executemany.call_args.args
        self.assertEqual(sql, standings.STANDINGS_SQL)
        self.assertEqual(parameters[0][4], Decimal("334"))
        self.assertEqual(parameters[0][7], True)
        sql_text = " ".join(
            call.args[0] for call in conn.execute.call_args_list
        ) + " ".join(call.args[0] for call in conn.cursor.return_value.execute.call_args_list)
        self.assertNotIn("historical_imports", sql_text)
        self.assertNotIn("UPDATE events", sql_text)

    def test_unowned_existing_conflicting_standings_stop_before_writes(self):
        conn = MagicMock()

        def execute(query, *args):
            cursor = MagicMock()
            cursor.fetchone.return_value = None
            cursor.fetchall.return_value = (
                [("marc", 1, Decimal("333"), "honda", "Honda", True)]
                if query.startswith("SELECT rider_id,position") else []
            )
            return cursor

        conn.execute.side_effect = execute
        with self.assertRaisesRegex(ValueError, "refusing to overwrite"):
            standings.persist(conn, fixture())
        conn.cursor.assert_not_called()

    def test_verification_rejects_missing_or_different_stored_rows(self):
        conn = MagicMock()
        conn.execute.return_value.fetchall.return_value = []
        with self.assertRaisesRegex(ValueError, "differ"):
            standings.verify_standings(conn, fixture())
        conn.execute.return_value.fetchall.return_value = standings.standings_values(fixture())
        standings.verify_standings(conn, fixture())


if __name__ == "__main__":
    unittest.main()
