import unittest
from classic_navigation import parse_link, resolve_link
from circuit_catalog import circuit_key


RIDER = "f55b433d-38b8-4d1d-bb3a-a709c82a0260"
SESSION = "00000000-0000-0000-0000-000000000001"
EVENT = "00000000-0000-0000-0000-000000000002"


class ClassicNavigationTests(unittest.TestCase):
    def test_rejects_malformed_and_unsupported_links(self):
        for values in [
            {"view": "results", "session": "not-an-id"},
            {"view": "championship", "season": "2026", "category": "500cc"},
            {"view": "laps", "session": SESSION, "return": "https://other.test"},
            {"view": "riders"}, {"view": "results", "event": EVENT},
            {"view": "riders", "rider": RIDER, "riders": f"{RIDER},{RIDER}"},
        ]:
            with self.subTest(values=values), self.assertRaises(ValueError):
                parse_link(values)

    def test_exact_session_source_context_and_conflicts(self):
        def query(sql, params):
            return [{"session_id": SESSION, "event_id": EVENT, "category": "500cc", "season_year": 2001}]
        link = parse_link({"view": "results", "session": SESSION, "event": EVENT,
                           "season": "2001", "category": "premier", "riders": ""})
        group, view, filters = resolve_link(link, query)
        self.assertEqual((group, view), ("nav_race", "viz_classification"))
        self.assertEqual(filters["_requested_session_id"], SESSION)
        self.assertEqual(filters["_requested_rider_ids"], [])
        for key, value in [("event", RIDER), ("season", 2002), ("category", "intermediate")]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                resolve_link({**link, key: value}, query)

    def test_rider_and_filter_context_must_be_supported(self):
        link = parse_link({"view": "riders", "rider": RIDER, "season": "2026", "category": "premier"})
        filters = resolve_link(link, lambda *args: [{"rider_id": RIDER, "category": "MotoGP"}])[2]
        self.assertEqual(filters["pp_yr"], 2026)
        self.assertEqual(filters["profile_categories"], ["MotoGP"])
        with self.assertRaises(ValueError):
            resolve_link(link, lambda *args: [])
        with self.assertRaises(ValueError):
            resolve_link({**link, "exclude_pit": "0"}, lambda *args: [{"rider_id": RIDER}])

    def test_profile_and_championship_reject_unavailable_scopes(self):
        for values in (
            {"view": "riders", "rider": RIDER, "season": "2026", "category": "premier"},
            {"view": "championship", "season": "2026", "category": "premier"},
        ):
            def query(sql, params):
                return [{"rider_id": RIDER}] if "SELECT rider_id FROM riders" in sql else []
            with self.subTest(values=values), self.assertRaises(ValueError):
                resolve_link(parse_link(values), query)

    def test_profile_without_family_uses_all_allowlisted_classes(self):
        calls = []
        def query(sql, params):
            calls.append((sql, params))
            return [{"rider_id": RIDER, "category": "MotoGP"}]
        filters = resolve_link(parse_link({"view": "riders", "rider": RIDER}), query)[2]
        self.assertEqual(filters["pp_yr"], "All")
        self.assertNotIn("profile_categories", filters)
        self.assertIn("'350cc'", calls[-1][0])
        self.assertEqual(calls[-1][1], [RIDER, RIDER])

    def test_championship_retains_exact_historical_class_after_availability_check(self):
        calls = []
        def query(sql, params):
            calls.append((sql, params))
            return [{"season_year": 1969}]
        link = parse_link({"view": "championship", "season": "1969",
                           "category": "350cc", "class": "350cc"})
        filters = resolve_link(link, query)[2]
        self.assertEqual(filters["_championship_class"], "350cc")
        self.assertEqual(filters["sel_year"], 1969)
        self.assertIn("s.category)), N'™', N'')=N'350cc'", calls[-1][0])
        self.assertIn("cs.category)), N'™', N'')=N'350cc'", calls[-1][0])
        family_filters = resolve_link(
            parse_link({"view": "championship", "season": "1969", "category": "intermediate"}), query
        )[2]
        self.assertIsNone(family_filters["_championship_class"])

    def test_exact_circuit_class_language_and_session_relationships(self):
        key = circuit_key("Circuito de Jerez - Ángel Nieto", "Jerez")
        def query(sql, params):
            if "SELECT event_id, circuit_name" in sql:
                return [dict(event_id=EVENT, circuit_name="Circuito de Jerez - Ángel Nieto",
                             circuit_place="Jerez", season_year=2026)]
            return [dict(session_id=SESSION, event_id=EVENT, category="MotoGP", season_year=2026)]
        values = dict(view="circuits", circuit=key, season="2026", category="premier",
                      **{"class": "MotoGP", "lang": "es"})
        group, view, filters = resolve_link(parse_link(values), query)
        self.assertEqual((group, view), ("nav_history", "viz_circuits"))
        self.assertEqual((filters["circuit_selection"], filters["_circuit_class"], filters["_circuit_year"]),
                         (key, "MotoGP", 2026))
        self.assertEqual(filters["_requested_circuit_key"], key)
        for patch in ({"circuit": "unrecognized"}, {"season": "2025"}, {"class": "Moto2"},
                      {"lang": "de"}, {"session": SESSION}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                resolve_link(parse_link({**values, **patch}), query)
        for patch in ({"class": "500cc"}, {"circuit": "unrecognized"}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                resolve_link(parse_link({**values, "view": "results", "session": SESSION, **patch}), query)
