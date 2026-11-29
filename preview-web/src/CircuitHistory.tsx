import { useState } from 'react'
import { useResource } from './api'
import { CircuitGraphic } from './VisualContext'
import type { CircuitContextData } from './VisualContext'
import { categories, profilePath, seasonCategory } from './selection'
import type { Category } from './selection'
import { SourceNote } from './PageNotes'
import { savedCircuitHistory } from './drillDown'

interface CircuitEvent {
  event_id: string
  season: number
  short_name: string
  event_name: string
  circuit_name: string
  circuit_place: string | null
  country_name: string | null
  circuit_key: string
  sessions: { event_id: string; session_id: string; class: string; session_type: string;
    session_number: number | null; session_label: string; session_date: string | null }[]
}

interface CircuitEvents {
  circuit_key: string
  category: Category
  total: number
  limit: number
  offset: number
  events: CircuitEvent[]
}

export default function CircuitHistory({ params, category }: { params: URLSearchParams; category: Category }) {
  const key = params.get('circuit')
  const year = params.has('season') ? Number(params.get('season')) : undefined
  const actualClass = params.get('class') ?? undefined
  const [offset, setOffsetValue] = useState(() => {
    const saved = typeof window !== 'undefined' && window.history
      ? savedCircuitHistory(window.history.state?.paddock?.circuitHistory) : undefined
    return saved?.circuit === key && saved.category === category && saved.season === year && saved.class === actualClass ? saved.offset : 0
  })
  const setOffset = (next: number) => {
    window.history.replaceState({ ...window.history.state, paddock: { ...window.history.state?.paddock,
      circuitHistory: { circuit: key, category, ...(year == null ? {} : { season: year }),
        ...(actualClass == null ? {} : { class: actualClass }), offset: next },
    } }, '')
    setOffsetValue(next)
  }
  const query = new URLSearchParams({ category, limit: '50', offset: String(offset) })
  if (year != null) query.set('season', String(year))
  if (params.has('class')) query.set('class', params.get('class')!)
  const events = useResource<CircuitEvents>(key ? `/api/circuits/${encodeURIComponent(key)}/events?${query}` : null)
  const context = useResource<CircuitContextData>(key ? `/api/circuits/${encodeURIComponent(key)}/context` : null)
  const data = events.data
  if (!key) return <section className="panel"><h1>Circuit history.</h1><p>Open a circuit from a race or rider venue record to preserve its exact identity.</p></section>
  const first = data?.events[0]
  return <>
    <div className="page-heading"><div><p className="eyebrow">THE CIRCUIT / STORED RACE HISTORY</p>
      <h1>{first?.circuit_name ?? 'Circuit history'}.</h1>
      <p>{[first?.circuit_place, first?.country_name].filter(Boolean).join(' · ')} · {year ?? 'All available years'} / {year ? seasonCategory(category, year) : categories[category]}</p></div></div>
    {context.data?.circuit?.id === key && <CircuitGraphic data={context.data} season={year ?? context.data.circuit.reference_season} />}
    {context.error && <p role="alert">{context.error} <button className="text-button" onClick={context.retry}>Retry reference</button></p>}
    <section className="panel"><div className="section-heading"><h2>Available race weekends</h2>
      {year != null && <a className="text-button" href={(() => {
        const allYears = new URLSearchParams(params)
        for (const child of ['season', 'event', 'session', 'class', 'highlight']) allYears.delete(child)
        return profilePath(allYears, { view: 'circuits', circuit: key })
      })()}>Explore all available years</a>}</div>
      <p>Only finished sessions with stored classifications or laps are navigable. This is archive coverage, not a complete circuit chronology.</p>
      {events.loading && <p role="status">Loading circuit history…</p>}
      {events.error && <p role="alert">{events.error} <button className="text-button" onClick={events.retry}>Try again</button></p>}
      {data && <>
        <p>{data.total} matching stored weekends · {data.events.length ? `${offset + 1}–${offset + data.events.length}` : 'none on this page'}</p>
        <div className="table-scroll"><table><thead><tr><th>Season</th><th>Grand Prix</th><th>Exact sessions / class</th></tr></thead>
          <tbody>{data.events.map((event) => <tr key={event.event_id}><td>
            <a href={profilePath(params, { view: 'championship', season: String(event.season), category })}>{event.season}</a></td>
            <td>{event.event_name}</td><td><div className="circuit-session-links">{event.sessions.map((session) =>
              <a key={session.session_id} href={profilePath(params, { view: 'results', season: String(event.season),
                category, circuit: key, class: session.class, event: event.event_id, session: session.session_id,
                ...(params.get('rider') ? { highlight: params.get('rider')! } : {}) })}>
                {session.class} · {session.session_label} · {session.session_number ?? session.session_type}</a>)}</div></td></tr>)}</tbody>
        </table></div>
        {!data.total && <p role="status">No navigable sessions are stored for this exact circuit and category scope.</p>}
        <div className="evidence-pagination"><button className="text-button" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - 50))}>Previous weekends</button>
          <button className="text-button" disabled={offset + data.events.length >= data.total} onClick={() => setOffset(offset + data.limit)}>Next weekends</button></div>
      </>}
    </section>
    <SourceNote><p>Circuit identity: {key}. The event list follows stored event/session identities, not display-name joins.
      Any shown {context.data?.circuit?.reference_season ?? 'modern'} reference is not the layout used by historical races.
      Historical track lengths, sector positions, direction and layout changes are not reconstructed from these records.</p></SourceNote>
  </>
}
