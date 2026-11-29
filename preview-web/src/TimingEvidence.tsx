import { useI18n } from './i18n'
import { useState } from 'react'
import { useResource } from './api'
import { lapTime } from './data'
import { savedTimingEvidence, timingEvidencePath, writeTimingEvidence } from './drillDown'
import type { TimingEvidenceScope } from './drillDown'
import { profilePath } from './selection'
import { SourceNote } from './PageNotes'
import type { Lap } from './types'

interface TimingRecords {
  metric: string
  session: { session_id: string; event_id: string; event_name: string; class: string; season: number }
  total: number
  limit: number
  offset: number
  records: (Lap & { contributing_sectors?: number[] })[]
}

export default function TimingEvidence({ scope, params, close }: {
  scope: TimingEvidenceScope; params: URLSearchParams; close: () => void
}) {
  const { t, number, language } = useI18n()
  const [offset, setOffsetValue] = useState(() => {
    const saved = typeof window !== 'undefined' ? savedTimingEvidence(window.history?.state?.paddock?.timingEvidence) : undefined
    return saved && JSON.stringify(saved.scope) === JSON.stringify(scope) ? saved.offset : 0
  })
  const setOffset = (next: number) => { writeTimingEvidence(scope, next); setOffsetValue(next) }
  const resource = useResource<TimingRecords>(timingEvidencePath(scope, offset))
  const data = resource.data
  const timed = scope.metric === 'paddock_timed_laps'
  const benchmark = scope.metric === 'paddock_sector_benchmark'
  return <section className="panel race-evidence" data-evidence="Contributing timing records" aria-label={t("Contributing timing records")} tabIndex={-1}>
    <div className="section-heading"><div><p className="eyebrow">{t("THE CONTRIBUTING RECORDS")}</p>
      <h2>{timed ? t("Included timed-lap sample") : benchmark ? t("All-rider sector benchmark ties") : t("Selected rider sector-minimum ties")}</h2>
      <p>{t('{total} source records{sector} · pit laps {pit} · slow laps {slow}', { total: number(scope.expected), sector: scope.sector ? t(' / sector {sector}', { sector: scope.sector }) : '', pit: t(scope.excludePit ? 'excluded' : 'included'), slow: t(scope.excludeSlow ? 'excluded' : 'included') })}</p></div>
      <button className="text-button" onClick={close}>{t("Close timing records")}</button></div>
    {resource.loading && <p role="status">{t("Loading exact timing contributions…")}</p>}
    {resource.error && <p role="alert">{resource.error} <button className="text-button" onClick={resource.retry}>{t("Try again")}</button></p>}
    {data && <>
      {data.total !== scope.expected && <p className="notice" role="status">{t('The current timing record count ({current}) differs from the source sample ({expected}). Refresh the source before interpreting this aggregate; these requests may reflect different snapshots.', { current: number(data.total), expected: number(scope.expected) })}</p>}
      <p>{data.session.event_name} / {data.session.class} · {t('{total} contributing laps · {range}', { total: number(data.total), range: data.records.length ? `${number(data.offset + 1)}–${number(data.offset + data.records.length)}` : t("none on this page") })}</p>
      <div className="table-scroll"><table><thead><tr><th>{t("Rider")}</th><th>{t("Lap / exact session")}</th>{!timed && <th>{t("Contributes to")}</th>}<th>{t("Recorded time")}</th>{[1, 2, 3, 4].map((sector) => <th key={sector}>S{sector}</th>)}</tr></thead>
        <tbody>{data.records.map((lap) => <tr key={`${lap.rider_id}:${lap.lap_number}`}><td>
          <a href={profilePath(params, { view: 'riders', rider: lap.rider_id })}>{lap.rider}</a></td>
          <td className="numeric"><a href={profilePath(params, { view: 'results', season: String(data.session.season), category: scope.category,
            class: data.session.class, event: data.session.event_id, session: data.session.session_id, highlight: lap.rider_id })}>
            {lap.lap_number}</a></td>
          {!timed && <td>{lap.contributing_sectors?.map((sector) => <small key={sector}>S{sector} · {lap.sectors[sector - 1] == null ? '—' : `${number(lap.sectors[sector - 1], { minimumFractionDigits: 3, maximumFractionDigits: 3 })}s`}</small>)}</td>}
          <td className="numeric">{lapTime(lap.lap_seconds, language)}</td>
          {lap.sectors.map((value, index) => <td key={index} className="numeric">{number(value, { minimumFractionDigits: 3, maximumFractionDigits: 3 })}</td>)}
        </tr>)}</tbody></table></div>
      {!data.total && <p role="status">{t("No contributing timing records are available in this exact scope.")}</p>}
      <div className="evidence-pagination"><button className="text-button" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - 50))}>{t("Previous timing records")}</button>
        <button className="text-button" disabled={offset + data.records.length >= data.total} onClick={() => setOffset(offset + data.limit)}>{t("Next timing records")}</button></div>
    </>}
    <SourceNote><p>{t("Usable recorded laps use the current Paddock pit-lap policy and inclusive 115% cutoff, computed per rider before selection.")} {t(timed ? 'All included times contribute to the sample distribution; no causal or matched-lap superiority is inferred.' : 'All tied minima are retained; a lap can contribute more than one sector.')}
      {benchmark ? ` ${t('This benchmark includes unselected session riders, not just the comparison selection.')}` : ''} {t("Missing sectors remain unavailable. A theoretical sector sum is not an actual completed lap; recorded tyre labels are not measured condition.")}</p></SourceNote>
  </section>
}
