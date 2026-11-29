import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { useResource } from './api'
import { lapTime } from './data'
import { useEvidenceFocus } from './drillDown'
import { useI18n } from './i18n'
import { categoryPath, profilePath } from './selection'
import { resultSourceRecords, savedSourceEvidence, sourceIdentity, SourceContext } from './sourceRecords'
import type { SavedSourceEvidence, SourceRecord } from './sourceRecords'
import type { Analysis } from './types'

export function SourceEvidenceProvider({ params, children }: { params: URLSearchParams; children: ReactNode }) {
  const [saved, setSaved] = useState(() => typeof window === 'undefined' ? undefined : savedSourceEvidence(window.history?.state?.paddock?.sourceEvidence))
  const focus = useEvidenceFocus('Report source records')
  const identity = sourceIdentity(params)
  const persist = (next: SavedSourceEvidence | undefined) => {
    window.history.replaceState({ ...window.history.state, paddock: { ...window.history.state?.paddock, sourceEvidence: next } }, '')
    setSaved(next)
  }
  useEffect(() => {
    const restore = () => setSaved(savedSourceEvidence(window.history.state?.paddock?.sourceEvidence))
    window.addEventListener('popstate', restore)
    window.addEventListener('paddock-report-navigation', restore)
    return () => {
      window.removeEventListener('popstate', restore)
      window.removeEventListener('paddock-report-navigation', restore)
    }
  }, [])
  const active = saved?.source === identity ? saved : undefined
  return <SourceContext.Provider value={scope => {
    persist({ scope, source: identity, offset: 0 })
    focus.reveal()
  }}>
    {children}
    {active && <SourceEvidence key={JSON.stringify(active.scope)} saved={active} params={params}
      page={offset => persist({ ...active, offset })}
      close={() => { persist(undefined); focus.restore() }} />}
  </SourceContext.Provider>
}

function SourceEvidence({ saved, params, page, close }: {
  saved: SavedSourceEvidence; params: URLSearchParams; page: (offset: number) => void; close: () => void
}) {
  const { t, number, language } = useI18n()
  const { scope, offset } = saved
  const path = scope.path ? `${scope.path}&limit=50&offset=${offset}` : null
  const resource = useResource<{ total: number; records: SourceRecord[] }>(path)
  const analysis = useResource<Analysis>(scope.resultSession ? categoryPath(`/api/sessions/${encodeURIComponent(scope.resultSession)}/analysis`, scope.category) : null)
  const localRows = analysis.data && scope.resultMetric ? resultSourceRecords(analysis.data, scope.resultMetric) : undefined
  const data = localRows ? { total: localRows.length, records: localRows.slice(offset, offset + 50) } : resource.data
  const minimum = localRows?.length ? Math.min(...localRows.flatMap(row => row.seconds == null ? [] : [row.seconds])) : null
  const mismatch = data && ((scope.expected != null && scope.expected !== data.total) || (scope.resultMetric === 'fastest' && minimum !== scope.minimum))
  return <section className="panel race-evidence" data-evidence="Report source records" aria-label={t('Report source records')} tabIndex={-1}>
    <div className="section-heading"><div><h2>{t(scope.title)}</h2><p>{t(scope.description)}</p></div>
      <button className="text-button" onClick={close}>{t('Close source records')}</button></div>
    {(resource.loading || analysis.loading) && <p role="status">{t('Loading source records…')}</p>}
    {resource.error && <p role="alert">{resource.error} <button onClick={resource.retry}>{t('Try again')}</button></p>}
    {analysis.error && <p role="alert">{analysis.error} <button onClick={analysis.retry}>{t('Try again')}</button></p>}
    {mismatch && <p role="status">{t('The source cohort count changed. Reopen the source report before navigating these records.')}</p>}
    {data && <>
      <p>{t('{count} source records', { count: number(data.total) })} · {number(offset + (data.records.length ? 1 : 0))}–{number(offset + data.records.length)}</p>
      <div className="table-scroll"><table><thead><tr><th>{t('Raw source / identity')}</th><th>{t('Rider')}</th><th>{t('Class')}</th><th>{t('Points')}</th><th>{t('Recorded time')}</th><th>{t('Contributes to')}</th><th>{t('Exact session')}</th></tr></thead>
        <tbody>{data.records.map(record => <tr key={record.id}>
          <td>{record.kind}<small>{record.id}</small>{record.source_kind && <small>{record.source_kind}</small>}{record.status && <small>{record.status}</small>}{record.source_url && <a href={record.source_url} target="_blank" rel="noreferrer">{t('Source')}</a>}</td>
          <td>{record.rider ?? '—'}</td><td>{record.class ?? '—'}</td>
          <td>{number(record.points)}{record.derived && <small>{t('Raw points')}: {number(record.raw_points)}</small>}</td>
          <td>{record.lap_time ?? record.best_lap_time ?? (record.seconds != null ? lapTime(record.seconds, language) : '—')}</td>
          <td>{record.legacy_zero ? t('Missing score; original curve used zero') : record.missing_score ? t('Missing score; not zero') : record.contributes ? t('Included') : t('Input, not a minimum tie')}{record.derived && <small>{t('Derived / corrected value')}</small>}</td>
          <td>{record.session_id && record.event_id && record.class && !mismatch && record.kind !== 'missing-classification' ?
            <a href={profilePath(params, { view: 'results', season: String(scope.season), category: scope.category,
              class: record.class, event: record.event_id, session: record.session_id, ...(record.rider_id ? { highlight: record.rider_id } : {}) })}>{record.label ?? record.session_id}</a> : record.label ?? '—'}</td>
        </tr>)}</tbody></table></div>
      {!data.total && <p role="status">{t('No source rows are stored in this exact cohort.')}</p>}
      <div className="evidence-pagination"><button disabled={!offset} onClick={() => page(Math.max(0, offset - 50))}>{t('Previous source records')}</button>
        <button disabled={offset + data.records.length >= data.total} onClick={() => page(offset + 50)}>{t('Next source records')}</button></div>
    </>}
  </section>
}
