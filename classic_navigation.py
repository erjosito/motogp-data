"""Strict existing-report deep links for the Classic dashboard."""

from uuid import UUID

from category_scope import CATEGORY_FAMILIES, canonical_category, category_sql


REPORTS = {
    "riders": ("nav_riders", "viz_profile"),
    "championship": ("nav_season", "viz_championship"),
    "results": ("nav_race", "viz_classification"),
    "laps": ("nav_race", "viz_laptimes"),
    "sectors": ("nav_race", "viz_sectors"),
}
KEYS = {"view", "season", "category", "rider", "event", "session", "riders",
        "exclude_pit", "exclude_slow", "highlight", "clawpilotTheme"}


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
    return parsed


def resolve_link(link, query):
    """Validate source relationships with parameterized, read-only queries."""
    filters = {}
    session = None
    if "session" in link:
        rows = query("""
            SELECT s.session_id, s.event_id, s.category, e.season_year
            FROM sessions s JOIN events e ON e.event_id=s.event_id WHERE s.session_id=?
        """, [link["session"]])
        if len(rows) != 1:
            raise ValueError("Requested session is unavailable")
        session = rows[0]
        actual = canonical_category(session["category"])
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
        if not query(f"""
            SELECT e.season_year FROM events e JOIN sessions s ON s.event_id=e.event_id
            WHERE e.season_year=? AND {category_sql(link['category'], 's.category')}
            UNION SELECT cs.season_year FROM championship_standings cs
            WHERE cs.season_year=? AND {category_sql(link['category'], 'cs.category')}
        """, [link["season"], link["season"]]):
            raise ValueError("Requested season/category has no stored records")
        filters.update(sel_year=link["season"], selected_category=link["category"],
                       _category_scope=link["category"])
    return (*REPORTS[link["view"]], filters)
