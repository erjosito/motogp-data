"""Build Classic table links without resolving entities by ambiguous labels."""

from urllib.parse import urlencode
from uuid import UUID

import pandas as pd

from category_scope import CATEGORY_FAMILIES, canonical_category, normalize_category
from circuit_catalog import circuit_key


# LinkColumn has no target option. Only marked same-app report URLs are redirected.
SAME_TAB_LINKS_HTML = """<script>
(() => {
    const installed = Symbol.for("motogp.classic.sameTabLinks");
    if (window[installed]) return;
    window[installed] = true;
    const nativeOpen = window.open;
    let modified = false;
    for (const type of ["pointerdown", "pointerup", "mousedown", "mouseup", "click", "keydown"]) {
        document.addEventListener(type, event => {
            modified = event.ctrlKey || event.metaKey || event.shiftKey || event.altKey
                || event.button === 1;
            setTimeout(() => { modified = false; }, 0);
        }, true);
    }
    window.open = function(url, target, features) {
        if (!modified && target === "_blank" && typeof url === "string"
                && url.startsWith("?") && url.includes("#classic-report:")) {
            const destination = new URL(url, window.location.href);
            if (destination.origin === window.location.origin
                    && destination.pathname === window.location.pathname
                    && destination.hash.startsWith("#classic-report:")
                    && ["riders", "championship", "circuits", "results"]
                        .includes(destination.searchParams.get("view"))) {
                window.location.assign(destination.href);
                return null;
            }
        }
        return nativeOpen.apply(this, arguments);
    };
})();
</script>"""


def unique_labels(records, label, identity):
    groups = records.dropna(subset=[label, identity]).groupby(label)[identity]
    return {name: values.iloc[0] for name, values in groups if values.nunique() == 1}


def table_links(rows, *, language, family, labels, riders, circuits, source=None):
    """Return a copy and linked column names; unresolved columns remain text."""
    display = rows.copy()
    linked = []
    year_columns = {"season_year", "Year", "year", "season", "Season", labels["year"], labels["season"]}
    category_columns = {"category", "Category", labels["category"]}
    rider_columns = {"rider", "Rider", "Winner", "full_name", labels["rider"]}
    circuit_columns = {"circuit_name", "Circuit", "circuit_key", labels["circuit"]}
    session_columns = {"short_name", "gp", "session", "Session", "session_label", labels["grand_prix_label"]}

    def present(value):
        return pd.notna(value) and str(value).strip() != ""

    def first(row, columns):
        return next((row[column] for column in row.index
                     if column in columns and present(row[column])), None)

    def scope(row):
        params = {"category": family}
        category = first(row, category_columns)
        if category is not None:
            if normalize_category(str(category)) not in {
                normalize_category(actual) for classes in CATEGORY_FAMILIES.values() for actual in classes
            }:
                return None
            actual = canonical_category(str(category))
            match = next((key for key, classes in CATEGORY_FAMILIES.items() if actual in classes), None)
            if match is None:
                return None
            params.update(category=match, **{"class": actual})
        year = first(row, year_columns)
        if year is not None:
            try:
                numeric = float(year)
            except (ValueError, TypeError):
                return None
            if not numeric.is_integer() or not 1949 <= numeric <= 3000:
                return None
            params["season"] = int(numeric)
        return params

    def uuid(value):
        try:
            return str(UUID(str(value)))
        except (ValueError, TypeError, AttributeError):
            return None

    def destination(row, column):
        value = row[column]
        context = scope(row)
        if context is None:
            return None
        if column in rider_columns:
            identity = row.get("rider_id")
            if not present(identity):
                identity = riders.get(value)
            identity = uuid(identity)
            if identity is None:
                return None
            params = {"view": "riders", "rider": identity}
            # A source class/year is exact; an unscoped leaderboard opens the full career.
            if "class" in context:
                params.update(context)
        elif column in year_columns:
            if "season" not in context:
                return None
            params = {"season": context["season"], "view": "championship", **context}
        elif column in circuit_columns:
            key = row.get("circuit_key")
            if not present(key):
                name, place = row.get("circuit_name"), row.get("circuit_place")
                key = circuit_key(name, place) if present(name) and present(place) else circuits.get(value)
            if not present(key):
                return None
            params = {"view": "circuits", "circuit": key, **context}
        elif column in session_columns:
            identity = uuid(row.get("session_id"))
            if identity is None or row.get("session_status") != "FINISHED":
                return None
            params = {"view": "results", "session": identity, **context}
        else:
            return None
        params["lang"] = language
        # The fragment is display text only, never part of route validation.
        text = str(value).replace("\r", " ").replace("\n", " ")
        return f"?{urlencode(params)}#classic-report:{text}"

    candidates = year_columns | rider_columns | circuit_columns | session_columns
    for column in rows.columns:
        if column not in candidates:
            continue
        values = []
        for index, row in rows.iterrows():
            context = row
            if source is not None:
                context = pd.Series({**source.loc[index].to_dict(), **row.to_dict()})
            values.append(destination(context, column) if present(row[column]) else None)
        nonempty = rows[column].map(present)
        if nonempty.any() and all(value is not None for value, exists in zip(values, nonempty) if exists):
            display[column] = values
            linked.append(column)
    return display, linked
