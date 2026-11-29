import { useState } from 'react'
import { useResource } from './api'
import { savedQ2Evidence, writeQ2Evidence } from './drillDown'
import type { Q2EvidenceScope } from './drillDown'
import { profilePath, seasonCategory } from './selection'
import { SourceNote } from './PageNotes'

interface Q2Records {
  metric: string
  total: number
  observed_events: number
  limit: number
  offset: number
  records: { event_id: string; event_name: string; short_name: string; class: string; pole: boolean;
    classifications: { session_id: string; session_number: number; position: number | null;
      contributes: boolean; source_kind: string | null; source_url: string | null }[] }[]
}

export default function Q2Evidence({ riderId, scope, params, close }: {
  riderId: string; scope: Q2EvidenceScope; params: URLSearchParams; close: () => void
}) {
  const [offset, setOffsetValue] = useState(() => {
    const saved = typeof window !== 'undefined' ? savedQ2Evidence(window.history?.state?.paddock?.q2Evidence) : undefined
    return saved?.riderId === riderId && JSON.stringify(saved.scope) === JSON.stringify(scope) ? saved.offset : 0
  })
  const setOffset = (next: number) => { writeQ2Evidence(riderId, scope, next); setOffsetValue(next) }
  const query = new URLSearchParams({ season: String(scope.season), category: scope.category, metric: scope.metric, limit: '50', offset: String(offset) })
  const resource = useResource<Q2Records>(`/api/riders/${encodeURIComponent(riderId)}/q2-evidence?${query}`)
  const data = resource.data
  return <section className="panel race-evidence" aria-label="Contributing Q2 records" tabIndex={-1}>
    <div className="section-heading"><div><p className="eyebrow">THE Q2 PROXY / SOURCE RECORDS</p>
      <h2>{scope.season} / {seasonCategory(scope.category, scope.season)} · {scope.metric === 'poles' ? 'Recorded Q2 first-place events' : 'Observed coherent Q2 events'}</h2>
      <p>{scope.expected} source event/class groups · {scope.observed} observed in the source coverage</p></div>
      <button className="text-button" onClick={close}>Close Q2 records</button></div>
    {resource.loading && <p role="status">Loading contributing Q2 classifications…</p>}
    {resource.error && <p role="alert">{resource.error} <button className="text-button" onClick={resource.retry}>Try again</button></p>}
    {data && <>
      {(data.total !== scope.expected || data.observed_events !== scope.observed) && <p className="notice" role="status">Current Q2 evidence differs from the source summary or its observed coverage. Refresh the source before interpreting this proxy.</p>}
      <p>{data.total} matching event/class groups · {data.observed_events} observed groups · {data.records.length ? `${data.offset + 1}–${data.offset + data.records.length}` : 'none on this page'}</p>
      <div className="table-scroll"><table><thead><tr><th>Event / actual class</th><th>Exact Q2 classification</th><th>Raw rank</th><th>Contribution</th><th>Source</th></tr></thead>
        <tbody>{data.records.flatMap((event) => event.classifications.map((row) => <tr key={`${event.event_id}:${event.class}:${row.session_id}`}>
          <td>{event.short_name || event.event_name} / {event.class}<small>{event.pole ? 'One recorded first-place event' : 'Observed event, not a first-place event'}</small></td>
          <td><a href={profilePath(params, { view: 'results', season: String(scope.season), category: scope.category, class: event.class,
            event: event.event_id, session: row.session_id, highlight: riderId })}>Q2 · {row.session_id}</a></td>
          <td className="numeric">{row.position ?? '—'}</td><td>{row.contributes ? 'Coherent classified source row' : 'Invalid/unclassified row; does not count'}</td>
          <td>{row.source_url ? <a href={row.source_url} target="_blank" rel="noreferrer">{row.source_kind ?? 'Source'}</a> : row.source_kind ?? 'Unavailable'}</td>
        </tr>))}</tbody></table></div>
      {!data.total && <p role="status">No coherent contributing Q2 events are available in this exact scope.</p>}
      <div className="evidence-pagination"><button className="text-button" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - 50))}>Previous Q2 events</button>
        <button className="text-button" disabled={offset + data.records.length >= data.total} onClick={() => setOffset(offset + data.limit)}>Next Q2 events</button></div>
    </>}
    <SourceNote><p>Q2 first places are a supported-session proxy, not complete historical, official grid or penalty-adjusted poles.
      Repeated coherent Q2 rows in one event/class count once; conflicting or unclassified event groups are excluded from observed coverage.
      Invalid rows within an otherwise coherent group do not contribute. Missing imports are not zero poles, and observed coverage is not the complete calendar.</p></SourceNote>
  </section>
}
