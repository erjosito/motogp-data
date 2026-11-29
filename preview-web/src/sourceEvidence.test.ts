import { describe, expect, it } from 'vitest'
import { resultSourceRecords, savedChartPoints, savedSourceEvidence, sourceIdentity } from './sourceRecords'
import { reportLanguage } from './reportNavigation'
import { seasonSourceDetails } from './seasonSources'
import { leadingPairChart, seasonCharts } from './seasonCharts'
import type { Analysis, Championship, Standing } from './types'
import type { SourceScope } from './sourceRecords'

const standings: Standing[] = ['one', 'two', 'three', 'four'].map((id, index) => ({
  rider_id: id, rider: 'Same display name', number: null, position: index + 1, points: 100 - index * 20,
  gap: index * 20, wins: 4 - index, podiums: 5 - index, constructor: null, team: null, series: [],
}))
const base: Championship = {
  season: 2026, category: 'premier', standings, rounds: [], gp_results: 10, weekends: 10, scoring_sessions: 10,
  standings_source: 'official', is_final: false, external_sources_used: false, official_points_inconsistent: false,
  points_warning: null, comeback: null,
  story: { kind: 'standings', headline: '', accent: '', summary: '', metric_label: '', metric: 0, metric_note: '', context_url: null },
}

describe('faithful chart source actions', () => {
  it('preserves bounded chart-point disclosure identities across language and source-return history', () => {
    const source = 'category=intermediate&season=2026&view=championship'
    const chartPoints = { source, points: { 'contender-points': { series: 7, point: 20 },
      'leading-pair-margin': { series: 0, point: 20 } } }
    expect(savedChartPoints(chartPoints)).toEqual(chartPoints)
    expect(reportLanguage({ search: `?${source}`, scroll: 10512, chartPoints }, 'es')?.chartPoints).toEqual(chartPoints)
    expect(savedChartPoints({ source, points: { gap: { series: 0, point: -1 } } })).toBeUndefined()
    expect(savedChartPoints({ source, points: { gap: { series: '0', point: 1 } } })).toBeUndefined()
    expect(savedChartPoints({ source, points: [] })).toBeUndefined()
  })
  it('maps stacked and rest-of-field points to stable counted identities, not trace names', () => {
    const data = { ...base, story: { ...base.story, kind: 'consistency' as const } }
    const charts = seasonCharts(data).charts
    const scopes: SourceScope[] = []
    const details = seasonSourceDetails(charts[1], data, new URLSearchParams(), scope => scopes.push(scope))
    details[0][1]!.action!.run()
    details[1][0]!.action!.run()
    expect(scopes.map(scope => new URL(scope.path!, 'https://test').searchParams.get('riders'))).toEqual(['two', 'one'])
    expect(scopes.map(scope => new URL(scope.path!, 'https://test').searchParams.get('metric'))).toEqual(['gp_wins', 'gp_other_podiums'])
    const share = seasonCharts(base).charts[1]
    seasonSourceDetails(share, base, new URLSearchParams(), scope => scopes.push(scope))[0][3]!.action!.run()
    expect(scopes.at(-1)!.path).toContain('riders=four')
  })

  it('discloses entire signed cumulative pair prefix before exposing exact record actions', () => {
    const part = { session_id: 'race-two', event_id: 'exact-event', event: 'GP', label: 'GP / Race 2', type: 'RAC', date: null }
    const data: Championship = { ...base, leading_pair: { rider_ids: ['one', 'two'], session_count: 4, missing_scores: [],
      history: [{ ...part, leader_points: -2, runner_up_points: 0, margin: -2, sessions: [part] }] } }
    const chart = leadingPairChart(data)!
    let scope: SourceScope | undefined
    const point = seasonSourceDetails(chart, data, new URLSearchParams('lang=es'), value => { scope = value })[0][0]!
    expect(point.links).toEqual([])
    point.action!.run()
    expect(scope!.path).toContain('through=race-two')
    expect(scope!.path).toContain('riders=one%2Ctwo')
    expect(scope!.path).toContain('metric=cumulative')
    expect(data.leading_pair!.history[0].margin).toBe(-2)
  })

  it('keeps an empty rest-of-field share explicit when fewer than three riders are classified', () => {
    for (const count of [1, 2, 3]) {
      const data = { ...base, standings: standings.slice(0, count).map(rider => ({ ...rider, wins: null, podiums: null })) }
      const chart = seasonCharts(data).charts[1]
      expect(chart.id).toBe('points-share')
      const scopes: SourceScope[] = []
      const details = seasonSourceDetails(chart, data, new URLSearchParams(), scope => scopes.push(scope))
      details[0][count]!.action!.run()
      const query = new URL(scopes[0].path!, 'https://test').searchParams
      expect(query.has('riders')).toBe(true)
      expect(query.get('riders')).toBe('')
    }
  })

  it('provides deliberate actions for source snapshots and empty-session coverage', () => {
    const coverage: Championship = { ...base, standings: [], coverage: { sessions: 3, classified_sessions: 1, classification_rows: 2, lap_rows: 4 } }
    const scopes: SourceScope[] = []
    for (const data of [base, coverage, { ...base, official_points_inconsistent: true }]) {
      for (const chart of seasonCharts(data).charts) {
        const details = seasonSourceDetails(chart, data, new URLSearchParams(), scope => scopes.push(scope))
        expect(details.flat()).toHaveLength(chart.series.reduce((sum, series) => sum + series.y.length, 0))
        for (const point of details.flat()) {
          expect(point?.action).toBeDefined()
          point!.action!.run()
        }
      }
    }
    expect(scopes.find(scope => scope.path?.includes('coverage_without'))?.expected).toBe(2)
    expect(scopes.some(scope => scope.path?.includes('metric=standings'))).toBe(true)
  })
})

describe('Results tile raw inputs', () => {
  const result = { ...standings[0], source_kind: 'official-api' as const, position: 1,
    total_laps: 4, time_text: null, gap_first: null, best_lap_seconds: 60, best_lap_time: "1'00.000",
    top_speed: null, status: null }
  const lap = { rider_id: 'two', rider: 'Same display name', number: null, lap_number: 1, lap_seconds: 60,
    lap_time: '1:00.000', sectors: [null, null, null, null], speed_kmh: null, is_pit: false, run_number: null,
    front_tyre: null, rear_tyre: null }
  const data: Analysis = { session: { session_id: 'exact', event_id: 'event', class: 'Moto2', season_year: 2026,
    short_name: 'GP', event_name: 'GP', circuit_name: null, country_name: null, session_type: 'RAC',
    session_label: 'Race', session_date: null, weather: null, air_temp: null, ground_temp: null },
    results: [result, { ...result, rider_id: 'zero', points: null, best_lap_seconds: null }],
    laps: [lap, { ...lap, lap_number: 2, lap_seconds: 50, is_pit: true },
      { ...lap, lap_number: 3, lap_seconds: 75 }, { ...lap, lap_number: 4, lap_seconds: null }] }
  it('retains all actual fastest inputs and both raw tied minima without pit or null substitution', () => {
    const rows = resultSourceRecords(data, 'fastest')
    expect(rows.map(row => row.seconds)).toEqual([60, 75, 60])
    expect(rows.filter(row => row.contributes).map(row => row.kind)).toEqual(['lap', 'classification-best'])
    expect(rows.filter(row => row.contributes).map(row => row.rider_id)).toEqual(['two', 'one'])
    expect(new Set(rows.map(row => row.id)).size).toBe(3)
    expect(rows[0].lap_time).toBe('1:00.000')
    expect(rows[2].best_lap_time).toBe("1'00.000")
  })
  it('discloses the full classification count retaining null scores and exact class/identity', () => {
    const rows = resultSourceRecords(data, 'classification')
    expect(rows).toHaveLength(2)
    expect(rows[1].points).toBeNull()
    expect(rows.every(row => row.session_id === 'exact' && row.class === 'Moto2')).toBe(true)
  })
  it('preserves empty rider scope while allowing language-only restoration, rejecting external history paths', () => {
    expect(sourceIdentity(new URLSearchParams('view=laps&riders=&lang=es'))).toBe(sourceIdentity(new URLSearchParams('lang=it&riders=&view=laps')))
    const scope: SourceScope = { title: 'Classification source records', description: 'The full classification cohort counted by the tile, before the table search. Nullable points, status and source identity are retained.',
      season: 2026, category: 'intermediate', resultSession: 'exact', resultMetric: 'classification', expected: 2 }
    const saved = { scope, source: 'view=results', offset: 50 }
    expect(savedSourceEvidence(saved)).toEqual(saved)
    expect(savedSourceEvidence({ ...saved, scope: { ...scope, path: '//outside.invalid' } })).toBeUndefined()
    expect(savedSourceEvidence({ ...saved, scope: { ...scope, path: '/api/championship/source-evidence?metric=standings' } })).toBeUndefined()
    expect(savedSourceEvidence({ ...saved, scope: { ...scope, resultMetric: 'fastest' } })).toBeUndefined()
  })
})
