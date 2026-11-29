import { Component, lazy, Suspense, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import {
  ArrowDownRight, ArrowRight, ArrowUpRight, ChevronRight, Flag,
  Gauge, Layers3, Menu, Moon, RefreshCw, Sun, Timer, Trophy, Users,
} from 'lucide-react'
import { useResource } from './api'
import { categories, categoryPath, classicPath, navigationPath, profilePath, reportQueryError, seasonCategory, selectedCategory, selectedSeason, selectedView, selectionParams } from './selection'
import type { Category } from './selection'
import { bestSectors, cleanLaps, confirmedFinal, lapSamples, lapTakeaway, lapTime, MARC_ID, median, riderStyle, sectorTakeaway, signed, standingsLabel, statisticText } from './data'
import type { Analysis, Championship, GrandPrix, Lap, Rider, RiderProfile, Session } from './types'
import type { PlotChartProps } from './PlotChart'
import { leadingPairChart, seasonCharts } from './seasonCharts'
import { CircuitContext, NumberArtworkAccent, NumberMark, RiderNumber, RiderVisualContext } from './VisualContext'
import type { NumberArtwork } from './VisualContext'
import DetailSection from './DetailSection'
import ResultStory from './ResultStory'
import { PageNotes, SourceNote } from './PageNotes'
import { SourceEvidenceProvider } from './SourceEvidence'
import { resultSourceRecords, savedChartPoints, sourceIdentity, useSourceEvidence } from './sourceRecords'
import { seasonSourceDetails } from './seasonSources'
import type { SeasonChart } from './seasonCharts'
import './App.css'
import { useReportNavigation } from './reportNavigation'
import RaceEvidence from './RaceEvidence'
import CircuitHistory from './CircuitHistory'
import TimingEvidence from './TimingEvidence'
import Q2Evidence from './Q2Evidence'
import { I18nContext, isLanguage, languages, localizer, selectedLanguage, useI18n } from './i18n'
import LanguageProvider from './LanguageProvider'
import { readEvidence, savedQ2Evidence, savedTimingEvidence, sessionPoint, useEvidenceFocus, writeEvidence, writeQ2Evidence, writeTimingEvidence } from './drillDown'
import type { EvidenceScope, OpenTimingEvidence, PointDetail, Q2EvidenceScope, TimingEvidenceScope } from './drillDown'

const Chart = lazy(() => import('./PlotChart'))
const classicUrl = import.meta.env.VITE_CLASSIC_URL || 'https://motogp-data.com'
const views = [
  { id: 'riders', icon: Users },
  { id: 'championship', icon: Trophy },
  { id: 'results', icon: Flag },
  { id: 'laps', icon: Timer },
  { id: 'sectors', icon: Layers3 },
  { id: 'circuits', icon: Flag },
] as const
type View = typeof views[number]['id']
type UpdateLocation = (values: Record<string, string | null>) => void

export function RiderProfileContent({ data, params, theme }: { data: RiderProfile; params: URLSearchParams; theme: string }) {
  const { t, number } = useI18n()
  const metricNames = {
    gp_wins: t('GP wins'), gp_podiums: t('GP podiums'), gp_other_podiums: t('Other podiums'),
    gp_appearances: t('GP appearances'), sprint_wins: t('Sprint wins'), sprint_appearances: t('Sprint appearances'),
  }
  const venueNames = { wins: t('Wins').toLowerCase(), podiums: t('podiums'), appearances: t('appearances') }
  const venueHeaders = { wins: t('GP wins'), podiums: t('GP podiums'), appearances: t('GP appearances') }
  const { rider, totals } = data
  const q2Focus = useEvidenceFocus('Contributing Q2 records')
  const raceFocus = useEvidenceFocus('Contributing classifications')
  const [q2Evidence, setQ2EvidenceValue] = useState<Q2EvidenceScope | undefined>(() => {
    const saved = typeof window !== 'undefined' ? savedQ2Evidence(window.history?.state?.paddock?.q2Evidence) : undefined
    return saved?.riderId === rider.rider_id ? saved.scope : undefined
  })
  const setQ2Evidence = (scope: Q2EvidenceScope | undefined) => {
    writeQ2Evidence(rider.rider_id, scope)
    setQ2EvidenceValue(scope)
    if (scope) { writeEvidence(rider.rider_id, undefined); setEvidenceValue(undefined); q2Focus.reveal() }
    else q2Focus.restore()
  }
  const [evidence, setEvidenceValue] = useState<EvidenceScope | undefined>(() => readEvidence(rider.rider_id)?.scope)
  const setEvidence = (scope: EvidenceScope | undefined) => {
    writeEvidence(rider.rider_id, scope)
    setEvidenceValue(scope)
    if (scope) { writeQ2Evidence(rider.rider_id, undefined); setQ2EvidenceValue(undefined); raceFocus.reveal() }
    else raceFocus.restore()
  }
  const numberArtwork = useResource<NumberArtwork>(`/api/riders/${encodeURIComponent(rider.rider_id)}/number-identity`)
  const racing = data.seasons.filter((row) => row.gp_appearances > 0)
  const ranked = data.seasons.filter((row) => row.position != null)
  const titleHero = totals.titles > 0 && ranked.length === data.seasons.length
  const titlesConfirmed = data.titles.length > 0 && data.titles.every((row) => confirmedFinal(row.lifecycle))
  const heroMetric = titleHero ? 'titles' : totals.gp_wins ? 'gp_wins' : totals.gp_podiums ? 'gp_podiums' : 'gp_appearances'
  const heroLabel = titleHero ? titlesConfirmed ? t("TITLES") : t("RANK-ONE SEASONS") : !totals.gp_appearances ? t("SEASON RECORDS") : totals.gp_wins ? t("GP WINS") : totals.gp_podiums ? t("GP PODIUMS") : t("GP APPEARANCES")
  const venueMetric = totals.gp_wins > 0 ? 'wins' : totals.gp_podiums > 0 ? 'podiums' : 'appearances'
  const venueRows = [...data.venues].sort((a, b) => b[venueMetric] - a[venueMetric]).slice(0, 7)
  const seasonLabel = (row: typeof data.seasons[number]) => `${row.season} / ${seasonCategory(row.category, row.season)}`
  const careerPoint = (row: typeof data.seasons[number], metric?: EvidenceScope['metric'], expected?: number): PointDetail => ({
    title: `${rider.rider} · ${seasonLabel(row)}`,
    description: t("{value} {metric} in this source scope.", { value: number(expected ?? row.position), metric: metric ? metricNames[metric] : t('Championship rank') }),
    links: [{ label: t("Open season championship"), href: profilePath(params, {
      view: 'championship', rider: rider.rider_id, season: String(row.season), category: row.category,
    }) }],
    evidence: metric && expected != null ? { metric, season: row.season, category: row.category, expected } : undefined,
  })
  const circuitParams = new URLSearchParams(params)
  for (const key of ['season', 'class', 'event', 'session', 'highlight']) circuitParams.delete(key)
  const venueDetails: PointDetail[] = venueRows.map((row) => {
    const circuits = (row.circuits ?? []).filter((circuit) => circuit.circuit_key != null)
    const single = circuits.length === 1 ? circuits[0] : undefined
    return {
      title: row.venue,
      description: `${t('{count} GP {metric} in the original venue grouping.', { count: number(row[venueMetric]), metric: venueNames[venueMetric] })} ${circuits.length > 1 ? t("This display name includes multiple distinct circuit identities; choose an exact identity below.") : t("Circuit actions use the stored identity, not the venue name.")}`,
      links: circuits.map((circuit) => ({ label: t("Circuit history · {circuit}", { circuit: circuit.circuit_key ?? t('Unavailable') }), href: profilePath(circuitParams, {
        view: 'circuits', circuit: circuit.circuit_key!, category: params.get('category') ?? 'premier',
      }) })),
      evidence: single?.circuit_key ? {
        metric: venueMetric === 'wins' ? 'gp_wins' : venueMetric === 'podiums' ? 'gp_podiums' : 'gp_appearances',
        circuit: single.circuit_key, expected: single[venueMetric],
      } : undefined,
    }
  })
  const finalRanks = new Map<string, number>()
  for (const row of ranked) {
    const label = `P${row.position}`
    finalRanks.set(label, (finalRanks.get(label) ?? 0) + 1)
  }
  return <>
    <div className="page-heading"><div><p className="eyebrow">{t("THE RIDERS / CAREER PORTRAIT")}</p><h1 className="rider-title"><span className="identity-number"><NumberMark rider={rider} data={numberArtwork.data} fallback={rider.number == null ? null : undefined} /></span><span>{rider.rider}.</span></h1><p>{t("More than a name on the timing screen.")}</p></div>
      <span className="quiet-badge">{data.first_season === data.latest_season ? data.first_season : `${data.first_season} — ${data.latest_season}`} · {t('seasons')}</span></div>
    {numberArtwork.error && <SourceNote><p role="alert">{t('{rider}: number design could not be loaded; showing the plain number.', { rider: rider.rider })} <button className="text-button" onClick={numberArtwork.retry}>{t("Try again")}</button></p></SourceNote>}
    <section className={`story-card rider-hero ${rider.rider_id === MARC_ID ? 'marc-hero' : ''}`}>
      <div className="rider-visual-header"><RiderVisualContext rider={rider} /><NumberArtworkAccent data={numberArtwork.data} /></div>
      <div className="story-intro"><div className="story-copy"><p className="eyebrow accent">{rider.rider_id === MARC_ID ? t("THE PROTAGONIST") : t("A CAREER IN FOCUS")}</p>
        <h2>{!titlesConfirmed && /titles\. One remarkable rider\./.test(data.headline)
          ? t("{count} rank-one seasons. One remarkable rider.", { count: data.titles.length }) : statisticText(data.headline)}</h2><p>{statisticText(data.summary)}</p>
        {!!data.titles.length && <p className="eyebrow">{titlesConfirmed ? t("TITLE SEASONS") : t("RANK-ONE SEASONS")}</p>}
        <div className="rider-title-years">{data.titles.map((row) => <a key={`${row.season}-${row.category}`}
          href={profilePath(params, { view: 'championship', season: String(row.season), category: row.category })}>
          <Trophy size={13} />{row.season}<span>{seasonCategory(row.category, row.season)}</span></a>)}</div>
        {!data.titles.length && <p>{t("Explore results and championship positions below.")}</p>}
      </div><div className="comeback-score">
        <span className="eyebrow">{statisticText(heroLabel)}</span><div className="recovery-value">{titleHero || totals.gp_appearances ? totals[heroMetric] : ranked.length}</div>
        <p>{titleHero ? titlesConfirmed ? t("Confirmed final rank-one season/class results") : t("Rank-one season/class records") : !totals.gp_appearances ? t("Season/class championship positions") : t("Grand Prix")}</p><div className="mini-stats"><div><strong>{new Set(data.seasons.map((row) => row.season)).size}</strong><span>{t("seasons")}</span></div>
          <div><strong>{new Set(data.seasons.map((row) => row.category)).size}</strong><span>{t("category families")}</span></div></div>
        {!titleHero && totals.gp_appearances > 0 && <button className="text-button" onClick={() => setEvidence({ metric: heroMetric === 'titles' ? 'gp_appearances' : heroMetric, expected: totals[heroMetric] })}>{t("Explore contributing records")}</button>}
      </div></div>
    </section>
    <div className="stats-grid rider-stats">
      <Stat label={heroMetric === 'gp_wins' ? t("GP APPEARANCES") : t("GP WINS")} value={totals.gp_appearances ? heroMetric === 'gp_wins' ? totals.gp_appearances : totals.gp_wins : '\u2014'} note={t("Grand Prix classifications; Sprints kept separate")} />
      <Stat label={t("GP PODIUMS")} value={totals.gp_appearances ? totals.gp_podiums : '\u2014'} note={t("Top-three GP finishes, including victories")} />
      <Stat label={t("SPRINT WINS")} value={totals.sprint_appearances ? totals.sprint_wins : '\u2014'} note={t("Sprint classifications only, not Grand Prix wins")} />
    </div>
    <div className="evidence-actions">{(['gp_wins', 'gp_podiums', 'gp_appearances', 'sprint_wins'] as const).map((metric) =>
      <button key={metric} className="text-button" onClick={() => setEvidence({ metric, expected: totals[metric] })}>
        {t('Explore {metric}', { metric: metricNames[metric] })}</button>)}</div>
    {evidence && <RaceEvidence key={JSON.stringify(evidence)} riderId={rider.rider_id} riderName={rider.rider} scope={evidence} params={params} close={() => setEvidence(undefined)} />}
    {q2Evidence && <Q2Evidence key={JSON.stringify(q2Evidence)} riderId={rider.rider_id} scope={q2Evidence} params={params} close={() => setQ2Evidence(undefined)} />}
    {rider.rider_id === MARC_ID && <MarcRiderStory params={params} theme={theme} />}
    <div className="season-chart-grid rider-chart-grid">
      <section className="panel" data-rider-chart="seasons"><div className="section-heading"><div><p className="eyebrow">{t("THE CAREER ARC")}</p>
        <h2>{racing.length ? t("Seasons that made the rider") : t("A place in championship history")}</h2>
        <p>{racing.length ? totals.gp_podiums ? t("GP wins and other podiums, season by season and class by class.") : t("Grand Prix appearances, season by season and class by class.") : t("Championship positions, season by season.")}</p></div></div>
        {racing.length ? <DrillPlot theme={theme} height={420} yTitle={totals.gp_podiums ? t("GP podiums") : t("GP appearances")} valueUnit={totals.gp_podiums ? 'podiums' : 'appearances'} stacked onEvidence={setEvidence}
          details={totals.gp_podiums ? [racing.map((row) => careerPoint(row, 'gp_wins', row.gp_wins)),
            racing.map((row) => careerPoint(row, 'gp_other_podiums', row.gp_podiums - row.gp_wins))]
            : [racing.map((row) => careerPoint(row, 'gp_appearances', row.gp_appearances))]} series={totals.gp_podiums ? [
          { id: rider.rider_id, name: t("Wins"), type: 'bar', colors: riderStyle(rider.rider_id).token === '--cp-text-soft' ? '--cp-text' : undefined, x: racing.map(seasonLabel), y: racing.map((row) => row.gp_wins) },
          { id: 'other-podiums', name: t("Other podiums"), type: 'bar', colors: '--cp-text-muted', x: racing.map(seasonLabel), y: racing.map((row) => row.gp_podiums - row.gp_wins) },
        ] : [{ id: rider.rider_id, name: t("GP appearances"), type: 'bar', x: racing.map(seasonLabel), y: racing.map((row) => row.gp_appearances) }]} /> : <DrillPlot details={[ranked.map((row) => careerPoint(row))]} theme={theme} height={420} yTitle={t("Official championship rank")} rank valueUnit="rank" series={[
          { id: rider.rider_id, name: rider.rider, type: 'scatter', x: ranked.map(seasonLabel), y: ranked.map((row) => row.position) },
        ]} />}
      </section>
      <section className="panel" data-rider-chart="signature"><div className="section-heading"><div><p className="eyebrow">{t("THE SIGNATURE")}</p>
        <h2>{venueRows.length ? venueMetric === 'wins' ? t('Where the victories happened') : venueMetric === 'podiums' ? t('Where the podiums happened') : t('Where the races happened') : t("The championship finishing record")}</h2>
        <p>{venueRows.length ? t("The rider’s leading Grand Prix venues.") : t("Championship finishing positions.")}</p></div></div>
        <DrillPlot details={venueRows.length ? [venueDetails] : [[]]} onEvidence={setEvidence} theme={theme} height={420} yTitle="" xTitle={venueRows.length ? venueHeaders[venueMetric] : t("Season/class records")} valueUnit={venueRows.length ? venueMetric : 'records'} series={[{
          id: rider.rider_id, name: venueRows.length ? venueHeaders[venueMetric] : t("Championship ranks"), type: 'bar', orientation: 'h', showValues: true,
          x: venueRows.length ? venueRows.map((row) => row[venueMetric]) : [...finalRanks.values()],
          y: venueRows.length ? venueRows.map((row) => row.venue) : [...finalRanks.keys()],
        }]} />
        {venueRows.some((row) => row.circuits?.some((circuit) => circuit.circuit_key)) && <details className="chart-point-list"><summary>{t("Explore exact circuit contributions")}</summary>
          <ul>{venueRows.flatMap((row) => (row.circuits ?? []).map((circuit) => circuit.circuit_key && <li key={`${row.venue}:${circuit.circuit_key}`}>
            <a href={profilePath(circuitParams, { view: 'circuits', circuit: circuit.circuit_key, category: params.get('category') ?? 'premier' })}>{row.venue} · {circuit.circuit_key}</a>
            <button className="text-button" onClick={() => setEvidence({ metric: venueMetric === 'wins' ? 'gp_wins' : venueMetric === 'podiums' ? 'gp_podiums' : 'gp_appearances',
              circuit: circuit.circuit_key!, expected: circuit[venueMetric] })}>{t('Explore {count} contributing {metric}', { count: number(circuit[venueMetric]), metric: venueNames[venueMetric] })}</button>
          </li>))}</ul></details>}
      </section>
    </div>
    <DetailSection title={t("season-by-season record")} note={t("{count} season/class records", { count: data.seasons.length })}><div className="section-heading"><div><p className="eyebrow">{t("CHAPTER BY CHAPTER")}</p><h2>{t("The season record")}</h2><p>{t("Open any season to explore the title fight.")}</p></div></div>
      <p className="panel-note">{t("Ranks reflect the available standings snapshots.")}</p>
      <div className="table-scroll"><table><thead><tr><th>{t("Season / class")}</th><th>{t("Standings rank")}</th><th>{t("GP wins")}</th><th>{t("GP podiums")}</th>
        <th title={t("First-place finishes in available supported Q2 sessions, not complete historical or penalty-adjusted grid poles")}>{t("Q2 poles")}</th></tr></thead>
        <tbody>{[...data.seasons].reverse().map((row) => <tr key={`${row.season}-${row.category}`}>
          <td><a href={profilePath(params, { view: 'championship', season: String(row.season), category: row.category })}>{seasonLabel(row)} <ArrowUpRight size={12} /></a></td>
          <td className="numeric" title={row.position == null ? t("Standings rank unavailable")
            : confirmedFinal(row.lifecycle) ? t("This exact standings snapshot has been reviewed as final")
            : t("Rank in the stored standings snapshot")}>
            {row.position == null ? '\u2014' : `P${row.position}${confirmedFinal(row.lifecycle) ? ` · ${t('verified final')}` : ''}`}</td>
          <td className="numeric">{row.gp_appearances ? <button className="text-button" aria-label={t("Explore {season} GP wins", { season: seasonLabel(row) })} onClick={() => setEvidence({ metric: 'gp_wins', season: row.season, category: row.category, expected: row.gp_wins })}>{row.gp_wins}</button> : '\u2014'}</td>
          <td className="numeric">{row.gp_appearances ? <button className="text-button" aria-label={t("Explore {season} GP podiums", { season: seasonLabel(row) })} onClick={() => setEvidence({ metric: 'gp_podiums', season: row.season, category: row.category, expected: row.gp_podiums })}>{row.gp_podiums}</button> : '\u2014'}</td>
          <td className="numeric" title={row.gp_poles == null ? t("No supported classified Q2 evidence available")
            : row.gp_poles_q2_events == null ? t("Q2 event coverage unavailable")
            : t("{count} available classified Q2 events for this rider; imports may be partial", { count: row.gp_poles_q2_events })}>{row.gp_poles != null && row.gp_poles_q2_events != null ? <>
              <button className="text-button" aria-label={t("Explore {season} Q2 pole proxy", { season: seasonLabel(row) })} onClick={() => setQ2Evidence({
                metric: 'poles', season: row.season, category: row.category, expected: row.gp_poles!, observed: row.gp_poles_q2_events!,
              })}>{row.gp_poles}</button><small><button className="text-button" onClick={() => setQ2Evidence({
                metric: 'observed', season: row.season, category: row.category, expected: row.gp_poles_q2_events!, observed: row.gp_poles_q2_events!,
              })}>{t('Explore {count} observed Q2 events', { count: number(row.gp_poles_q2_events) })}</button></small></> : row.gp_poles ?? '\u2014'}</td>
        </tr>)}</tbody></table></div>
      <SourceNote><p>{rider.rider}: {data.summary}</p>
        {rider.number_source === 'latest-classification' && <p>{t('{rider}\'s displayed #{number} is the latest available classification number{scope}, not necessarily a permanent career number.', {
          rider: rider.rider, number: rider.number ?? '\u2014', scope: rider.number_season != null ? ` (${rider.number_season}${rider.number_category ? ` / ${rider.number_category}` : ''})` : '',
        })}</p>}
        <p>{t("Confirmed titles require a reviewed matching final standings snapshot. Rank-one season records preserve legacy championship positions without treating their imported final flags as proof. Race statistics describe stored classifications across supported classes, not certified complete-career totals. From 1990, only sessions awarding points are counted. Grand Prix and Sprint records remain separate.")}</p>
        {data.seasons.map((row) => {
          const evidence = row.lifecycle?.evidence
          return confirmedFinal(row.lifecycle) && evidence ? <p key={`final-${row.season}-${row.category}`}>
            {seasonLabel(row)} · <a href={evidence.url} target="_blank" rel="noreferrer">{t("Finality evidence")}</a> · {evidence.review_note}</p> : null
        })}
        <p>{t('Q2 poles count first-place finishes in available classified Q2 sessions: MotoGP from 2013 and Moto2/Moto3 from 2019. Imports may be partial; these are not complete historical or penalty-adjusted starting-grid pole totals. Zero requires Q2 evidence; — means unavailable. Each pole cell identifies this rider\'s available Q2 event count, not all Grand Prix weekends.')}</p>
        <ul>{data.seasons.filter((row) => row.source_url).map((row) => <li key={`${row.season}-${row.category}`}><a href={row.source_url!} target="_blank" rel="noreferrer">{rider.rider} · {seasonLabel(row)}{' '}{t("standings")}</a></li>)}</ul>
      </SourceNote>
    </DetailSection>
  </>
}

function MarcRiderStory({ params, theme }: { params: URLSearchParams; theme: string }) {
  const { t, language } = useI18n()
  const resource = useResource<Championship>('/api/championship?season=2026&category=premier')
  const comeback = resource.data?.comeback
  if (resource.error) return <DataState resource={resource} />
  if (resource.loading && !resource.data) return <Loading label={t("Loading the comeback chapter")} />
  if (!comeback?.verified_102) return null
  return <section className="panel marc-chapter" data-rider-chart="comeback">
    <div className="section-heading"><div><p className="eyebrow accent">{t("MARC / THE COMEBACK CHAPTER")}</p><h2>{t("102 behind.")}{' '}{signed(comeback.current_margin, language)}{' '}{t("at the latest result.")}</h2>
      <p>{comeback.recovered}{' '}{t("points of net recovery from the low.")}</p></div>
      <a className="text-button" href={profilePath(params, { view: 'championship', season: '2026', category: 'premier' })}>{t("Read the season")}{' '}<ArrowUpRight size={14} /></a></div>
    <DrillPlot details={[comeback.history.map((point) => sessionPoint(point, MARC_ID, 2026, 'premier', params, point.margin))]} theme={theme} height={300} baseline yTitle={t("Points vs strongest rival")} series={[{
      id: MARC_ID, name: 'Marc Marquez', x: comeback.history.map((point) => point.label), y: comeback.history.map((point) => point.margin),
    }]} />
  </section>
}

function RiderPage({ params, update, theme }: { params: URLSearchParams; update: UpdateLocation; theme: string }) {
  const { t, number } = useI18n()
  const riderId = params.get('rider') ?? MARC_ID
  const directory = useResource<Rider[]>('/api/riders')
  const resource = useResource<RiderProfile>(`/api/riders/${encodeURIComponent(riderId)}`)
  const [search, setSearch] = useState('')
  useEffect(() => {
    if (resource.data) document.title = `MotoGP | ${resource.data.rider.rider}`
  }, [resource.data])
  const normalize = (value: string) => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
  const riders = (directory.data ?? []).filter((rider) => normalize(rider.rider).includes(normalize(search)))
  const featuredNames = ['marc marquez', 'valentino rossi', 'giacomo agostini', 'jorge lorenzo', 'dani pedrosa', 'casey stoner', 'francesco bagnaia', 'fabio quartararo']
  const visible = search ? riders.slice(0, 24) : featuredNames.flatMap((name) => riders.filter((rider) => normalize(rider.rider) === name))
  return <>
    {resource.error ? <DataState resource={resource} /> : resource.data ? <RiderProfileContent key={resource.data.rider.rider_id} data={resource.data} params={params} theme={theme} /> : <Loading label={t("Loading the rider’s story")} />}
    <section className="panel rider-directory"><div className="section-heading"><div><p className="eyebrow">{t("EXPLORE THE PADDOCK")}</p><h2>{t("Every rider has a story.")}</h2><p>{t("Find a current contender or a racing legend.")}</p></div>
      <label className="search-label"><span className="eyebrow">{t("FIND A RIDER")}</span><input aria-label={t("Find a rider")} type="search" value={search} placeholder={t("Search any rider…")} onChange={(event) => setSearch(event.target.value)} /></label></div>
      {directory.error ? <DataState resource={directory} /> : directory.loading && !directory.data ? <Loading label={t("Loading the rider directory")} /> : <>
        <div className="rider-directory-grid">{visible.map((rider) => <a key={rider.rider_id} aria-current={rider.rider_id === riderId ? 'page' : undefined}
          href={profilePath(params, { view: 'riders', rider: rider.rider_id })} onClick={(event) => { event.preventDefault(); update({ view: 'riders', rider: rider.rider_id }); }}>
          <RiderName rider={rider} /><ArrowUpRight size={15} /></a>)}</div>
        <p className="panel-note" role="status">{search ? `${t('{count} matching riders', { count: number(riders.length) })}${riders.length > 24 ? ` · ${t('Showing the first 24; refine your search.')}` : ''}` : t("{count} riders. Search to explore them all.", { count: number(directory.data?.length) })}</p>
      </>}
    </section>
  </>
}

function RiderName({ rider, linked = false, numberScope }: { rider: Rider; linked?: boolean; numberScope?: { season: number; category: Category } }) {
  const token = riderStyle(rider.rider_id).token
  return <span className="rider-name">
    <span className="rider-number" style={{ color: `var(${token})` }}>{numberScope ? <RiderNumber rider={rider} {...numberScope} /> : rider.number ?? '\u2014'}</span>
    {linked ? <a href={profilePath(new URLSearchParams(typeof window === 'undefined' ? '' : window.location.search), { view: 'riders', rider: rider.rider_id })}>{rider.rider}</a> : <span>{rider.rider}</span>}
  </span>
}

function Loading({ label }: { label?: string }) {
  const { t } = useI18n()
  return <div className="loading" role="status"><span className="spinner" />{label ?? t('Loading race data')}</div>
}

function DataState({ resource, empty }: { resource?: { error: string | null; retry: () => void }; empty?: string }) {
  const { t } = useI18n()
  return <div className="data-state" role={resource?.error ? 'alert' : 'status'}>
    <Flag size={28} aria-hidden="true" />
    <h3>{resource?.error ? t("The data is taking a pit stop") : t("No data available yet")}</h3>
    <p>{resource?.error ?? empty}</p>
    {resource?.error && <button className="button" onClick={resource.retry}><RefreshCw size={15} />{t("Try again")}</button>}
  </div>
}

class ChartBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  componentDidCatch(error: Error) { console.error('Chart loading failed', error) }
  render() {
    return this.state.failed
      ? <I18nContext.Consumer>{({ t }) => <DataState resource={{ error: t('The chart could not be loaded. Values remain available in the tables.'), retry: () => window.location.reload() }} />}</I18nContext.Consumer>
      : this.props.children
  }
}

function Plot(props: PlotChartProps) {
  const { t } = useI18n()
  return <ChartBoundary><Suspense fallback={<Loading label={t("Preparing chart")} />}>
    <Chart {...props} />
  </Suspense></ChartBoundary>
}

function DrillPlot({ details, onEvidence, pointKey, ...props }: PlotChartProps & {
  details: (PointDetail | null)[][]; onEvidence?: (scope: EvidenceScope) => void; pointKey?: string
}) {
  const { t } = useI18n()
  const source = sourceIdentity(new URLSearchParams(typeof window === 'undefined' ? '' : window.location.search))
  const [selected, setSelected] = useState<{ series: number; point: number } | undefined>(() => {
    const saved = typeof window === 'undefined' ? undefined : savedChartPoints(window.history?.state?.paddock?.chartPoints)
    const point = pointKey && saved?.source === source ? saved.points[pointKey] : undefined
    return point && details[point.series]?.[point.point] ? point : undefined
  })
  useEffect(() => {
    if (!pointKey) return
    const restore = () => {
      const saved = savedChartPoints(window.history.state?.paddock?.chartPoints)
      const point = saved?.source === source ? saved.points[pointKey] : undefined
      const next = point && details[point.series]?.[point.point] ? point : undefined
      setSelected(current => current?.series === next?.series && current?.point === next?.point ? current : next)
    }
    restore()
    window.addEventListener('popstate', restore)
    window.addEventListener('paddock-report-navigation', restore)
    return () => {
      window.removeEventListener('popstate', restore)
      window.removeEventListener('paddock-report-navigation', restore)
    }
  }, [pointKey, source, details])
  const selectPoint = (point: { series: number; point: number } | undefined) => {
    setSelected(point)
    if (!pointKey) return
    const saved = savedChartPoints(window.history.state?.paddock?.chartPoints)
    const points = saved?.source === source ? { ...saved.points } : {}
    if (point) points[pointKey] = point
    else delete points[pointKey]
    window.history.replaceState({ ...window.history.state, paddock: {
      ...window.history.state?.paddock, chartPoints: { source, points },
    } }, '')
  }
  const detail = selected ? details[selected.series]?.[selected.point] : null
  return <>
    <Plot {...props} onPoint={(series, point) => {
      if (details[series]?.[point]) selectPoint({ series, point })
    }} />
    {detail && <div className="chart-point-detail" role="region" aria-label={t("Selected chart point")} aria-live="polite">
      <div className="section-heading"><strong>{detail.title}</strong><button className="text-button" onClick={() => selectPoint(undefined)}>{t("Close point")}</button></div>
      <p>{detail.description}</p><div className="evidence-actions">{detail.links.map((link) =>
        <a key={link.href} className="text-button" href={link.href}>{link.label}</a>)}
        {detail.action && <button className="text-button" onClick={detail.action.run}>{detail.action.label}</button>}
        {detail.evidence && onEvidence && <button className="text-button" onClick={() => {
          if (detail.evidence) onEvidence(detail.evidence)
        }}>{t("Explore contributing records")}</button>}</div>
    </div>}
    <details className="chart-point-list"><summary>{t("Explore chart points · keyboard and table alternative")}</summary>
      <ul>{details.flatMap((line, series) => line.map((point, index) => point && <li key={`${series}:${index}`}>
        <button className="text-button" onClick={() => selectPoint({ series, point: index })}>{props.series[series]?.name} · {point.title}</button>
        {point.links.map((link) => <a key={link.href} href={link.href}>{link.label}</a>)}
      </li>))}</ul></details>
  </>
}
function SeasonChartPanel({ chart, theme, data }: { chart: SeasonChart; theme: string; data?: Championship }) {
  const { t, date, number, language } = useI18n()
  const openSource = useSourceEvidence()
  const params = new URLSearchParams(typeof window === 'undefined' ? '' : window.location.search)
  const pairHistory = chart.id === 'leading-pair-margin' ? data?.leading_pair?.history : undefined
  const contenderHistory = chart.id === 'contender-points' ? data?.contender_points?.history : undefined
  const details = data ? seasonSourceDetails(chart, data, params, openSource) : []
  return <section className="panel season-chart-panel" data-season-chart={chart.id} data-chart-kind={chart.kind} aria-labelledby={`chart-${chart.id}`}>
    <div className="section-heading"><div><p className="eyebrow">{t("THE STORY IN DATA")}</p><h2 id={`chart-${chart.id}`}>{statisticText(chart.title)}</h2></div>
      <span className="quiet-badge chart-type">{chart.kind === 'bridge' ? t("Recovery bridge") : t(chart.kind)}</span></div>
    {chart.kind === 'comparison' ? <div className="score-comparison">{chart.series.map((series, index) =>
      <div key={series.id} style={{ borderLeftColor: `var(${riderStyle(series.id).token})` }}>
        <span className="eyebrow">P{series.y[0]}</span><h3><a href={profilePath(new URLSearchParams(typeof window === 'undefined' ? '' : window.location.search), { view: 'riders', rider: series.id })}>{series.name}</a></h3><strong>{series.x[0]}</strong><span>{series.x[0] === 1 ? t("point") : t("points")}</span>
        {details[index]?.[0]?.action && <button className="text-button" onClick={details[index][0]!.action!.run}>{t('Explore contributing records')}</button>}
      </div>)}</div> : details.some((line) => line.length) ? <DrillPlot pointKey={chart.id} details={details} series={chart.series} yTitle={chart.yTitle} xTitle={chart.xTitle} baseline={chart.baseline}
        valueUnit={chart.valueUnit} rank={chart.rank} stacked={chart.stacked} showLegend={chart.showLegend} gpTicks={chart.gpTicks} theme={theme} height={contenderHistory ? 520 : 420} />
        : <Plot series={chart.series} yTitle={chart.yTitle} xTitle={chart.xTitle} baseline={chart.baseline}
          valueUnit={chart.valueUnit} rank={chart.rank} stacked={chart.stacked} theme={theme} height={420} />}
    <SourceNote><p><strong>{statisticText(chart.title)}.</strong> {chart.description} {chart.note}</p></SourceNote>
    {data && pairHistory && <details className="source-details"><summary>{t('Explore the points behind the margin')}</summary>
      <div className="table-scroll"><table><thead><tr><th>{t('Grand Prix / exact session')}</th><th>{t('{rider} cumulative points', { rider: data.standings[0].rider })}</th><th>{t('{rider} cumulative points', { rider: data.standings[1].rider })}</th><th>{t('Signed margin')}</th></tr></thead>
        <tbody>{pairHistory.map((point) => <tr key={point.session_id}>
          <td>{point.label} · {date(point.date)}<small>{point.session_id}</small></td>
          <td>{point.leader_points == null ? t('Not available') : number(point.leader_points)}</td><td>{point.runner_up_points == null ? t('Not available') : number(point.runner_up_points)}</td>
          <td>{point.margin == null ? t('Not available') : `${signed(point.margin, language)} ${t('pts')}`}</td>
        </tr>)}</tbody></table></div>
    </details>}
    {data && contenderHistory && <details className="source-details"><summary>{t('Explore the contenders\' cumulative points')}</summary>
      <div className="table-scroll"><table><thead><tr><th>{t('Grand Prix / exact session')}</th>{data.standings.slice(0, 8).map((rider) =>
        <th key={rider.rider_id}>{rider.rider}</th>)}</tr></thead>
        <tbody>{contenderHistory.map((point) => <tr key={point.session_id}>
          <td>{point.label} · {date(point.date)}<small>{point.session_id}</small></td>
          {data.standings.slice(0, 8).map((rider) => <td key={rider.rider_id}>{point.points[rider.rider_id] == null ? t('Not available') : number(point.points[rider.rider_id])}</td>)}
        </tr>)}</tbody></table></div>
    </details>}
  </section>
}

function Stat({ label, value, note }: { label: string; value: string | number; note: string }) {
  const { number } = useI18n()
  return <div className="stat"><span className="eyebrow">{statisticText(label)}</span><strong>{typeof value === 'number' ? number(value) : value}</strong>
    {/^(From |Based on |Calculated from |De |Basado en |Calculado |Da |Dalla |Basato su |Calcolato )/i.test(note) ? <SourceNote><p>{statisticText(label)}: {note}</p></SourceNote> : <span>{statisticText(note)}</span>}</div>
}

function ChampionshipPage({ season, category, theme }: { season: number; category: Category; theme: string }) {
  const resource = useResource<Championship>(categoryPath(`/api/championship?season=${season}`, category))
  const data = resource.data
  if (resource.error) return <DataState resource={resource} />
  if (!data) return <Loading />
  return <ChampionshipContent data={data} category={category} theme={theme} />
}

export function ChampionshipContent({ data, category, theme }: { data: Championship; category: Category; theme: string }) {
  const i18n = useI18n()
  const openSource = useSourceEvidence()
  const { t, date, number, language } = i18n
  const season = data.season
  const visual = seasonCharts(data, i18n)
  const pairMargin = leadingPairChart(data, i18n)
  if (!data.standings.length) return <><div className="page-heading"><div><p className="eyebrow">{season}{' '}{t("/ SEASON STORY")}</p><h1>{statisticText(data.story.headline)}</h1><p>{statisticText(data.story.accent)}</p></div>{data.season_activity === 'ended' && <span className="quiet-badge">{t('{season} · Season ended (operator confirmed)', { season })}</span>}</div>
    <DataState empty={t("Standings are unavailable for this season.")} /><SourceNote><p>{data.story.summary}</p></SourceNote>
    <div className="season-chart-grid" data-story-layout={visual.layout}>{visual.charts.map((chart) =>
      <SeasonChartPanel key={`${season}-${category}-${chart.id}`} chart={chart} theme={theme} data={data} />)}</div></>

  const story = data.comeback
  const pointsWarning = data.official_points_inconsistent || Boolean(data.points_warning)
  const featured = !pointsWarning && category === 'premier' && season === 2026 && story?.verified_102
  const comebackCurve: SeasonChart | undefined = featured && story ? {
    id: 'gap', title: t("The comeback curve"), kind: 'line', yTitle: t("Points vs nearest rival"),
    description: t("Points relative to the strongest title rival after every Sprint and Grand Prix."),
    note: '', series: [{ id: MARC_ID, name: 'Marc Márquez',
      x: story.history.map((point) => point.label), y: story.history.map((point) => point.margin) }],
  } : undefined
  const official = data.standings_source === 'official'
  const final = official && confirmedFinal(data.lifecycle)
  const officialLabel = standingsLabel(data.lifecycle, i18n)
  const marc = data.standings.find((rider) => rider.rider_id === MARC_ID)
  const leader = data.standings[0]
  const narrative = official && !final && ['close-finish', 'tie-break'].includes(data.story.kind) ? {
    ...data.story, headline: t("{rider}: officially ranked first.", { rider: leader.rider }),
    accent: t("Official standings, in source order."),
    summary: t("Official positions and scores are preserved in source order."),
    metric_label: t("OFFICIAL RANK"), metric: leader.position,
    metric_note: t("Official rank"),
  } : data.story
  const storyRider = featured && marc ? marc : leader
  const last = data.rounds.at(-1)
  const gap = story ? story.current_margin : 0
  const marginLabel = gap > 0 ? t("{points} points ahead", { points: number(gap) }) : gap === 0 ? t("Level on points") : t("{points} points behind", { points: number(-gap) })
  return <>
    <div className="page-heading"><div><p className="eyebrow">{t("THE BIG PICTURE")}</p><h1>{t("The title fight.")}</h1>
      <p>{t("Not just the standings. The story behind them.")}</p></div>
      <span className="quiet-badge">{data.season_activity !== 'ended' && <span className="status-dot" />}{data.season_activity === 'ended' ? t("{season} · Season ended (operator confirmed)", { season: season }) : official ? `${season} · ${officialLabel}` : t("Through {event} · {date}", { event: last?.event ?? t('Unavailable'), date: date(last?.date) })}</span>
    </div>
    <section className="story-card championship-story" aria-labelledby="season-story-title">
      <div className="story-intro">
        <div className="story-copy">
          <p className="eyebrow accent">{season}{' '}{t("/ SEASON STORY")}</p>
          <div className="story-rider"><RiderName rider={storyRider} linked numberScope={{ season, category }} /></div>
          <h2 id="season-story-title">{statisticText(narrative.headline)}<br /><span>{statisticText(narrative.accent)}</span></h2>
          <p>{featured && story ? t("{points} points recovered from the lowest margin to the latest result.", { points: number(story.recovered) }) : `${leader.rider} · ${t('{points} points', { points: number(leader.points) })}${leader.wins == null ? '' : ` · ${t('{wins} Grand Prix wins', { wins: number(leader.wins) })}`}.`}</p>
          <SourceNote><p>{season}{' '}{t("championship:")}{' '}{narrative.summary}</p>
            {narrative.context_url && <p><a href={narrative.context_url} target="_blank" rel="noreferrer">{t("The injury-recovery story · MotoGP")}</a></p>}
            <p>{featured ? t("102-point deficit verified in race results") : data.points_correction ? t("Official ranks with independently sourced points") : official ? t("Based on official {standings}", { standings: officialLabel.toLowerCase() }) : t("Based on imported race results")}</p>
          </SourceNote>
        </div>
        <div className="comeback-score">
          <span className="eyebrow">{statisticText(narrative.metric_label)}</span>
          <div className="recovery-value">{number(narrative.metric)}<ArrowUpRight size={35} aria-hidden="true" /></div>
          <p>{official && !final && narrative.metric_label === t("OFFICIAL RANK")
            ? t("Official rank") : statisticText(narrative.metric_note)}</p>
          <div className="mini-stats"><div><strong>P{featured && marc ? marc.position : leader.position}</strong><span>{final ? t("final rank") : t("standings rank")}</span></div><div><strong>{number(featured && marc ? marc.points : leader.points)}</strong><span>{t("points")}</span></div></div>
        </div>
      </div>
      {featured && story && comebackCurve && <div className="story-chart" data-season-chart="gap" data-chart-kind="line">
        <div className="section-heading"><div><h3>{t("The comeback curve")}</h3><p>{t("Points relative to the strongest title rival after every Sprint and Grand Prix.")}</p></div><span className="chart-key"><i />Marc Márquez</span></div>
        <DrillPlot pointKey="gap" details={seasonSourceDetails(comebackCurve, data,
          new URLSearchParams(typeof window === 'undefined' ? '' : window.location.search), openSource)}
          series={comebackCurve.series} yTitle={comebackCurve.yTitle} theme={theme} baseline height={320} />
        <div className="timeline-milestones">
          <div><ArrowDownRight size={17} /><span><b>{t("THE LOW /")}{' '}{story.low.event}</b><strong>{-story.max_deficit}{' '}{t("pts")}</strong></span></div>
          <div><span className="timeline-rule" /></div>
          <div><ArrowUpRight size={17} /><span><b>{t("LATEST /")}{' '}{last?.event}</b><strong>{marginLabel}</strong></span></div>
        </div>
        <details className="source-details"><summary>{t("Explore the points behind the curve")}</summary>
          <div className="table-scroll"><table><thead><tr><th>{t("Session")}</th><th>{t("Márquez points")}</th><th>{t("Margin to nearest rival")}</th></tr></thead>
            <tbody>{story.history.map((point) => <tr key={point.session_id}><td>{point.label}</td><td>{number(point.points)}</td><td>{signed(point.margin, language)}{' '}{t("pts")}</td></tr>)}</tbody></table></div>
        </details>
      </div>}
    </section>

    <div className="stats-grid">
      <Stat label={final ? t("OFFICIAL CHAMPION") : t("CHAMPIONSHIP LEADER")} value={leader.rider} note={`${t("{points} points", { points: number(leader.points) })}${pointsWarning || leader.wins == null ? '' : ` · ${t('{wins} Grand Prix wins', { wins: number(leader.wins) })}`}`} />
      {pointsWarning ? <Stat label={t("OFFICIAL RANK")} value={`P${leader.position}`} note={t("Position in the official standings")} /> : <Stat label={featured ? t("MÁRQUEZ / THE GAP") : t("LEAD OVER SECOND")} value={featured ? marginLabel : data.standings[1]?.gap == null ? '—' : `${number(data.standings[1].gap)} ${t('pts')}`} note={featured ? t("Relative to the closest title rival") : official ? t("From {standings}", { standings: officialLabel.toLowerCase() }) : t("Calculated from imported results")} />}
      <Stat label={official ? t("OFFICIAL CLASSIFICATION") : t("SCORING WEEKENDS")} value={official ? data.standings.length : data.weekends} note={official ? final ? t('Riders in the final standings') : t('Riders in the available standings') : t("{results} GP race results · {sessions} scoring sessions", { results: number(data.gp_results), sessions: number(data.scoring_sessions) })} />
    </div>

    {!featured && <div className="season-chart-grid" data-story-layout={visual.layout}>{visual.charts.map((chart) =>
      <SeasonChartPanel key={`${season}-${category}-${chart.id}`} chart={chart} theme={theme} data={data} />)}</div>}

    {pairMargin && <SeasonChartPanel key={`${season}-${category}-${pairMargin.id}`} chart={pairMargin} theme={theme} data={data} />}

    <div className={featured ? 'championship-grid' : 'standings-section'} data-story-layout={visual.layout}>
      {featured && <SeasonChartPanel chart={visual.charts[1]} theme={theme} data={data} />}
      <DetailSection title={t("championship standings")} note={t("{count} riders · {season}", { count: data.standings.length, season: season })}><div className="section-heading"><div><p className="eyebrow">{t("THE ORDER")}</p><h2>{t("Championship standings")}</h2></div><span className="quiet-badge">{season}</span></div>
        <div className="table-scroll"><table className="standings-table">
          <thead><tr><th>{t("Pos")}</th><th>{t("Rider")}</th><th>{t("Pts")}</th><th>{t("Gap")}</th><th>{t("GP wins")}</th></tr></thead>
          <tbody>{data.standings.map((rider) => <tr key={rider.rider_id} className={featured && rider.rider_id === MARC_ID ? 'featured-row' : ''}>
            <td><span className={`position ${rider.position <= 3 ? 'top-position' : ''}`}>{String(rider.position).padStart(2, '0')}</span></td>
            <td><RiderName rider={rider} linked /><small>{rider.constructor || rider.team || t("Team unavailable")}</small></td>
            <td className="strong numeric">{number(rider.points)}</td><td className="muted numeric">{pointsWarning || rider.gap == null || rider.gap === 0 ? '—' : `−${number(rider.gap)}`}</td><td className="numeric">{number(rider.wins)}</td>
          </tr>)}</tbody></table></div>
        <SourceNote><p>{data.points_correction ? data.points_correction.note : official ? t('{standings}. Official positions and decimal points are preserved independently of race points. Wins, where shown, count only the {count} imported scoring GP races; missing historical wins are not inferred.', { standings: officialLabel, count: number(data.gp_results) }) : t("GP + Sprint points. Wins and GP finish countback exclude sessions awarding no points. Source adjustments outside the database are not included.")}</p>
          {data.points_correction && <p>{t("Independent sources:")}{' '}<a href={data.points_correction.source_url} target="_blank" rel="noreferrer">{t("Historical standings")}</a> · <a href={data.points_correction.corroborating_url} target="_blank" rel="noreferrer">L'Équipe</a></p>}
        </SourceNote>
      </DetailSection>
    </div>
    {official && leader.source_url && <SourceNote><p><a href={leader.source_url} target="_blank" rel="noreferrer">{season} · {t('official championship source')}</a></p></SourceNote>}
    <SourceNote><p>{final ? t("Finality is confirmed for the matching reviewed standings snapshot.") : t("Standings reflect the stored source snapshot.")}
      {' '}{t("Season completion does not establish complete race or timing archives, or certify independently corrected scores.")}</p>
      {final && data.lifecycle?.evidence && <p><a href={data.lifecycle.evidence.url} target="_blank" rel="noreferrer">{t("Finality evidence")}</a> ·
        <span lang="en">{data.lifecycle.evidence.review_note}</span> · {t('reviewed {date}', { date: date(data.lifecycle.evidence.confirmed_at, { year: 'numeric', month: 'short', day: 'numeric' }) })}</p>}</SourceNote>
  </>
}

function ResultTable({ data, category, highlight }: { data: Analysis; category: Category; highlight?: string | null }) {
  const { t, language, number } = useI18n()
  const openSource = useSourceEvidence()
  const [search, setSearch] = useState('')
  const results = data.results.filter((rider) => `${rider.rider} ${rider.team ?? ''}`.toLowerCase().includes(search.toLowerCase()))
  const times = data.laps.filter((lap) => !lap.is_pit && lap.lap_seconds != null).map((lap) => lap.lap_seconds!)
  const classificationTimes = data.results.flatMap((result) => result.best_lap_seconds == null ? [] : [result.best_lap_seconds])
  const recordedTimes = [...times, ...classificationTimes]
  const fastest = recordedTimes.length ? Math.min(...recordedTimes) : null
  const first = data.results.filter((result) => result.position === 1)
  const winner = first.length === 1 ? first[0] : null
  return <>
    <ResultStory data={data} category={category} />
    <div className="stats-grid">
      <Stat label={first.length > 1 ? t("SHARED RANK P1") : t("TOP CLASSIFIED")} value={first.length > 1 ? first.map((row) => row.rider).join(' / ') : winner?.rider ?? t("Unavailable")} note={winner?.constructor ?? data.session.session_label} />
      <div><Stat label={t("FASTEST LAP")} value={lapTime(fastest, language)} note={t("From classification and non-pit timing data")} />
        <button className="text-button" onClick={() => openSource({ title: 'Fastest-lap source inputs',
          description: 'All parsed classification best times and non-pit recorded laps used by this tile. Every tied minimum is marked; unrelated timing filters do not apply.',
          category, season: data.session.season_year, resultSession: data.session.session_id, resultMetric: 'fastest',
          minimum: fastest, expected: resultSourceRecords(data, 'fastest').length })}>{t('Explore contributing records')}</button></div>
      <div><Stat label={t("CLASSIFICATION ROWS")} value={data.results.length} note={t("{count} lap records available", { count: number(data.laps.length) })} />
        <button className="text-button" onClick={() => openSource({ title: 'Classification source records',
          description: 'The full classification cohort counted by the tile, before the table search. Nullable points, status and source identity are retained.',
          category, season: data.session.season_year, resultSession: data.session.session_id, resultMetric: 'classification', expected: data.results.length })}>{t('Explore contributing records')}</button></div>
    </div>
    {highlight && <p className="notice" role="status">{data.results.some((row) => row.rider_id === highlight)
      ? t("The requested rider is highlighted in this exact classification.") : t("The requested rider has no classification in this exact session; no replacement rider is highlighted.")}</p>}
    <DetailSection title={t("full classification")} initialOpen={highlight ? true : undefined} note={t("{count} riders · search and all times", { count: data.results.length })}><div className="section-heading"><div><p className="eyebrow">{t("THE RESULT")}</p><h2>{t("Classification")}</h2></div>
      <label className="search-label"><span className="sr-only">{t("Search riders or teams")}</span><input type="search" placeholder={t("Find rider or team…")} value={search} onChange={(event) => setSearch(event.target.value)} /></label>
    </div>
      {!data.results.length ? <DataState resource={{ error: null, retry: () => {} }} empty={t("No classification is available for this session.")} /> : <div className="table-scroll">
        <table className="results-table"><thead><tr><th>{t("Pos")}</th><th>{t("Rider / team")}</th><th>{t("Laps")}</th><th>{t("Time")}</th><th>{t("Gap")}</th><th>{t("Best lap")}</th><th>{t("Top speed (km/h)")}</th><th>{t("Pts")}</th><th>{t("Status")}</th></tr></thead>
          <tbody>{results.map((rider) => <tr key={rider.rider_id} className={rider.rider_id === highlight ? 'featured-row' : undefined}>
            <td><span className={`position ${(rider.position ?? 99) <= 3 ? 'top-position' : ''}`}>{rider.position == null ? '—' : String(rider.position).padStart(2, '0')}</span></td>
            <td><RiderName rider={rider} linked /><small>{rider.team ?? rider.constructor ?? t("Unavailable")}</small>{rider.source_kind !== 'official-api' && <SourceNote><p>{rider.rider}: {rider.source_kind === 'external' ? t("External archive classification") : t("Official classification · externally augmented")}</p></SourceNote>}</td>
            <td className="numeric">{rider.total_laps ?? '—'}</td><td className="numeric">{rider.time_text || '—'}</td><td className="numeric muted">{rider.gap_first || '—'}</td>
            <td className="numeric">{lapTime(rider.best_lap_seconds, language)}</td><td className="numeric">{rider.top_speed == null ? '—' : `${number(rider.top_speed, { minimumFractionDigits: 1, maximumFractionDigits: 1 })}`}</td><td className="strong numeric">{number(rider.points)}</td><td><span className="status-label">{rider.status ?? '—'}</span></td>
          </tr>)}</tbody>
        </table>
        {!results.length && <p className="panel-note" role="status">{t('No riders match “{search}”.', { search })}</p>}
      </div>}
      <SourceNote><p>{t("Classification: speed in km/h. A dash means the source does not contain that value; no timing is inferred.")}</p></SourceNote>
    </DetailSection>
  </>
}

export function LapComparison({ laps, riders, theme, scope, onEvidence }: {
  laps: Lap[]; riders: Rider[]; theme: string; scope: string; onEvidence?: OpenTimingEvidence
}) {
  const i18n = useI18n()
  const { t, language, number } = i18n
  const samples = lapSamples(laps, riders)
  const takeaway = lapTakeaway(laps, riders, i18n)
  const series = samples.map(({ rider, laps: recorded }) => {
    return {
      id: rider.rider_id, name: rider.rider, x: recorded.map((lap) => lap.lap_number),
      y: recorded.map((lap) => lap.lap_seconds), text: recorded.map((lap) => lapTime(lap.lap_seconds, language)),
    }
  })
  const params = new URLSearchParams(typeof window === 'undefined' ? '' : window.location.search)
  const details: PointDetail[][] = samples.map(({ rider, laps: recorded }) => recorded.map((lap) => ({
    title: t("{rider} · lap {lap}", { rider: rider.rider, lap: lap.lap_number }),
    description: t("{time} recorded lap under the current report filters. Missing sectors are not reconstructed.", { time: lapTime(lap.lap_seconds, language) }),
    action: onEvidence ? { label: t("Explore this rider’s timed-lap sample"), run: () => onEvidence('paddock_timed_laps', recorded.length, [rider.rider_id]) } : undefined,
    links: [
      ...(params.has('event') && params.has('session') ? [{ label: t("Open exact session classification"), href: profilePath(params, {
        view: 'results', highlight: rider.rider_id,
      }) }] : []),
      { label: t("Rider profile"), href: profilePath(params, { view: 'riders', rider: rider.rider_id }) },
    ],
  })))
  const bestLap = samples.flatMap((sample) => sample.laps).sort((a, b) =>
    a.lap_seconds! - b.lap_seconds! || a.rider_id.localeCompare(b.rider_id) || a.lap_number - b.lap_number)[0]
  const annotations = bestLap ? [{ x: bestLap.lap_number, y: bestLap.lap_seconds!,
    text: t("{rider}\nBest included lap {time}", { rider: bestLap.rider, time: lapTime(bestLap.lap_seconds, language) }), rider_id: bestLap.rider_id }] : []
  return <>
    <section className="panel"><div className="section-heading"><div><p className="eyebrow">{t("THE PACE")}</p><h2>{takeaway.title}</h2><p>{takeaway.detail}</p></div><Timer size={22} className="muted" /></div>
      <p className="panel-note">{t("Included recorded times under the current filters:")}{' '}{scope}{t(". Samples may contain different laps; this is not matched-lap or causal pace superiority.")}</p>
      {onEvidence && <button className="text-button" onClick={() => onEvidence('paddock_timed_laps', laps.length, riders.map((rider) => rider.rider_id))}>{t('Explore all {count} included timed laps', { count: number(laps.length) })}</button>}
      <div className="timing-labels">{samples.map((sample) => <div key={sample.rider.rider_id}
        style={{ borderLeftColor: `var(${riderStyle(sample.rider.rider_id).token})` }}>
        <RiderName rider={sample.rider} linked /><span>{number(sample.values.length)}{' '}{t("timed laps")}{sample.laps.length ? ` · ${t('lap-number span {first}–{last}', { first: Math.min(...sample.laps.map((lap) => lap.lap_number)), last: Math.max(...sample.laps.map((lap) => lap.lap_number)) })}` : ''}</span>
        <strong>{t("Median")}{' '}{lapTime(sample.median, language)}</strong></div>)}</div>
      {series.some((line) => line.x.length) ? <DrillPlot details={details} series={series} yTitle={t("Lap time (seconds)")} theme={theme} timing height={420} annotations={annotations} /> : <p className="panel-note" role="status">{t("No laps match these riders and filters.")}</p>}
    </section>
    <section className="panel"><div className="section-heading"><div><h2>{t("Pace at a glance")}</h2><p>{t("Calculated from the laps currently included above.")}</p></div></div>
      <div className="table-scroll"><table><thead><tr><th>{t("Rider")}</th><th>{t("Included laps")}</th><th>{t("Best")}</th><th>{t("Median")}</th><th>{t("Spread*")}</th></tr></thead>
        <tbody>{riders.map((rider) => {
          const values = laps.filter((lap) => lap.rider_id === rider.rider_id).flatMap((lap) => lap.lap_seconds == null ? [] : [lap.lap_seconds])
          return <tr key={rider.rider_id}><td><RiderName rider={rider} linked /></td><td className="numeric">{onEvidence ? <button className="text-button" aria-label={t("Explore {rider} included timed laps", { rider: rider.rider })} onClick={() => onEvidence('paddock_timed_laps', values.length, [rider.rider_id])}>{values.length}</button> : values.length}</td><td className="numeric">{lapTime(values.length ? Math.min(...values) : null, language)}</td><td className="numeric">{lapTime(median(values), language)}</td><td className="numeric">{values.length ? `${number(Math.max(...values) - Math.min(...values), { minimumFractionDigits: 3, maximumFractionDigits: 3 })}s` : '—'}</td></tr>
        })}</tbody></table></div>
      <SourceNote><p>{t("*Lap spread is slowest minus fastest included lap. Missing lap records are not interpolated.")}</p></SourceNote>
    </section>
  </>
}

export function SectorAnalysis({ laps, allLaps, riders, scope, onEvidence }: {
  laps: Lap[]; allLaps: Lap[]; riders: Rider[]; scope: string; onEvidence?: OpenTimingEvidence
}) {
  const i18n = useI18n()
  const { t, language, number } = i18n
  const benchmark = bestSectors(allLaps)
  const rows = riders.map((rider) => ({ rider, sectors: bestSectors(laps.filter((lap) => lap.rider_id === rider.rider_id)) }))
  const deltas = rows.flatMap((row) => row.sectors.flatMap((value, index) => value == null || benchmark[index] == null ? [] : [value - benchmark[index]!]))
  const maximum = Math.max(0.001, ...deltas)
  const ideal = benchmark.every((value) => value != null) ? benchmark.reduce<number>((total, value) => total + (value ?? 0), 0) : null
  const takeaway = sectorTakeaway(laps, riders, i18n)
  const benchmarkCount = allLaps.filter((lap) => benchmark.some((value, index) => value != null && lap.sectors[index] === value)).length
  return <>
    <div className="stats-grid">
      <Stat label={t("THEORETICAL BEST")} value={lapTime(ideal, language)} note={t("Sum of the fastest sectors; not an actual lap")} />
      <Stat label={t("SECTORS")} value={`${benchmark.filter((value) => value != null).length} / 4`} note={t("Based on all riders using the current lap filters")} />
      <Stat label={t("COMPARISON FIELD")} value={riders.length} note={t("Selected riders; filtered values may be unavailable")} />
    </div>
    {onEvidence && <div className="evidence-actions"><button className="text-button" onClick={() => onEvidence('paddock_sector_benchmark', benchmarkCount)}>{t("Explore all-rider sector benchmark contributors")}</button></div>}
    <section className="panel"><div className="section-heading"><div><p className="eyebrow">{t("BEST SECTORS / SELECTED RIDERS")}</p><h2>{takeaway.title}</h2><p>{takeaway.detail}</p></div><span className="quiet-badge">{t("Seconds")}</span></div>
      <p className="panel-note">{t("Best recorded sectors under the current filters:")}{' '}{scope}{t(". Theoretical sums can combine different laps, not actual completed laps. Table gaps use all included session riders, including those not selected.")}</p>
      <div className="table-scroll"><table className="sector-table"><thead><tr><th>{t("Rider")}</th>{benchmark.map((value, index) => <th key={index}><span>{t("SECTOR")}{' '}{index + 1}</span><small>{t("Session best")}{' '}{value != null && onEvidence ? <button className="text-button" aria-label={t("Explore sector {sector} all-rider benchmark", { sector: index + 1 })} onClick={() => onEvidence('paddock_sector_benchmark', allLaps.filter((lap) => lap.sectors[index] === value).length, undefined, index + 1)}>{number(value, { minimumFractionDigits: 3, maximumFractionDigits: 3 })}s</button> : value == null ? '—' : `${number(value, { minimumFractionDigits: 3, maximumFractionDigits: 3 })}s`}</small></th>)}<th>{t("Theoretical lap")}</th></tr></thead>
        <tbody>{rows.map(({ rider, sectors }) => <tr key={rider.rider_id}><td><RiderName rider={rider} linked /><small>{laps.filter((lap) => lap.rider_id === rider.rider_id).length}{' '}{t("included laps")}</small></td>{sectors.map((value, index) => {
          const delta = value == null || benchmark[index] == null ? null : value - benchmark[index]!
          const strength = delta == null ? 0 : 7 + (delta / maximum) * 32
          return <td key={index}><div className={`sector-cell ${delta === 0 ? 'sector-best' : ''}`} style={{ backgroundColor: `color-mix(in srgb, var(--cp-accent) ${strength}%, var(--cp-surface))` }}>
            <strong>{value != null && onEvidence ? <button className="text-button" aria-label={t("Explore {rider} sector {sector} minimum ties", { rider: rider.rider, sector: index + 1 })} onClick={() => onEvidence('paddock_sector_best', laps.filter((lap) => lap.rider_id === rider.rider_id && lap.sectors[index] === value).length, [rider.rider_id], index + 1)}>{number(value, { minimumFractionDigits: 3, maximumFractionDigits: 3 })}</button> : value == null ? '—' : number(value, { minimumFractionDigits: 3, maximumFractionDigits: 3 })}</strong><span>{delta == null ? t("Unavailable") : delta === 0 ? t("SESSION BEST") : `+${number(delta, { minimumFractionDigits: 3, maximumFractionDigits: 3 })}`}</span>
          </div></td>
        })}<td className="numeric strong">{sectors.every((value) => value != null) && onEvidence ? <button className="text-button" aria-label={t("Explore {rider} theoretical-sector contributors", { rider: rider.rider })} onClick={() => onEvidence('paddock_sector_best',
          laps.filter((lap) => lap.rider_id === rider.rider_id && sectors.some((value, index) => value != null && lap.sectors[index] === value)).length, [rider.rider_id])}>{lapTime(sectors.reduce<number>((total, value) => total + (value ?? 0), 0), language)}</button> : lapTime(sectors.every((value) => value != null) ? sectors.reduce<number>((total, value) => total + (value ?? 0), 0) : null, language)}</td></tr>)}</tbody>
      </table></div>
      <div className="heatmap-legend"><span>{t("Smaller gap")}</span><i /><i /><i /><span>{t("Larger gap")}</span></div>
      <SourceNote><p>{t("Best sectors may come from different laps. The session benchmark includes unselected riders. Missing sectors remain blank rather than counting as zero.")}</p></SourceNote>
    </section>
  </>
}

function AnalysisPanel({ data, view, theme, category, params, update }: {
  data: Analysis; view: View; theme: string; category: Category; params: URLSearchParams; update: UpdateLocation
}) {
  const { t, number } = useI18n()
  const available = [...new Map(data.laps.map((lap) => [lap.rider_id, {
    rider_id: lap.rider_id, rider: lap.rider, number: lap.number,
  }])).values()]
  const ordered = [...available].sort((a, b) => {
    if (a.rider_id === MARC_ID) return -1
    if (b.rider_id === MARC_ID) return 1
    const rank = (rider: Rider) => data.results.find((result) => result.rider_id === rider.rider_id)?.position ?? 999
    return rank(a) - rank(b)
  })
  const selected = params.has('riders') ? (params.get('riders') ?? '').split(',').filter((id) => ordered.some((rider) => rider.rider_id === id))
    : ordered.slice(0, 3).map((rider) => rider.rider_id)
  const setSelected = (values: string[]) => update({ riders: values.join(',') })
  const excludePit = params.get('exclude_pit') !== '0'
  const excludeSlow = params.get('exclude_slow') !== '0'
  const matchesTimingScope = (scope: TimingEvidenceScope | undefined) => scope?.sessionId === data.session.session_id &&
    scope.category === category && scope.excludePit === excludePit && scope.excludeSlow === excludeSlow &&
    JSON.stringify(scope.selection) === JSON.stringify(selected) &&
    ((view === 'laps' && scope.metric === 'paddock_timed_laps') || (view === 'sectors' && scope.metric !== 'paddock_timed_laps'))
  const readTimingScope = () => {
    const saved = typeof window !== 'undefined' ? savedTimingEvidence(window.history?.state?.paddock?.timingEvidence) : undefined
    return matchesTimingScope(saved?.scope) ? saved?.scope : undefined
  }
  const [timingEvidence, setTimingEvidenceValue] = useState<TimingEvidenceScope | undefined>(readTimingScope)
  const timingFocus = useEvidenceFocus('Contributing timing records')
  useEffect(() => {
    const restore = () => setTimingEvidenceValue(savedTimingEvidence(window.history.state?.paddock?.timingEvidence)?.scope)
    window.addEventListener('popstate', restore)
    window.addEventListener('paddock-report-navigation', restore)
    return () => {
      window.removeEventListener('popstate', restore)
      window.removeEventListener('paddock-report-navigation', restore)
    }
  }, [])
  const setTimingEvidence = (scope: TimingEvidenceScope | undefined) => {
    writeTimingEvidence(scope); setTimingEvidenceValue(scope)
    if (scope) timingFocus.reveal()
    else timingFocus.restore()
  }
  const openTiming: OpenTimingEvidence = (metric, expected, riderIds, sector) => setTimingEvidence({
    metric, expected, sessionId: data.session.session_id, category, selection: selected,
    excludePit, excludeSlow, ...(riderIds == null ? {} : { riders: riderIds }), ...(sector == null ? {} : { sector }),
  })
  if (view === 'results') return <ResultTable data={data} category={category} highlight={params.get('highlight')} />
  if (!data.laps.length) return <><DataState resource={{ error: null, retry: () => {} }} empty={t("Lap analysis is not available for this session. Results remain available.")} /><SourceNote><p>{t("Older events may not have timing PDFs.")}</p></SourceNote></>
  const allLaps = cleanLaps(data.laps, excludePit, excludeSlow)
  const unavailableRiders = (params.get('riders') ?? '').split(',').filter((id) => id && !ordered.some((rider) => rider.rider_id === id))
  const laps = allLaps.filter((lap) => selected.includes(lap.rider_id))
  const riders = ordered.filter((rider) => selected.includes(rider.rider_id))
  const scope = t('{scope}; pit laps {pit}; laps above 115% of each rider\'s median {slow}', {
    scope: `${data.session.season_year} / ${data.session.event_name} / ${data.session.session_label}`,
    pit: excludePit ? t('excluded') : t('included'), slow: excludeSlow ? t('excluded') : t('included'),
  })
  return <>
    {!!unavailableRiders.length && <p className="notice" role="status">{t("Some requested rider IDs have no timing records in this exact session. No replacement riders have been selected.")}</p>}
    <DetailSection title={t("comparison controls")} note={t("{count} riders selected · pit laps {pit} · slow laps {slow}", { count: selected.length, pit: excludePit ? t("excluded") : t("included"), slow: excludeSlow ? t("hidden") : t("included") })} className="rider-picker">
      <div className="section-heading"><div><h2>{t("Choose your comparison")}</h2><p>{selected.length}{' '}{t("selected · rider colors stay consistent across charts")}</p></div>
        <button className="text-button" onClick={() => setSelected(selected.length === ordered.length ? [] : ordered.map((rider) => rider.rider_id))}>{selected.length === ordered.length ? t("Clear selection") : t("Select all")}</button>
      </div>
      <div className="rider-chips">{ordered.map((rider) => <label key={rider.rider_id} className={`rider-chip ${selected.includes(rider.rider_id) ? 'selected' : ''}`}>
        <input type="checkbox" checked={selected.includes(rider.rider_id)} onChange={(event) => setSelected(event.target.checked ? [...selected, rider.rider_id] : selected.filter((id) => id !== rider.rider_id))} />
        <RiderName rider={rider} />
      </label>)}</div>
      <div className="lap-options">
        <label><input type="checkbox" checked={excludePit} onChange={(event) => update({ exclude_pit: event.target.checked ? '1' : '0' })} />{t("Exclude pit laps")}</label>
        <label><input type="checkbox" checked={excludeSlow} onChange={(event) => update({ exclude_slow: event.target.checked ? '1' : '0' })} />{t("Hide laps slower than 115% of each rider’s median")}</label>
        <span>{number(laps.length)}{' '}{t("laps included")}</span>
      </div>
    </DetailSection>
    {timingEvidence && matchesTimingScope(timingEvidence) && <TimingEvidence key={JSON.stringify(timingEvidence)} scope={timingEvidence} params={params} close={() => setTimingEvidence(undefined)} />}
    {!riders.length ? <p className="selection-message" role="status">{t("Select at least one rider to begin the comparison.")}</p>
      : view === 'laps' ? <LapComparison laps={laps} riders={riders} theme={theme} scope={scope} onEvidence={openTiming} />
        : <SectorAnalysis laps={laps} allLaps={allLaps} riders={riders} scope={scope} onEvidence={openTiming} />}
  </>
}

export function EventCompletionNotice({ event }: { event: GrandPrix | undefined }) {
  const { t } = useI18n()
  return event?.completion_status === 'operator_declared_complete'
    ? <p className="notice">{t('Event completion confirmed by the operator. Standings and archive coverage are recorded separately.')}</p>
    : null
}

function SessionWorkspace({ season, category, params, update, view, theme }: {
  season: number; category: Category; params: URLSearchParams; update: UpdateLocation; view: View; theme: string
}) {
  const { t, date, language } = useI18n()
  const eventResource = useResource<GrandPrix[]>(categoryPath(`/api/events?season=${season}`, category))
  const events = eventResource.data ?? []
  const event = params.has('event') ? events.find((item) => item.event_id === params.get('event')) : events.at(-1)
  const sessionResource = useResource<Session[]>(event ? categoryPath(`/api/events/${event.event_id}/sessions`, category) : null)
  const sessions = sessionResource.data ?? []
  const session = params.has('session') ? sessions.find((item) => item.session_id === params.get('session'))
    : sessions.findLast((item) => item.session_type === 'RAC') ?? sessions.at(-1)
  const analysis = useResource<Analysis>(session ? categoryPath(`/api/sessions/${session.session_id}/analysis`, category) : null)
  const failed = [eventResource, sessionResource, analysis].find((resource) => resource.error)
  const invalidEvent = params.has('event') && events.length > 0 && !events.some((item) => item.event_id === params.get('event'))
  const invalidSession = params.has('session') && sessions.length > 0 && !sessions.some((item) => item.session_id === params.get('session'))
  const invalidClass = params.has('class') && analysis.data?.session.class != null && params.get('class') !== analysis.data.session.class
  useEffect(() => {
    if (event && session && (!params.has('event') || !params.has('session'))) {
      update({ event: event.event_id, session: session.session_id })
    }
  }, [event, session, params, update])
  return <>
    <div className="page-heading" lang={language}><div><p className="eyebrow">{t('session.inside')}</p><h1>{t(`nav.${view}`)}.</h1><p>{t(`nav.${view}.detail`)}</p></div></div>
    <div className="session-filters panel">
      <label>{t("Grand Prix")}<select value={event?.event_id ?? ''} disabled={!events.length} onChange={(change) => update({ event: change.target.value, session: null })}>
        {!events.length && <option value="">{t("No events available")}</option>}
        {events.map((item) => <option key={item.event_id} value={item.event_id}>{item.short_name} / {item.event_name}</option>)}
      </select></label>
      <label>{t("Session")}<select value={session?.session_id ?? ''} disabled={!sessions.length} onChange={(change) => update({ event: event?.event_id ?? null, session: change.target.value })}>
        {!sessions.length && <option value="">{t("No sessions available")}</option>}
        {sessions.map((item) => <option key={item.session_id} value={item.session_id}>{item.session_label}{item.session_number != null ? ` · ${item.session_number}` : ''}{item.class ? ` / ${item.class}` : ''}</option>)}
      </select></label>
    </div>
    <EventCompletionNotice event={event} />
    {(invalidEvent || invalidSession) && <p className="notice" role="status">{t('The requested {scope} is unavailable in this scope. Choose an available destination; no other race has been substituted.', { scope: invalidEvent ? t('Grand Prix') : t('Session').toLowerCase() })}</p>}
    {event && session && <div className="event-strip"><div><strong>{event.circuit_key ? <a href={profilePath(params, {
      view: 'circuits', circuit: event.circuit_key, category, season: String(season),
    })}>{event.circuit_name ?? event.event_name}</a> : event.circuit_name ?? event.event_name}</strong><span lang={language}>{event.country_name} · {date(session.session_date)}</span></div><div>{session.weather && <span>{session.weather}</span>}{session.air_temp && <span>{t("Air")}{' '}{session.air_temp}</span>}{session.ground_temp && <span>{t("Track")}{' '}{session.ground_temp}</span>}</div></div>}
    {event?.circuit_name && <CircuitContext name={event.circuit_name} circuitKey={event.circuit_key} season={season} />}
    {analysis.data?.results.some((row) => row.source_kind !== 'official-api') && <SourceNote><p>{t("This classification includes verified external archive supplementation. The rider-specific notes identify supplemented and external-only rows; no missing timing is invented.")}</p></SourceNote>}
    {invalidClass ? <DataState empty={t("The requested actual class does not match this exact session. No different classification has been substituted.")} /> : failed ? <DataState resource={failed} />
      : (eventResource.loading && !eventResource.data) || (sessionResource.loading && !sessionResource.data) || (analysis.loading && !analysis.data) ? <Loading />
        : !events.length || !sessions.length ? <DataState resource={{ error: null, retry: () => {} }} empty={t("No classified sessions are available for this season or event.")} />
          : analysis.data && <AnalysisPanel key={`${category}:${analysis.data.session.session_id}`} data={analysis.data} view={view} theme={theme} category={category} params={params} update={update} />}
  </>
}

export default function App() {
  const [params, setParams] = useState(() => new URLSearchParams(window.location.search))
  const { navigate, followLink, returnTo, changeLanguage } = useReportNavigation(setParams)
  const language = selectedLanguage(params)
  const { t } = localizer(language)
  const [theme, setTheme] = useState(() => document.documentElement.dataset.theme ?? 'light')
  const [menuOpen, setMenuOpen] = useState(false)
  const view: View = selectedView(params)
  const category = selectedCategory(params.get('category'))
  const resource = useResource<number[]>(category && view !== 'riders' ? categoryPath('/api/seasons', category) : null, language)
  const seasons = resource.data ?? []
  const season = selectedSeason(params, seasons)
  const categoryLabel = category && season ? seasonCategory(category, season) : category ? categories[category] : t('shell.unknownCategory')
  const classicParams = new URLSearchParams(params)
  classicParams.set('view', view)
  if (view === 'riders' && !classicParams.has('rider')) classicParams.set('rider', MARC_ID)
  if (view !== 'riders' && category) classicParams.set('category', category)
  if (view !== 'riders' && view !== 'circuits' && season) classicParams.set('season', String(season))
  classicParams.set('lang', language)
  const classicContext = classicPath(classicUrl, classicParams)
  const queryError = reportQueryError(params)
  useEffect(() => {
    document.title = `MotoGP | ${localizer(language).t(`nav.${view}`)}`
    document.documentElement.setAttribute('lang', language)
  }, [view, language])

  useEffect(() => {
    const onPopState = () => {
      const next = new URLSearchParams(window.location.search)
      const nextTheme = next.get('clawpilotTheme') ?? (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')
      document.documentElement.dataset.theme = nextTheme
      setTheme(nextTheme)
    }
    window.addEventListener('popstate', onPopState)
    return () => window.removeEventListener('popstate', onPopState)
  }, [])

  const update: UpdateLocation = (values) => {
    const next = selectionParams(new URLSearchParams(window.location.search), values)
    navigate(next)
  }
  const toggleTheme = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    document.documentElement.dataset.theme = next
    setTheme(next)
    update({ clawpilotTheme: next })
  }

  return <LanguageProvider language={language}><div className="app-shell" onClick={followLink}>
    <a className="skip-link" href="#main">{t('shell.skip')}</a>
    <aside className={`sidebar ${menuOpen ? 'menu-open' : ''}`}>
      <a className="brand" href={profilePath(params, { view: 'riders', rider: MARC_ID })} onClick={(event) => { event.preventDefault(); update({ view: 'riders', rider: MARC_ID }) }}>
        <span className="brand-mark" aria-hidden="true"><i /><i /><i /><i /></span><span>MotoGP<span className="brand-sub">{t('shell.brand')}</span></span>
      </a>
      <button className="mobile-menu icon-button" aria-label={t('shell.toggleNavigation')} aria-expanded={menuOpen} onClick={() => setMenuOpen(!menuOpen)}><Menu size={23} /></button>
      <div className="sidebar-content">
        <p className="nav-caption">{t('shell.paddock').toLocaleUpperCase(language)}</p>
        <nav aria-label={t('shell.navigation')}>{views.map(({ id, icon: Icon }) => <a key={id} href={navigationPath(params, id)} className={view === id ? 'active' : ''} aria-current={view === id ? 'page' : undefined}
          onClick={(event) => { event.preventDefault(); update({ view: id }); setMenuOpen(false) }}>
          <Icon size={19} /><span>{t(`nav.${id}`)}</span>{view === id && <ChevronRight size={15} className="nav-chevron" />}
        </a>)}</nav>
        <div className="sidebar-bottom"><span className="preview-tag">{t('shell.preview')}</span><h3>{t('shell.people')}</h3><p>{t('shell.description')}</p>
          {!queryError && <a className="classic-link" href={classicContext} target="_blank" rel="noreferrer">{t('shell.analysis')}<ArrowUpRight size={16} aria-hidden="true" /></a>}
          <div className="sidebar-foot"><Gauge size={14} /><span>{t('shell.readOnly')}</span></div>
        </div>
      </div>
    </aside>
    <div className="main-shell">
      <header className="topbar"><div className="breadcrumb"><span>{view === 'riders' ? t('shell.paddock') : view === 'circuits' ? t('nav.circuits') : categoryLabel}</span><ChevronRight size={13} /><strong>{view === 'riders' ? t('shell.riderStories') : view === 'circuits' ? params.get('season') ?? t('shell.allYears') : season ?? t('shell.season')}</strong></div>
        <div className="topbar-actions">
          {!queryError && <a className="streamlit-link" href={classicContext} target="_blank" rel="noreferrer" title={t('shell.openAnalysis')}>{t('shell.analysis')}<ArrowUpRight size={16} aria-hidden="true" /></a>}
          <label className="season-select language-select"><span>{t('shell.language').toLocaleUpperCase(language)}</span><select aria-label={t('shell.language')} value={language} onChange={(event) => {
            if (isLanguage(event.target.value)) changeLanguage(event.target.value)
          }}>{Object.entries(languages).map(([code, name]) => <option key={code} value={code} lang={code}>{name}</option>)}</select></label>
          {view !== 'riders' && <><label className="season-select category-select"><span>{t('shell.category').toLocaleUpperCase(language)}</span><select aria-label={t('shell.category')} value={category ?? ''} onChange={(event) => update({ category: event.target.value })}>
            {!category && <option value="" disabled>{t('shell.unsupportedCategory')}</option>}
            {Object.entries(categories).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select></label>
          {view !== 'circuits' && <label className="season-select"><span>{t('shell.season').toLocaleUpperCase(language)}</span><select aria-label={t('shell.season')} value={season ?? ''} disabled={!seasons.length} onChange={(event) => update({ season: event.target.value })}>
          {season && !seasons.includes(season) && <option value={season}>{t('shell.unavailableSeason', { season })}</option>}
          {!seasons.length && <option value="">—</option>}{seasons.map((year) => <option key={year} value={year}>{year}</option>)}
        </select></label>}</>}
          <button className="icon-button" aria-label={t(theme === 'dark' ? 'shell.theme.light' : 'shell.theme.dark')} onClick={toggleTheme}>{theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}</button>
          <button className="icon-button" aria-label={t('shell.refresh')} onClick={() => window.location.reload()}><RefreshCw size={17} /></button>
        </div>
      </header>
      <PageNotes><main id="main" lang={language}><SourceEvidenceProvider params={params}>
        {returnTo && <a className="text-button report-return" lang={language} href={returnTo.search} data-return-report>{t('shell.return')} <ArrowUpRight size={14} aria-hidden="true" /></a>}
        {['laps', 'sectors'].includes(view) && <SourceNote><p>{t("Classic opens this report context, but its fixed timing-filter methodology differs from Paddock's selectable pit/slow filters. Cross-app results are not asserted to be equivalent.")}</p></SourceNote>}
        {view !== 'riders' && category && params.has('season') && seasons.length > 0 && Number(params.get('season')) !== season && <p className="notice" role="status">{t('The requested season value is invalid. Showing {season}.', { season: season ?? t('Unavailable') })}</p>}
        {queryError ? <DataState empty={queryError} /> : view === 'riders' ? <RiderPage params={params} update={update} theme={theme} /> : !category ? <DataState resource={{ error: null, retry: () => {} }} empty={t("This category key is unsupported. Choose a Grand Prix category above.")} />
          : view === 'circuits' ? <CircuitHistory key={`${params.get('circuit')}:${category}:${params.get('season')}:${params.get('class')}`} params={params} category={category} />
          : resource.error ? <DataState resource={resource} /> : resource.loading && !resource.data ? <Loading />
          : !season || !seasons.includes(season) ? <DataState resource={resource} empty={t('No data is available for {category}{season}. Choose another season or category.', { category: categoryLabel, season: season ? t(' in {season}', { season }) : '' })} />
            : view === 'championship' ? <ChampionshipPage key={category} season={season} category={category} theme={theme} />
              : <SessionWorkspace key={`${category}:${season}`} season={season} category={category} params={params} update={update} view={view} theme={theme} />}
      </SourceEvidenceProvider></main></PageNotes>
      <footer><span>MotoGP Race Intelligence <span className="footer-divider">/</span> {t('shell.footer', { language: languages[language] })}</span><span>{t('shell.sources')} <ArrowRight size={13} /></span></footer>
    </div>
  </div></LanguageProvider>
}
