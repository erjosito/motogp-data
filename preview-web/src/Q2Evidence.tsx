import { useI18n } from './i18n'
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
  const { t, number } = useI18n()
  const [offset, setOffsetValue] = useState(() => {
    const saved = typeof window !== 'undefined' ? savedQ2Evidence(window.history?.state?.paddock?.q2Evidence) : undefined
    return saved?.riderId === riderId && JSON.stringify(saved.scope) === JSON.stringify(scope) ? saved.offset : 0
  })
  const setOffset = (next: number) => { writeQ2Evidence(riderId, scope, next); setOffsetValue(next) }
  const query = new URLSearchParams({ season: String(scope.season), category: scope.category, metric: scope.metric, limit: '50', offset: String(offset) })
  const resource = useResource<Q2Records>(`/api/riders/${encodeURIComponent(riderId)}/q2-evidence?${query}`)
  const data = resource.data
  return <section className="panel race-evidence" data-evidence="Contributing Q2 records" aria-label={t("Contributing Q2 records")} tabIndex={-1}>
    <div className="section-heading"><div><p className="eyebrow">{t("THE Q2 PROXY / SOURCE RECORDS")}</p>
      <h2>{scope.season} / {seasonCategory(scope.category, scope.season)} · {scope.metric === 'poles' ? t("Recorded Q2 first-place events") : t("Observed coherent Q2 events")}</h2>
      <p>{t('{expected} source event/class groups · {observed} observed in the source coverage', { expected: number(scope.expected), observed: number(scope.observed) })}</p></div>
      <button className="text-button" onClick={close}>{t("Close Q2 records")}</button></div>
    {resource.loading && <p role="status">{t("Loading contributing Q2 classifications…")}</p>}
    {resource.error && <p role="alert">{resource.error} <button className="text-button" onClick={resource.retry}>{t("Try again")}</button></p>}
    {data && <>
      {(data.total !== scope.expected || data.observed_events !== scope.observed) && <p className="notice" role="status">{t("Current Q2 evidence differs from the source summary or its observed coverage. Refresh the source before interpreting this proxy.")}</p>}
      <p>{t('{total} matching event/class groups · {observed} observed groups · {range}', { total: number(data.total), observed: number(data.observed_events), range: data.records.length ? `${number(data.offset + 1)}–${number(data.offset + data.records.length)}` : t("none on this page") })}</p>
      <div className="table-scroll"><table><thead><tr><th>{t("Event / actual class")}</th><th>{t("Exact Q2 classification")}</th><th>{t("Raw rank")}</th><th>{t("Contribution")}</th><th>{t("Source")}</th></tr></thead>
        <tbody>{data.records.flatMap((event) => event.classifications.map((row) => <tr key={`${event.event_id}:${event.class}:${row.session_id}`}>
          <td>{event.short_name || event.event_name} / {event.class}<small>{event.pole ? t("One recorded first-place event") : t("Observed event, not a first-place event")}</small></td>
          <td><a href={profilePath(params, { view: 'results', season: String(scope.season), category: scope.category, class: event.class,
            event: event.event_id, session: row.session_id, highlight: riderId })}>Q2 · {row.session_id}</a></td>
          <td className="numeric">{number(row.position)}</td><td>{row.contributes ? t("Coherent classified source row") : t("Invalid/unclassified row; does not count")}</td>
          <td>{row.source_url ? <a href={row.source_url} target="_blank" rel="noreferrer">{row.source_kind ?? t("Source")}</a> : row.source_kind ?? t('Unavailable')}</td>
        </tr>))}</tbody></table></div>
      {!data.total && <p role="status">{t("No coherent contributing Q2 events are available in this exact scope.")}</p>}
      <div className="evidence-pagination"><button className="text-button" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - 50))}>{t("Previous Q2 events")}</button>
        <button className="text-button" disabled={offset + data.records.length >= data.total} onClick={() => setOffset(offset + data.limit)}>{t("Next Q2 events")}</button></div>
    </>}
    <SourceNote><p>{t("Q2 first places are a supported-session proxy, not complete historical, official grid or penalty-adjusted poles. Repeated coherent Q2 rows in one event/class count once; conflicting or unclassified event groups are excluded from observed coverage. Invalid rows within an otherwise coherent group do not contribute. Missing imports are not zero poles, and observed coverage is not the complete calendar.")}</p></SourceNote>
  </section>
}
