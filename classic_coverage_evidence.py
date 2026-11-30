"""Bounded queries for the original Home coverage populations."""


def coverage_source_sql(metric, *, years=(), filter_label=False, label=None, offset=None):
    context = (
        "e.event_id,e.season_year,e.short_name,e.circuit_name,e.circuit_place,"
        "s.category,s.session_type,s.session_label,s.status AS session_status"
    )
    event_exists = "EXISTS (SELECT 1 FROM sessions s WHERE s.event_id=e.event_id)"
    predicates = []
    params = []
    label_column = None
    if metric in ("events", "country_events"):
        columns = "e.event_id,e.season_year,e.short_name,e.circuit_name,e.circuit_place,e.country_name"
        tables = "events e"
        predicates.append(event_exists)
        identity = ("event_id",)
        label_column = "e.country_name"
    elif metric in ("seasons", "circuits", "countries"):
        column = {"seasons": "season_year", "circuits": "circuit_name", "countries": "country_name"}[metric]
        columns = f"DISTINCT e.{column}"
        tables = "events e"
        predicates.extend([event_exists, f"e.{column} IS NOT NULL"])
        identity = (column,)
    elif metric in ("sessions", "races"):
        columns = f"s.session_id,{context}"
        tables = "sessions s LEFT JOIN events e ON e.event_id=s.event_id"
        identity = ("session_id",)
        label_column = "s.session_type"
        if metric == "races":
            predicates.append("s.session_type='RAC'")
    elif metric in ("classifications", "rider_wins", "constructor_wins"):
        columns = f"c.session_id,c.rider_id,c.position,c.points,c.status,c.source_kind,r.full_name AS rider,{context}"
        tables = "classifications c JOIN sessions s ON s.session_id=c.session_id"
        if metric == "constructor_wins":
            tables += " JOIN events e ON e.event_id=s.event_id"
            tables += " LEFT JOIN teams t ON t.team_id=c.team_id AND t.season_year=e.season_year"
            tables += " LEFT JOIN riders r ON r.rider_id=c.rider_id"
            label_column = "COALESCE(c.constructor_name,t.constructor)"
            columns += f",{label_column} AS constructor"
            predicates.append(f"{label_column} IS NOT NULL")
        else:
            tables += " LEFT JOIN events e ON e.event_id=s.event_id"
            tables += (" JOIN" if metric == "rider_wins" else " LEFT JOIN") + " riders r ON r.rider_id=c.rider_id"
            label_column = "r.full_name"
        if metric != "classifications":
            predicates.extend(["s.session_type='RAC'", "c.position=1"])
        identity = ("session_id", "rider_id")
    elif metric in ("laps", "sectors_t1", "without_t1"):
        columns = f"l.*,r.full_name AS rider,{context}"
        tables = ("laps l JOIN sessions s ON s.session_id=l.session_id"
                  " LEFT JOIN events e ON e.event_id=s.event_id"
                  " LEFT JOIN riders r ON r.rider_id=l.rider_id")
        if metric != "laps":
            predicates.append("l.t1 IS " + ("NOT NULL" if metric == "sectors_t1" else "NULL"))
        identity = ("session_id", "rider_id", "lap_number")
    elif metric == "participants":
        year_filter = ""
        if years:
            year_filter = f" WHERE e.season_year IN ({','.join('?' for _ in years)})"
            params.extend([*years, *years])
        tables = (
            "(SELECT c.rider_id FROM classifications c JOIN sessions s ON s.session_id=c.session_id"
            " LEFT JOIN events e ON e.event_id=s.event_id" + year_filter +
            " UNION SELECT l.rider_id FROM laps l JOIN sessions s ON s.session_id=l.session_id"
            " LEFT JOIN events e ON e.event_id=s.event_id" + year_filter + ") p"
        )
        columns = "p.rider_id"
        predicates.append("p.rider_id IS NOT NULL")
        identity = ("rider_id",)
    elif metric == "teams":
        columns = "t.team_id,t.season_year,t.team_name,t.constructor"
        tables = "teams t"
        predicates.append(
            "EXISTS (SELECT 1 FROM classifications c JOIN sessions s ON s.session_id=c.session_id"
            " JOIN events e ON e.event_id=s.event_id"
            " WHERE c.team_id=t.team_id AND e.season_year=t.season_year)"
        )
        identity = ("team_id", "season_year")
    else:
        raise ValueError("Unsupported coverage source metric")
    if years and metric != "participants":
        column = "t.season_year" if metric == "teams" else "e.season_year"
        predicates.append(f"{column} IN ({','.join('?' for _ in years)})")
        params.extend(years)
    if filter_label:
        if label_column is None:
            raise ValueError("This coverage population has no label filter")
        predicates.append(f"({label_column}=? OR ({label_column} IS NULL AND ? IS NULL))")
        params.extend([label, label])
    where = " WHERE " + " AND ".join(predicates) if predicates else ""
    population = f"SELECT {columns} FROM {tables}{where}"
    if offset is None:
        return f"SELECT COUNT(*) AS source_total FROM ({population}) coverage_population", params, identity
    if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0 or offset % 50:
        raise ValueError("Coverage offset must identify a 50-row page")
    order = ",".join(identity)
    return (
        f"SELECT *,COUNT(*) OVER () AS source_total FROM ({population}) coverage_population"
        f" ORDER BY {order} OFFSET ? ROWS FETCH NEXT 50 ROWS ONLY",
        [*params, offset], identity,
    )
