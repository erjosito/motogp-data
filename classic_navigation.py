"""Strict existing-report deep links for the Classic dashboard."""

from uuid import UUID

from category_scope import CATEGORY_FAMILIES, canonical_category, category_sql
from circuit_catalog import circuit_key


REPORTS = {
    "riders": ("nav_riders", "viz_profile"),
    "championship": ("nav_season", "viz_championship"),
    "results": ("nav_race", "viz_classification"),
    "laps": ("nav_race", "viz_laptimes"),
    "sectors": ("nav_race", "viz_sectors"),
    "circuits": ("nav_history", "viz_circuits"),
}
KEYS = {"view", "season", "category", "rider", "event", "session", "riders",
        "exclude_pit", "exclude_slow", "highlight", "clawpilotTheme", "circuit", "class", "lang"}


def parse_link(values):
    if not values:
        return None
    if set(values) - KEYS:
        raise ValueError("Unsupported navigation parameter")
    if values.get("view") not in REPORTS:
        raise ValueError("Unsupported report")
    parsed = dict(values)
    for key in ("rider", "event", "session", "highlight"):
        if key in parsed:
            parsed[key] = str(UUID(parsed[key]))
    if "riders" in parsed:
        parsed["riders"] = [str(UUID(value)) for value in parsed["riders"].split(",")] if parsed["riders"] else []
        if len(parsed["riders"]) != len(set(parsed["riders"])) or len(parsed["riders"]) > 100:
            raise ValueError("Invalid rider selection")
    if "season" in parsed:
        if not parsed["season"].isdigit() or not 1949 <= int(parsed["season"]) <= 3000:
            raise ValueError("Invalid season")
        parsed["season"] = int(parsed["season"])
    if "category" in parsed and parsed["category"] not in CATEGORY_FAMILIES:
        raise ValueError("Unsupported category")
    if "class" in parsed:
        actual = canonical_category(parsed["class"])
        if actual != parsed["class"]:
            raise ValueError("Class must use its canonical name")
        family = next(family for family, classes in CATEGORY_FAMILIES.items() if actual in classes)
        if "category" in parsed and parsed["category"] != family:
            raise ValueError("Class does not match the requested category")
        parsed["category"] = family
    if "lang" in parsed and parsed["lang"] not in ("en", "es", "it"):
        raise ValueError("Unsupported language")
    if "circuit" in parsed and (not parsed["circuit"] or len(parsed["circuit"]) > 512):
        raise ValueError("Invalid circuit key")
    for key in ("exclude_pit", "exclude_slow"):
        if key in parsed and parsed[key] not in ("0", "1"):
            raise ValueError("Invalid timing filter")
    if "clawpilotTheme" in parsed and parsed["clawpilotTheme"] not in ("light", "dark"):
        raise ValueError("Unsupported appearance")
    if parsed["view"] == "riders" and "rider" not in parsed:
        raise ValueError("A rider profile requires a rider ID")
    if parsed["view"] == "championship" and not {"season", "category"} <= parsed.keys():
        raise ValueError("A championship requires a season and category")
    if parsed["view"] in ("results", "laps", "sectors") and "session" not in parsed:
        raise ValueError("Race analysis requires an exact session ID")
    if parsed["view"] == "circuits" and "circuit" not in parsed:
        raise ValueError("A circuit report requires an exact circuit key")
    return parsed


def resolve_link(link, query):
    """Validate source relationships with parameterized, read-only queries."""
    filters = {}
    session = None
    if "circuit" in link:
        events = query("""
            SELECT event_id, circuit_name, circuit_place, season_year
            FROM events WHERE circuit_name IS NOT NULL AND circuit_place IS NOT NULL
        """, [])
        matches = [row for row in events if circuit_key(row["circuit_name"], row["circuit_place"]) == link["circuit"]
                   and ("season" not in link or row["season_year"] == link["season"])]
        if not matches:
            raise ValueError("Requested circuit key has no matching event context")
        if "event" in link and not any(str(row["event_id"]) == link["event"] for row in matches):
            raise ValueError("Event does not belong to the requested physical circuit")
        if link["view"] == "circuits":
            if any(key in link for key in ("rider", "riders", "event", "session", "highlight", "exclude_pit", "exclude_slow")):
                raise ValueError("Unsupported circuit-report context")
            family = link.get("category", "premier")
            filters.update(circuit_selection=link["circuit"], selected_category=family,
                           selected_scope_categories=[family], scope_categories=[family],
                           _category_scope=family, _circuit_year=link.get("season"),
                           _circuit_class=link.get("class"), _requested_circuit_key=link["circuit"])
            return (*REPORTS["circuits"], filters)
        if "session" not in link:
            raise ValueError("Circuit context on this report requires an exact session")
    if "session" in link:
        rows = query("""
            SELECT s.session_id, s.event_id, s.category, e.season_year
            FROM sessions s JOIN events e ON e.event_id=s.event_id WHERE s.session_id=?
        """, [link["session"]])
        if len(rows) != 1:
            raise ValueError("Requested session is unavailable")
        session = rows[0]
        if "circuit" in link and not any(str(row["event_id"]) == str(session["event_id"]) for row in matches):
            raise ValueError("Session does not belong to the requested physical circuit")
        actual = canonical_category(session["category"])
        if "class" in link and actual != link["class"]:
            raise ValueError("Session does not match the requested actual class")
        family = next((family for family, labels in CATEGORY_FAMILIES.items() if actual in labels), None)
        if family is None:
            raise ValueError("Requested session has an unsupported class")
        for key, expected in (("season", session["season_year"]), ("event", str(session["event_id"])),
                              ("category", family)):
            if key in link and link[key] != expected:
                raise ValueError("Session does not match the requested source context")
        filters.update(sel_year=session["season_year"], selected_category=family,
                       sel_event_id=str(session["event_id"]), _category_scope=family,
                       _requested_session_id=str(session["session_id"]),
                       _requested_event_id=str(session["event_id"]),
                       _linked_session_scope=str(session["session_id"]))
    elif "event" in link:
        raise ValueError("An event link must identify its exact session")
    identities = list(link.get("riders", []))
    identities += [link[key] for key in ("rider", "highlight") if key in link]
    for identity in set(identities):
        if not query("SELECT rider_id FROM riders WHERE rider_id=?", [identity]):
            raise ValueError("Requested rider is unavailable")
        if session and not query("""
            SELECT c.rider_id FROM dbo.vw_effective_classifications c
            WHERE c.session_id=? AND c.rider_id=?
            UNION SELECT l.rider_id FROM laps l WHERE l.session_id=? AND l.rider_id=?
        """, [link["session"], identity, link["session"], identity]):
            raise ValueError("Rider has no records in the requested session")
    if any(link.get(key) == "0" for key in ("exclude_pit", "exclude_slow")):
        raise ValueError("Classic timing reports require pit and slow-lap exclusion; this filter context is unsupported")
    if "riders" in link:
        filters["_requested_rider_ids"] = link["riders"]
    elif "rider" in link and session:
        filters["_requested_rider_ids"] = [link["rider"]]
    if "highlight" in link:
        filters["_requested_highlight"] = link["highlight"]
    if link["view"] == "riders":
        if "riders" in link or "session" in link or "highlight" in link:
            raise ValueError("Unsupported rider-profile context")
        families = (link["category"],) if "category" in link else tuple(CATEGORY_FAMILIES)
        session_scope = " OR ".join(f"({category_sql(family, 's.category')})" for family in families)
        final_scope = " OR ".join(f"({category_sql(family, 'cs.category')})" for family in families)
        if "class" in link:
            session_scope = f"({session_scope}) AND REPLACE(LTRIM(RTRIM(s.category)), N'™', N'')=N'{link['class']}'"
            final_scope = f"({final_scope}) AND REPLACE(LTRIM(RTRIM(cs.category)), N'™', N'')=N'{link['class']}'"
        year_predicate = " AND e.season_year=?" if "season" in link else ""
        final_year_predicate = " AND cs.season_year=?" if "season" in link else ""
        scope_params = [link["rider"]] + ([link["season"]] if "season" in link else [])
        available = query(f"""
            SELECT s.category FROM dbo.vw_effective_classifications c
            JOIN sessions s ON s.session_id=c.session_id JOIN events e ON e.event_id=s.event_id
            WHERE c.rider_id=? AND ({session_scope}){year_predicate}
            UNION SELECT cs.category FROM championship_standings cs
            WHERE cs.rider_id=? AND cs.is_final=1
            AND ({final_scope}){final_year_predicate}
        """, scope_params + scope_params)
        if not available:
            raise ValueError("Requested rider has no stored records in this season/category")
        filters.update(profile_rider=link["rider"], _profile_rider=link["rider"],
                       pp_yr=link.get("season", "All"))
        if "category" in link:
            filters["profile_categories"] = sorted({canonical_category(row["category"]) for row in available})
    elif link["view"] == "championship":
        if identities or session:
            raise ValueError("Unsupported championship context")
        actual_filter = f" AND REPLACE(LTRIM(RTRIM(s.category)), N'™', N'')=N'{link['class']}'" if "class" in link else ""
        final_filter = actual_filter.replace("s.category", "cs.category")
        if not query(f"""
            SELECT e.season_year FROM events e JOIN sessions s ON s.event_id=e.event_id
            WHERE e.season_year=? AND {category_sql(link['category'], 's.category')}{actual_filter}
            UNION SELECT cs.season_year FROM championship_standings cs
            WHERE cs.season_year=? AND {category_sql(link['category'], 'cs.category')}{final_filter}
        """, [link["season"], link["season"]]):
            raise ValueError("Requested season/category has no stored records")
        filters.update(sel_year=link["season"], selected_category=link["category"],
                       _category_scope=link["category"], _championship_class=link.get("class"))
    return (*REPORTS[link["view"]], filters)
