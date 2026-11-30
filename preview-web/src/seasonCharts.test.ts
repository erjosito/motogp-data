/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { MARC_ID } from './data'
import { leadingPairChart, seasonCharts } from './seasonCharts'
import type { Championship, Standing } from './types'
import { ChampionshipContent } from './App'
import { contenderPointsPoint, leadingPairPoint } from './drillDown'
import { localizer } from './i18n'

function standing(rider_id: string, points: number, position: number, extra: Partial<Omit<Standing, 'constructor'>> = {}): Standing {
  return { rider_id, rider: rider_id, points, position, number: null, gap: 100 - points,
    wins: null, podiums: null, team: null, constructor: null, series: [], ...extra }
}

function championship(standings: Standing[], extra: Partial<Championship> = {}): Championship {
  return { season: 1967, category: 'premier', standings: standings.map((rider) => ({ ...rider, gap: standings[0].points - rider.points })),
    rounds: [], gp_results: 0, weekends: 0, scoring_sessions: 0,
    standings_source: 'official', is_final: true, external_sources_used: false, comeback: null,
    official_points_inconsistent: false, points_warning: null,
    story: { kind: 'standings', headline: 'Story', accent: 'Evidence', summary: 'Summary',
      metric_label: 'Points', metric: 100, metric_note: 'Official', context_url: null }, ...extra }
}

describe('evidence-led season chart pairs', () => {
  it.each(['en', 'es', 'it'] as const)('preserves the missing-gap layout code in %s while localizing display metadata', (language) => {
    const standings = [standing('source-first', 46.5, 1, { gap: null }),
      standing('source-second', 41.25, 2, { gap: null })]
    const data = championship(standings, { standings })
    const before = structuredClone(data)
    const chart = seasonCharts(data, localizer(language))
    expect(chart.layout).toBe('standings')
    expect(chart.charts.map(item => item.id)).toEqual(['supplied-scores', 'rank-versus-supplied-score'])
    if (language !== 'en') expect(chart.charts[0].title).not.toBe(seasonCharts(data).charts[0].title)
    expect(data).toEqual(before)
  })

  it('replaces the field-gap lollipop with all-GP cumulative curves for the eight displayed contenders', () => {
    const standings = Array.from({ length: 10 }, (_, index) => standing(`stable-${index}`, 100 - index, index + 1))
    const history = ['THA', 'NED', 'VAL'].map((event, index) => {
      const round = { session_id: `exact-${index}`, event_id: `event-${index}`, event,
        type: 'RAC', label: `${event} / Race`, date: null }
      return { ...round, sessions: [round],
        points: Object.fromEntries(standings.slice(0, 8).map((rider, rank) => [rider.rider_id, index === 2 ? rider.points : index * 25 + rank])) }
    })
    const data = championship(standings, { season: 2026, category: 'intermediate',
      contender_points: { rider_ids: standings.slice(0, 8).map((rider) => rider.rider_id),
        history, session_count: 3, missing_scores: [] } })
    const before = structuredClone(data)
    const charts = seasonCharts(data).charts
    expect(charts[0].id).toBe('leading-pair')
    expect(charts[1].id).toBe('contender-points')
    expect(charts[1].kind).toBe('line')
    expect(charts[1].series).toHaveLength(8)
    expect(new Set(charts[1].series.map((series) => series.markerSymbol)).size).toBe(8)
    expect(charts[1].series.map((series) => series.id)).toEqual(standings.slice(0, 8).map((rider) => rider.rider_id))
    expect(charts[1].series[0].x).toEqual(['1 / THA', '2 / NED', '3 / VAL'])
    expect(charts[1].series[0].y).toEqual([0, 25, 100])
    expect(charts[1].series[7].y).toEqual([7, 32, 93])
    expect(charts[1].gpTicks).toBe(true)
    expect(charts[1].rank).toBeUndefined()
    expect(charts[1].note).toContain('All ending totals match')
    const html = renderToStaticMarkup(createElement(ChampionshipContent, { data, category: 'intermediate', theme: 'dark' }))
    expect(html).toContain('data-season-chart="contender-points"')
    expect(html).not.toContain('data-chart-kind="lollipop"')
    expect(html).toContain("Explore the contenders&#x27; cumulative points")
    expect(html).toContain('keyboard and table alternative')
    expect(html).not.toContain('highlight=stable-7')
    expect(data).toEqual(before)
    const mismatched = { ...data, contender_points: { ...data.contender_points!, rider_ids: [...data.contender_points!.rider_ids].reverse() } }
    expect(seasonCharts(mismatched).charts[1].id).toBe('margins')
  })

  it('does not turn missing contender totals into zero or conceal standings differences', () => {
    const round = { session_id: 'last', event_id: 'event', event: 'VAL', type: 'RAC', label: 'VAL / Race', date: null }
    const point = { ...round, points: { first: 25, second: null }, sessions: [round] }
    const data = championship([standing('first', 30, 1), standing('second', 25, 2)], {
      season: 2026, contender_points: { rider_ids: ['first', 'second'], history: [point], session_count: 1,
        missing_scores: [{ rider_id: 'second', session_id: 'last' }] },
    })
    const chart = seasonCharts(data).charts[1]
    expect(chart.series[1].y).toEqual([null])
    expect(chart.note).toContain('first: 25 race points / 30 standings points')
    expect(chart.note).toContain('1 missing contender scores')
    const detail = contenderPointsPoint(point, data.standings[1], 2026, 'intermediate', new URLSearchParams('lang=it'))
    expect(detail.description).toContain('Non viene assegnato un totale cumulativo')
    expect(detail.links[0].href).toContain('session=last')
    expect(detail.links[0].href).toContain('highlight=second')
    expect(detail.links[0].href).toContain('lang=it')
    const allMissing = { ...data, contender_points: { ...data.contender_points!,
      history: [{ ...point, points: { first: null, second: null } }],
      missing_scores: [{ rider_id: 'first', session_id: 'last' }, { rider_id: 'second', session_id: 'last' }],
    } }
    expect(seasonCharts(allMissing).charts[1].note).toContain('No ending cumulative totals are available')
  })

  it('adds a chronological leading-pair margin without replacing the endpoint scatter or hardcoding riders', () => {
    const rounds = ['THA', 'BRA', 'VAL'].map((event, index) => ({
      session_id: `session-${index}`, event_id: `event-${index}`, event, label: `${event} / Race`,
      type: 'RAC', date: null,
    }))
    const data = championship([standing('actual-first', 302.5, 1), standing('actual-second', 302, 2)], {
      season: 2026, category: 'intermediate', rounds,
      leading_pair: { rider_ids: ['actual-first', 'actual-second'], session_count: 3, missing_scores: [],
        history: rounds.map((round, index) => ({ ...round, leader_points: [10, 35, 302.5][index],
          runner_up_points: [12.5, 35, 302][index], margin: [-2.5, 0, 0.5][index], sessions: [round] })) },
    })
    const before = structuredClone(data)
    expect(seasonCharts(data).charts[0].id).toBe('leading-pair')
    const chart = leadingPairChart(data)!
    expect(chart.series[0].id).toBe('actual-first')
    expect(chart.series[0].x).toEqual(['1 / THA', '2 / BRA', '3 / VAL'])
    expect(chart.series[0].y).toEqual([-2.5, 0, 0.5])
    expect(chart.baseline).toBe(true)
    expect(chart.note).toContain('Both cumulative totals match')
    for (const language of ['es', 'it'] as const) {
      const translated = leadingPairChart(data, localizer(language))!
      expect(translated.series[0].y).toEqual([-2.5, 0, 0.5])
      expect(translated.series[0].id).toBe('actual-first')
      expect(translated.note).toContain('0,5')
      expect(translated.title).not.toBe(chart.title)
      expect(translated.series[0].hovertemplate).toContain('%{y:0=+,.3~f}')
      expect(translated.series[0].hovertemplate).toContain('%{fullData.name}')
    }
    const html = renderToStaticMarkup(createElement(ChampionshipContent, { data, category: 'intermediate', theme: 'light' }))
    expect(html).toContain('data-season-chart="leading-pair"')
    expect(html).toContain('data-season-chart="leading-pair-margin"')
    expect(html).toContain('Signed margin')
    expect(html).toContain('actual-first minus actual-second')
    expect(html).toContain('keyboard and table alternative')
    expect(html).toContain('keyboard and table alternative')
    expect(html).not.toContain('event=event-2&amp;session=session-2')
    expect(html).toContain('+0.5 pts')
    expect(data).toEqual(before)
    expect(leadingPairChart({ ...data, leading_pair: undefined })).toBeNull()
    expect(leadingPairChart({ ...data, leading_pair: { ...data.leading_pair!, rider_ids: ['other', 'actual-second'] } })).toBeNull()
  })

  it('omits incomplete margin charts and reports individual endpoint differences even if the margin matches', () => {
    const round = { session_id: 'exact-restart', event_id: 'exact-event', event: 'VAL',
      type: 'RAC', label: 'VAL / Race 2', date: null }
    const original = { ...round, session_id: 'exact-original', label: 'VAL / Race' }
    const point = { ...round, leader_points: 25, runner_up_points: 20, margin: 5, sessions: [original, round] }
    const data = championship([standing('first', 30, 1), standing('second', 25, 2)], {
      season: 2026, leading_pair: { rider_ids: ['first', 'second'], history: [point], session_count: 2, missing_scores: [] },
    })
    expect(leadingPairChart(data)!.note).toContain('Race scores and standings differ')
    const detail = leadingPairPoint(point, data.standings, 2026, 'intermediate', new URLSearchParams('lang=es'))
    expect(detail.description).toContain('first 25 menos second 20 = 5 puntos')
    expect(detail.description).not.toContain('strongest')
    expect(detail.links[0].href).toContain('session=exact-original')
    expect(detail.links[1].href).toContain('session=exact-restart')
    expect(detail.links[0].href).toContain('lang=es')
    expect(detail.links.at(-1)?.href).toContain('rider=second')
    const missing = { ...point, leader_points: null, margin: null }
    const incomplete = { ...data, leading_pair: { ...data.leading_pair!, history: [missing],
      missing_scores: [{ rider_id: 'first', session_id: 'exact-original' }] } }
    expect(leadingPairChart(incomplete)).toBeNull()
    expect(leadingPairPoint(missing, data.standings, 2026, 'intermediate', new URLSearchParams()).description).toContain('No cumulative margin')
    const html = renderToStaticMarkup(createElement(ChampionshipContent, { data: incomplete, category: 'intermediate', theme: 'dark' }))
    expect(html).not.toContain('data-season-chart="leading-pair-margin"')
    expect(html).not.toMatch(/pending|inconclusive/i)
  })

  it('retains the top-eight progression when a missing midseason score truncates the leading-pair margin', () => {
    const standings = Array.from({ length: 8 }, (_, index) => standing(`rider-${index}`, 276 - index * 20, index + 1))
    const rounds = ['AUT', 'CZE', 'VAL'].map((event, index) => ({
      session_id: `session-${index}`, event_id: `event-${index}`, event,
      type: 'RAC', label: `${event} / Race`, date: null,
    }))
    const data = championship(standings, { season: 2016, category: 'intermediate',
      contender_points: { rider_ids: standings.map((rider) => rider.rider_id), session_count: 3,
        missing_scores: [{ rider_id: 'rider-1', session_id: 'session-1' }],
        history: rounds.map((round, index) => ({ ...round, sessions: [round],
          points: Object.fromEntries(standings.map((rider, rank) =>
            [rider.rider_id, rank === 1 && index > 0 ? null : (index + 1) * 25 - rank])) })) },
      leading_pair: { rider_ids: ['rider-0', 'rider-1'], session_count: 3,
        missing_scores: [{ rider_id: 'rider-1', session_id: 'session-1' }],
        history: rounds.map((round, index) => ({ ...round, sessions: [round],
          leader_points: (index + 1) * 25, runner_up_points: index === 0 ? 24 : null,
          margin: index === 0 ? 1 : null })) },
    })
    const before = structuredClone(data)
    expect(leadingPairChart(data)).toBeNull()
    const progression = seasonCharts(data).charts[1]
    expect(progression.id).toBe('contender-points')
    expect(progression.series).toHaveLength(8)
    expect(progression.series[0].y).toEqual([25, 50, 75])
    expect(progression.series[1].y).toEqual([24, null, null])
    const html = renderToStaticMarkup(createElement(ChampionshipContent, { data, category: 'intermediate', theme: 'dark' }))
    expect(html).toContain('data-season-chart="contender-points"')
    expect(html).not.toContain('data-season-chart="leading-pair-margin"')
    expect(data).toEqual(before)
    const complete = { ...data,
      contender_points: { ...data.contender_points!, missing_scores: [],
        history: data.contender_points!.history.map((point, index) => ({
          ...point, points: { ...point.points, 'rider-1': (index + 1) * 25 - 1 },
        })) },
      leading_pair: { ...data.leading_pair!, missing_scores: [],
        history: data.leading_pair!.history.map((point, index) => ({
          ...point, runner_up_points: (index + 1) * 25 - 1, margin: 1,
        })) },
    }
    expect(leadingPairChart(complete)).not.toBeNull()
    expect(seasonCharts(complete).charts[1].id).toBe('contender-points')
  })

  it.each(['es', 'it'] as const)('localizes %s display metadata while preserving source order, fractional points and chart identities', (language) => {
    const data = championship([standing('Source Rider', 46.5, 1), standing('Other Rider', 41.25, 2)])
    const original = structuredClone(data)
    const englishCharts = seasonCharts(data)
    const translated = seasonCharts(data, localizer(language))
    expect(translated.layout).toBe(englishCharts.layout)
    expect(translated.charts.map(chart => chart.id)).toEqual(englishCharts.charts.map(chart => chart.id))
    expect(translated.charts.map(chart => chart.series.map(series => ({ id: series.id, x: series.x, y: series.y }))))
      .toEqual(englishCharts.charts.map(chart => chart.series.map(series => ({ id: series.id, x: series.x, y: series.y }))))
    expect(translated.charts[0].title).not.toBe(englishCharts.charts[0].title)
    expect(translated.charts[0].series[0].hovertemplate).toContain('%{x:,.3~f}')
    expect(translated.charts[0].series[0].hovertemplate).toContain(language === 'es' ? 'puntos' : 'punti')
    expect(data).toEqual(original)
  })
  it('keeps supplied 9/28/46 scores paired with official ranks without warnings or derived margins', () => {
    const standings = [standing('Agostini', 9, 1, { gap: null }), standing('Carruthers', 28, 2, { gap: null }),
      standing('Pasolini', 46, 3, { gap: null })]
    const data = championship(standings, {
      season: 1970, category: '350cc', standings,
      official_points_inconsistent: true,
      points_warning: 'Supplied point totals require source verification. Period scoring or source discrepancies may explain this.',
      story: { ...championship([]).story, kind: 'close-finish' },
    })
    const before = structuredClone(data)
    const result = seasonCharts(data)
    expect(result.layout).toBe('source-verification')
    expect(result.charts.map((chart) => chart.kind)).toEqual(['bar', 'scatter'])
    expect(result.charts[0].series[0].x).toEqual([9, 28, 46])
    expect(result.charts[0].series[0].y).toEqual(['P1 Agostini', 'P2 Carruthers', 'P3 Pasolini'])
    expect(result.charts[1].series.map((series) => [series.x, series.y])).toEqual([[[9], [1]], [[28], [2]], [[46], [3]]])
    expect(result.charts.every((chart) => !chart.note.includes('verification') && !chart.xTitle?.includes('verification'))).toBe(true)
    expect(result.charts.every((chart) => !chart.id.includes('gap') && chart.id !== 'margins')).toBe(true)
    expect(seasonCharts({ ...data, points_warning: null }).charts.every((chart) =>
      !chart.note.includes('verification'))).toBe(true)
    expect(data).toEqual(before)
  })

  it('labels independently corrected scores without deriving margins', () => {
    const standings = [standing('Agostini', 90, 1, { gap: null }), standing('Carruthers', 58, 2, { gap: null }),
      standing('Pasolini', 46, 3, { gap: null })]
    const result = seasonCharts(championship(standings, {
      season: 1970, category: '350cc', standings, official_points_inconsistent: true,
      points_correction: { note: 'Two corrections', source_url: 'https://example.com', corroborating_url: 'https://example.org' },
    }))
    expect(result.layout).toBe('source-verification')
    expect(result.charts[0].series[0].x).toEqual([90, 58, 46])
    expect(result.charts.every((chart) => chart.note.includes('corrections') && !chart.note.includes('unchanged'))).toBe(true)
    expect(result.charts.every((chart) => !chart.id.includes('gap') && chart.id !== 'margins')).toBe(true)
  })

  it('never treats a null gap as a close finish, tie or zero-valued lollipop endpoint', () => {
    const standings = [standing('first', 46, 1, { gap: 0 }), standing('second', 46, 2, { gap: null })]
    for (const kind of ['standings', 'tie-break', 'close-finish'] as const) {
      const result = seasonCharts(championship(standings, { standings, story: { ...championship([]).story, kind } }))
      expect(result.layout).toBe('standings')
      expect(result.charts.map((chart) => chart.kind)).toEqual(['bar', 'scatter'])
      expect(result.charts[1].series.map((series) => series.x)).toEqual([[46], [46]])
    }
    const negative = standings.map((rider) => ({ ...rider, gap: rider.position === 1 ? 0 : -19 }))
    expect(seasonCharts(championship(negative, { standings: negative })).charts.map((chart) => chart.kind)).toEqual(['bar', 'scatter'])
  })

  it('preserves distinct official ranks for tied points, without inventing a timeline', () => {
    const data = championship([
      standing('Agostini', 46, 1, { gap: 0 }), standing('Hailwood', 46, 2, { gap: 0 }),
    ])
    const result = seasonCharts(data)
    expect(result.layout).toBe('tie-break')
    expect(result.charts[0].kind).toBe('comparison')
    expect(result.charts[0].series.map((series) => [series.x, series.y])).toEqual([[[46], [1]], [[46], [2]]])
    expect(result.charts[1].series[0].x).toEqual([0, 0])
    expect(result.charts[1].series[0].y).toEqual(['P1 Agostini', 'P2 Hailwood'])
    expect(result.charts.every((chart) => chart.kind !== 'line')).toBe(true)
    const shared = seasonCharts(championship([standing('one', 46.5, 1), standing('two', 46.5, 1)]))
    expect(shared.charts[0].title).toBe('Same points. Shared rank.')
    expect(shared.charts[0].series.map((row) => [row.x[0], row.y[0]])).toEqual([[46.5, 1], [46.5, 1]])
  })

  it('bridges the actual 102-point deficit to the 43-point lead, even if Marc is not first in the table', () => {
    const low = { session_id: 'low', event_id: 'ita', event: 'ITA', type: 'RAC', label: 'ITA / Race', date: null, points: 100, margin: -102 }
    const latest = { ...low, session_id: 'latest', event: 'POR', label: 'POR / Race', points: 439, margin: 43 }
    const data = championship([standing('other', 500, 1), standing(MARC_ID, 439, 2)], {
      season: 2026,
      story: { ...championship([]).story, kind: 'comeback' },
      comeback: { rider_id: MARC_ID, history: [low, latest], low, max_deficit: 102,
        current_margin: 43, recovered: 145, verified_102: true },
    })
    const charts = seasonCharts(data).charts
    expect(charts[0].series[0].id).toBe(MARC_ID)
    expect(charts[0].series[0].y).toEqual([-102, 43])
    expect(charts[1].series[0].base).toEqual([0, -102, 0])
    expect(charts[1].series[0].y).toEqual([-102, 145, 43])
    const html = renderToStaticMarkup(createElement(ChampionshipContent, { data, category: 'premier', theme: 'light' }))
    const hero = html.split('data-season-chart="gap"')[1].split('class="timeline-milestones"')[0]
    expect(hero).not.toContain('Open exact session classification')
    expect(hero).not.toContain('view=results')
    expect(hero).toContain('keyboard and table alternative')
    expect(html.indexOf('data-season-chart="recovery-bridge"')).toBeLessThan(html.indexOf('class="standings-table"'))
    expect(html).toContain('championship standings')
    const single = seasonCharts({ ...data, comeback: { ...data.comeback!, history: [low] } }).charts
    expect(single[1].kind).toBe('bridge')
    expect(single[1].series[0].y).toEqual([-102, 0, -102])
    expect(single[1].series[0].colors?.at(-1)).toBe('--cp-danger')
  })

  it('shows the points-versus-wins trade-off and partitions podiums without double-counting wins', () => {
    const data = championship([
      standing('Martin', 508, 1, { wins: 3, podiums: 16 }),
      standing('Bagnaia', 498, 2, { wins: 11, podiums: 16 }),
    ])
    const result = seasonCharts(data)
    expect(result.layout).toBe('consistency')
    expect(result.charts[0].series.map((series) => [series.x[0], series.y[0]])).toEqual([[3, 508], [11, 498]])
    expect(result.charts[1].series.map((series) => series.y)).toEqual([[3, 11], [13, 5]])
  })

  it('uses recorded victories, not scheduled GPs, as the win-share denominator and separates equal surnames', () => {
    const data = championship([
      standing('Marc Marquez', 545, 1, { wins: 11 }), standing('Alex Marquez', 467, 2, { wins: 3 }),
    ], { gp_results: 22 })
    const charts = seasonCharts(data).charts
    expect(charts[0].series[0].y).toEqual(['P1 Marquez', 'P2 Marquez'])
    expect(charts[1].series[0].y).toEqual([11, 3])
    expect(charts[1].note).toContain('14 imported GP wins')
  })

  it('retains decimal historical scores and includes the entire field in classified-point shares', () => {
    const data = championship([
      standing('Lawson', 228, 1), standing('Rainey', 210.5, 2), standing('third', 180, 3), standing('fourth', 77.5, 4),
    ])
    const charts = seasonCharts(data).charts
    expect(charts[0].series[0].x).toEqual([228, 210.5, 180, 77.5])
    expect(charts[1].series[0].y).toEqual([228, 210.5, 180, 77.5])
    expect(charts[1].note).toContain('not share of all points awarded')
  })

  it('uses actual record coverage, including known zeros, when no title standings are available', () => {
    const data = championship([], { coverage: {
      sessions: 8, classified_sessions: 3, classification_rows: 42, lap_rows: 0,
    } })
    const result = seasonCharts(data)
    expect(result.charts[0].series[0].y).toEqual([42, 0])
    expect(result.charts[1].series[0].y).toEqual([3, 5])
    expect(result.charts.every((chart) => chart.series[0].showValues)).toBe(true)
    for (const language of ['es', 'it'] as const) {
      const translated = seasonCharts(data, localizer(language))
      expect(translated.charts[0].series[0].y).toEqual([42, 0])
      expect(translated.charts[0].series[0].x).not.toEqual(['Classification rows', 'Lap records'])
      expect(translated.charts[1].series[0].y).toEqual([3, 5])
    }
    expect(() => seasonCharts(championship([]))).toThrow('coverage evidence is missing')
  })

  it('shows decisive session points rather than treating cumulative totals as race points', () => {
    const rounds = ['one', 'two', 'three'].map((id) => ({ session_id: id, event_id: id, event: id, label: id, type: 'RAC', date: null }))
    const data = championship([
      standing('winner', 60, 1, { series: [20, 35, 60] }), standing('rival', 58, 2, { series: [25, 40, 58] }),
    ], { standings_source: 'computed', rounds, story: { ...championship([]).story, kind: 'late-surge' } })
    expect(seasonCharts(data).charts[1].series.map((series) => series.y)).toEqual([[20, 15, 25], [25, 15, 18]])
  })

  it('keeps single-rider and zero-score official evidence chartable without a fabricated percentage', () => {
    const result = seasonCharts(championship([standing('only', 0, 1, { gap: 0 })]))
    expect(result.charts[0].series[0].x).toEqual([0])
    expect(result.charts[1].series[0].y).toEqual(['P1 only'])
    expect(result.charts.every((chart) => chart.kind !== 'doughnut')).toBe(true)
  })
  it('directly labels the historical official leading pair and field gaps without reordering scores', () => {
    const data = championship([standing('Angel Nieto', 76, 1), standing('Aalt Toersen', 75, 2),
      standing('third', 65.5, 3)], { season: 1969, category: '50cc' })
    const before = structuredClone(data)
    const charts = seasonCharts(data).charts
    expect(charts[0].kind).toBe('comparison')
    expect(charts[0].series.map((row) => [row.name, row.x[0], row.y[0]])).toEqual([
      ['Angel Nieto', 76, 1], ['Aalt Toersen', 75, 2],
    ])
    expect(charts[1].series).toHaveLength(1)
    expect(charts[1].series[0].y).toEqual(['P1 Angel Nieto', 'P2 Aalt Toersen', 'P3 third'])
    expect(charts[1].series[0].x).toEqual([0, 1, 10.5])
    expect(charts[1].series[0].showValues).toBe(true)
    const html = renderToStaticMarkup(createElement(ChampionshipContent, { data, category: '50cc', theme: 'dark' }))
    expect(html).toContain('class="score-comparison"')
    expect(html).toContain('rider=Angel+Nieto">Angel Nieto</a></h3><strong>76</strong>')
    expect(data).toEqual(before)
    const modern = seasonCharts({ ...data, season: 2015 }).charts
    expect(modern[0].kind).toBe('scatter')
    expect(modern[1].kind).toBe('lollipop')
    expect(modern[1].series[1].x).toEqual([0, 1])
    const singular = renderToStaticMarkup(createElement(ChampionshipContent, {
      data: championship([standing('leader', 2, 1), standing('runner-up', 1, 2)]),
      category: '50cc', theme: 'dark',
    }))
    expect(singular).toContain('<strong>1</strong><span>point</span>')
  })
})

const evidencePath = process.env.SEASON_CHART_EVIDENCE
if (evidencePath) {
  const evidence: Championship[] = JSON.parse(readFileSync(evidencePath, 'utf8'))
  describe('every available SQL-backed season/category', () => {
    for (const data of evidence) it(`${data.season} / ${data.category}`, () => {
      const { charts } = seasonCharts(data)
      expect(charts).toHaveLength(2)
      for (const chart of charts) {
        expect(chart.series.length).toBeGreaterThan(0)
        for (const series of chart.series) {
          expect(series.x.length).toBeGreaterThan(0)
          expect(series.y).toHaveLength(series.x.length)
          expect(series.y.every((value) => value == null || typeof value === 'string' || Number.isFinite(value))).toBe(true)
          if (series.type === 'pie') {
            expect(series.y.every((value) => typeof value === 'number' && value >= 0)).toBe(true)
            expect(series.y.reduce<number>((total, value) => total + Number(value), 0)).toBeGreaterThan(0)
          }
        }
      }
      if (data.standings_source === 'official' && !data.comeback?.verified_102) {
        expect(charts.filter((chart) => chart.id !== 'contender-points').some((chart) => chart.kind === 'line')).toBe(false)
      }
      const markup = renderToStaticMarkup(createElement(ChampionshipContent, { data, category: data.category, theme: 'light' }))
      expect(markup.match(/data-season-chart=/g)).toHaveLength(leadingPairChart(data) ? 3 : 2)
    })
  })
}
