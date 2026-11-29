import { useState } from 'react'
import { useResource } from './api'
import { evidencePath, readEvidence, writeEvidence } from './drillDown'
import type { EvidenceScope } from './drillDown'
import { profilePath, seasonCategory } from './selection'
import type { Category } from './selection'
import { SourceNote } from './PageNotes'

interface EvidenceRecord {
  season: number
  category: Category
  class: string
  event_id: string
  event_name: string
  short_name: string
  session_id: string
  session_type: string
  session_label: string
  session_number: number | null
  rider_id: string
  position: number | null
  points: number | null
  source_kind: string
  source_url: string | null
}

interface EvidenceResponse {
  metric: string
  total: number
  limit: number
  offset: number
  records: EvidenceRecord[]
}

const labels = {
  gp_wins: 'GP wins', gp_podiums: 'GP podiums, including wins', gp_other_podiums: 'Other GP podiums, excluding wins',
  gp_appearances: 'GP appearances', sprint_wins: 'Sprint wins', sprint_appearances: 'Sprint appearances',
} as const

export default function RaceEvidence({ riderId, riderName, scope, params, close }: {
  riderId: string; riderName: string; scope: EvidenceScope; params: URLSearchParams; close: () => void
}) {
  const [offset, setOffsetValue] = useState(() => {
    const saved = readEvidence(riderId)
    return saved && JSON.stringify(saved.scope) === JSON.stringify(scope) ? saved.offset : 0
  })
  const setOffset = (next: number) => {
    writeEvidence(riderId, scope, next)
    setOffsetValue(next)
  }
  const resource = useResource<EvidenceResponse>(evidencePath(riderId, scope, offset))
  const data = resource.data
  return <section className="panel race-evidence" aria-label="Contributing classifications" tabIndex={-1}>
    <div className="section-heading"><div><p className="eyebrow">THE CONTRIBUTING RECORDS</p>
      <h2>{riderName} · {labels[scope.metric]}</h2>
      <p>{scope.season ?? 'All available seasons'}{scope.category ? ` / ${scope.season ? seasonCategory(scope.category, scope.season) : scope.category}` : ' / supported classes'}
        {scope.circuit ? ' / selected circuit identity' : ''} · {scope.expected} in the source summary</p></div>
      <button className="text-button" onClick={close}>Close records</button></div>
    {resource.loading && <p role="status">Loading contributing classifications…</p>}
    {resource.error && <p role="alert">{resource.error} <button className="text-button" onClick={resource.retry}>Try again</button></p>}
    {data && <>
      {data.total !== scope.expected && <p className="notice" role="status">The current record count ({data.total}) differs from the source summary ({scope.expected}).
        These requests may reflect different snapshots; refresh the source report before interpreting the aggregate.</p>}
      <p>{data.total} contributing classifications · {data.records.length ? `${data.offset + 1}–${data.offset + data.records.length}` : 'none on this page'}</p>
      <div className="table-scroll"><table><thead><tr><th>Season / class</th><th>Exact session</th><th>Rank</th><th>Points</th><th>Source</th></tr></thead>
        <tbody>{data.records.map((record) => <tr key={`${record.session_id}:${record.rider_id}`}>
          <td>{record.season} / {record.class}</td>
          <td><a href={profilePath(params, { view: 'results', season: String(record.season), category: record.category,
            class: record.class, event: record.event_id, session: record.session_id, highlight: record.rider_id })}>
            {record.short_name || record.event_name} · {record.session_label} · {record.session_number ?? record.session_type}</a></td>
          <td className="numeric">{record.position == null ? '—' : `P${record.position}`}</td>
          <td className="numeric">{record.points ?? '—'}</td>
          <td>{record.source_url ? <a href={record.source_url} target="_blank" rel="noreferrer">{record.source_kind}</a> : record.source_kind}</td>
        </tr>)}</tbody></table></div>
      {!data.total && <p role="status">No contributing classifications are available in this exact scope.</p>}
      <div className="evidence-pagination">
        <button className="text-button" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - 50))}>Previous records</button>
        <button className="text-button" disabled={offset + data.records.length >= data.total} onClick={() => setOffset(offset + data.limit)}>Next records</button>
      </div>
    </>}
    <SourceNote><p>These are stored classified contributions, not certified complete-career totals. Grand Prix and Sprint remain separate.
      From 1990, GP metrics include only sessions awarding points. Podiums include wins; other podiums exclude wins.
      Null rank or points stays unavailable. Championship finality, timing coverage and Q2 proxy counts are not inferred from these records.</p></SourceNote>
  </section>
}
