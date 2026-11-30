import ast
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import pandas as pd
from pandas.io.formats.style import Styler
from streamlit.testing.v1 import AppTest

from classic_navigation import parse_link
from classic_table_links import table_links, unique_labels
from circuit_catalog import circuit_key
from translations import get_translator


RIDER = "00000000-0000-0000-0000-000000000001"
OTHER = "00000000-0000-0000-0000-000000000002"
SESSION = "00000000-0000-0000-0000-000000000003"
LABELS = {key: get_translator("en")(key) for key in
          ("year", "season", "category", "rider", "circuit", "grand_prix_label")}


def build(rows, **kwargs):
    return table_links(rows, language="es", family="premier", labels=LABELS,
                       riders=kwargs.pop("riders", {}), circuits=kwargs.pop("circuits", {}), **kwargs)


def route(value):
    return parse_link({key: values[0] for key, values in parse_qs(
        urlsplit(value).query).items()})


class ClassicTableLinksTests(unittest.TestCase):
    def test_source_ids_class_and_year_override_ambiguous_names(self):
        rows = pd.DataFrame([dict(rider="Shared & Name", rider_id=RIDER,
                                  season_year=1969, category="250cc", points=None),
                             dict(rider="Shared & Name", rider_id=OTHER,
                                  season_year=1970, category="250cc", points=0)])
        original = rows.copy(deep=True)
        display, linked = build(rows)
        self.assertEqual(linked, ["rider", "season_year"])
        self.assertEqual(route(display.iloc[0].rider),
                         dict(view="riders", rider=RIDER, season=1969,
                              category="intermediate", **{"class": "250cc", "lang": "es"}))
        self.assertEqual(route(display.iloc[1].rider)["rider"], OTHER)
        self.assertEqual(route(display.iloc[0].season_year)["view"], "championship")
        pd.testing.assert_frame_equal(rows, original)
        pd.testing.assert_series_equal(display.points, rows.points)
        self.assertEqual(urlsplit(display.iloc[0].rider).fragment, "Shared & Name")

    def test_unscoped_rankings_and_ambiguous_labels(self):
        directory = pd.DataFrame({"full_name": ["Unique", "Shared", "Shared"],
                                  "rider_id": [RIDER, RIDER, OTHER]})
        identities = unique_labels(directory, "full_name", "rider_id")
        display, linked = build(pd.DataFrame({"Rider": ["Unique"], "Wins": [4]}), riders=identities)
        self.assertEqual(route(display.iloc[0].Rider), dict(view="riders", rider=RIDER, lang="es"))
        self.assertEqual(linked, ["Rider"])
        mixed = pd.DataFrame({"Rider": ["Unique", "Shared"]})
        display, linked = build(mixed, riders=identities)
        pd.testing.assert_frame_equal(display, mixed)
        self.assertEqual(linked, [])

    def test_circuit_and_gp_use_physical_source_context(self):
        rows = pd.DataFrame([dict(circuit_name="Sample Circuit", circuit_place="Sample City",
                                  short_name="SPA", session_id=SESSION, session_status="FINISHED",
                                  season_year=2001, category="500cc")])
        display, linked = build(rows)
        self.assertIn("circuit_name", linked)
        self.assertEqual(route(display.iloc[0].circuit_name)["circuit"],
                         circuit_key("Sample Circuit", "Sample City"))
        self.assertEqual(route(display.iloc[0].short_name)["session"], SESSION)
        self.assertEqual(route(display.iloc[0].short_name)["class"], "500cc")
        rows["session_status"] = "CANCELLED"
        display, linked = build(rows)
        self.assertEqual(display.iloc[0].short_name, "SPA")
        self.assertNotIn("short_name", linked)

    def test_localized_projection_uses_hidden_source_identity(self):
        for language in ("en", "es", "it"):
            translator = get_translator(language)
            labels = {key: translator(key) for key in LABELS}
            source = pd.DataFrame([dict(rider_id=RIDER, category="Moto2", season_year=2026)])
            rows = pd.DataFrame({translator("rider"): ["Rider"], translator("year"): [2026]})
            display, linked = table_links(rows, language=language, family="premier",
                                          labels=labels, riders={}, circuits={}, source=source)
            self.assertEqual(route(display.iloc[0][translator("rider")])["category"], "intermediate")
            self.assertEqual(route(display.iloc[0][translator("year")])["lang"], language)
            self.assertEqual(len(linked), 2)

    def test_invalid_and_missing_context_is_not_linked(self):
        for row in [dict(rider="Rider", rider_id="invalid"),
                    dict(Year=2026.5), dict(Year=2026, category="mixed"),
                    dict(gp="SPA"), dict(circuit_name="Unknown")]:
            rows = pd.DataFrame([row])
            display, linked = build(rows)
            pd.testing.assert_frame_equal(display, rows)
            self.assertEqual(linked, [])

    def test_season_links_sort_chronologically_across_classes(self):
        rows = pd.DataFrame({"Year": [2026, 1969, 1984], "category": ["MotoGP", "350cc", "80cc"]})
        display, _ = build(rows)
        self.assertEqual([route(value)["season"] for value in sorted(display.Year)], [1969, 1984, 2026])

    def test_renderer_keeps_styles_measurements_and_source_link_config(self):
        from streamlit import column_config
        tree = ast.parse(Path("dashboard.py").read_text(encoding="utf-8"))
        renderer = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                        and node.name == "render_dataframe")
        runtime = Mock(session_state={"selected_category": "premier"}, column_config=column_config)
        namespace = dict(st=runtime, pd=pd, Styler=Styler, deepcopy=deepcopy,
                         t=get_translator("en"), lang="en", table_links=table_links,
                         table_rider_identities=Mock(), table_circuit_identities=Mock())
        exec(compile(ast.Module(body=[renderer], type_ignores=[]), "renderer", "exec"), namespace)
        rows = pd.DataFrame(dict(rider=["Rider"], rider_id=[RIDER], position=[1], points=[25],
                                 source_url=["https://example.org/source"]))
        styled = rows.style.apply(lambda row: ["color: red"] * len(row), axis=1)
        source_config = column_config.LinkColumn("Source")
        namespace["render_dataframe"](styled, hide_index=True, height=500,
                                      column_config={"source_url": source_config, "rider_id": None})
        result = runtime.dataframe.call_args
        self.assertIsInstance(result.args[0], Styler)
        self.assertIn("color: red", result.args[0].to_html())
        self.assertEqual(result.args[0].data.points.tolist(), [25])
        self.assertEqual(route(result.args[0].data.rider.iloc[0])["rider"], RIDER)
        self.assertEqual(result.kwargs["column_config"]["source_url"], source_config)
        self.assertEqual(result.kwargs["height"], 500)
        pd.testing.assert_frame_equal(styled.data, rows)
        namespace["table_rider_identities"].assert_not_called()

    def test_native_streamlit_table_serializes_link_labels_and_destination(self):
        tree = ast.parse(Path("dashboard.py").read_text(encoding="utf-8"))
        renderer = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                        and node.name == "render_dataframe")
        script = """
import pandas as pd
from pandas.io.formats.style import Styler
from copy import deepcopy
import streamlit as st
from classic_table_links import table_links
from translations import get_translator
t = get_translator("it")
lang = "it"
""" + ast.unparse(renderer) + f"""
rows = pd.DataFrame([dict(rider="Rider & Name", rider_id="{RIDER}",
                         season_year=2001, category="500cc", points=25)])
render_dataframe(rows, hide_index=True)
"""
        app = AppTest.from_string(script).run()
        self.assertFalse(app.exception)
        table = app.dataframe[0]
        self.assertEqual(route(table.value.rider.iloc[0])["rider"], RIDER)
        self.assertEqual(route(table.value.season_year.iloc[0])["class"], "500cc")
        self.assertEqual(table.value.points.tolist(), [25])
        import json
        config = json.loads(table.proto.columns)
        self.assertEqual(config["rider"]["type_config"]["type"], "link")
        self.assertEqual(config["rider"]["type_config"]["display_text"], "#(.*)$")


if __name__ == "__main__":
    unittest.main()
