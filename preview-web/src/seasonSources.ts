import type { Championship } from './types'
import type { SeasonChart } from './seasonCharts'
import type { PointDetail } from './drillDown'
import { sessionPoint } from './drillDown'
import type { SourceScope } from './sourceRecords'
import { localizer, selectedLanguage } from './i18n'

export function seasonSourceDetails(chart: SeasonChart, data: Championship, params: URLSearchParams,
  open: (scope: SourceScope) => void): (PointDetail | null)[][] {
  const { t } = localizer(selectedLanguage(params))
  const history = data.comeback?.verified_102 ? data.comeback.history : data.rounds
  return chart.series.map((series, seriesIndex) => series.y.map((value, pointIndex) => {
    if (chart.id === 'decisive-sessions') {
      const round = data.rounds.slice(-3)[pointIndex]
      return round ? sessionPoint(round, series.id, data.season, data.category, params,
        typeof value === 'number' ? value : 0, 'session') : null
    }
    let metric = 'standings'
    let riders: string[] | undefined
    let through: string | undefined
    let expected: number | undefined
    if (chart.id === 'record-coverage') {
      metric = pointIndex === 0 ? 'coverage_classifications' : 'coverage_laps'
      expected = typeof value === 'number' ? value : undefined
    } else if (chart.id === 'session-coverage') {
      metric = pointIndex === 0 ? 'coverage_with' : 'coverage_without'
      expected = typeof value === 'number' ? value : undefined
    } else if (chart.id === 'contender-points' || chart.id === 'leading-pair-margin') {
      metric = 'cumulative'
      through = (chart.id === 'contender-points' ? data.contender_points : data.leading_pair)?.history[pointIndex]?.session_id
      if (!through) return null
      riders = chart.id === 'contender-points' ? [series.id] : data.standings.slice(0, 2).map(rider => rider.rider_id)
    } else if (chart.id === 'gap' || chart.id === 'recovery-bridge') {
      metric = 'legacy_curve'
      if (chart.id === 'gap') through = history[pointIndex]?.session_id
      else {
        const points = data.comeback?.verified_102 ? data.comeback.history
          : data.rounds.map((round, index) => {
            const rivals = data.standings.slice(1).map(rider => rider.series[index])
            return { ...round, margin: data.standings[0].series[index] - (rivals.length ? Math.max(...rivals) : 0) }
          })
        const low = points.reduce<(typeof points)[number] | undefined>((best, point) =>
          !best || point.margin < best.margin ? point : best, undefined)
        through = pointIndex === 0 ? low?.session_id : points.at(-1)?.session_id
      }
      if (!through) return null
      // The strongest rival can change; every classified rider is an input to the margin.
    } else if (chart.id === 'victories') {
      metric = 'gp_wins'
      riders = [data.standings.filter(rider => rider.wins != null && rider.wins > 0)
        .sort((a, b) => b.wins! - a.wins!).slice(0, 8)[pointIndex].rider_id]
      expected = typeof series.x[pointIndex] === 'number' ? series.x[pointIndex] : undefined
    } else if (chart.id === 'wins-share') {
      metric = 'gp_wins'
      riders = pointIndex === 0 ? [data.standings[0].rider_id]
        : data.standings.slice(1).filter(rider => rider.wins != null).map(rider => rider.rider_id)
      expected = typeof value === 'number' ? value : undefined
    } else if (chart.id === 'podium-recipe') {
      metric = seriesIndex === 0 ? 'gp_wins' : 'gp_other_podiums'
      riders = [data.standings[pointIndex].rider_id]
      expected = typeof value === 'number' ? value : undefined
    } else if (chart.id === 'wins-versus-points') {
      metric = 'standings_and_wins'
      riders = [series.id]
    } else if (chart.id === 'points-share') {
      const topCount = Math.min(3, data.standings.length)
      riders = pointIndex < topCount ? [data.standings[pointIndex].rider_id] : data.standings.slice(topCount).map(rider => rider.rider_id)
    } else if (['points', 'supplied-scores'].includes(chart.id)) {
      riders = [data.standings[pointIndex].rider_id]
    } else if (chart.id === 'margins') {
      const eligible = data.standings.filter(rider => rider.gap != null && Number.isFinite(rider.gap)).slice(0, 8)
      riders = [data.standings[0].rider_id, chart.kind === 'bar' ? eligible[pointIndex].rider_id : series.id]
    } else {
      riders = [series.id]
    }
    const query = new URLSearchParams({ metric, season: String(data.season), category: data.category })
    if (riders) query.set('riders', [...new Set(riders)].join(','))
    if (through) query.set('through', through)
    const description = metric === 'cumulative'
      ? 'All preceding finished RAC/SPR score inputs through this exact GP. Missing scores stop the cumulative value; zero and negative scores are retained.'
      : metric === 'legacy_curve'
        ? 'Every classified rider is retained through this exact session, including changing rivals. Original curve missing-score-as-zero semantics are disclosed; this margin or recovery is not one race score.'
        : metric.startsWith('coverage')
          ? 'Exact stored rows or sessions counted by this coverage marker; missing classifications are not race finishes.'
          : 'This endpoint or share uses the displayed standings or imported scoring-GP cohort, not one race. Raw source rows are disclosed before exact-session actions.'
    const scope: SourceScope = { title: 'Chart source records', description, category: data.category, season: data.season,
      path: `/api/championship/source-evidence?${query}`, ...(expected == null ? {} : { expected }) }
    return { title: `${chart.title} · ${series.name}`,
      description: chart.description, links: [],
      action: { label: t('Explore contributing records'), run: () => open(scope) } }
  }))
}
