import { confirmedFinal, MARC_ID, riderStyle } from './data'
import type { ChartSeries } from './PlotChart'
import type { Championship, Standing } from './types'
import { localizer, type Localizer } from './i18n'

export interface SeasonChart {
  id: string
  title: string
  description: string
  note: string
  kind: 'line' | 'bar' | 'bridge' | 'scatter' | 'doughnut' | 'lollipop' | 'stacked' | 'comparison'
  series: ChartSeries[]
  yTitle: string
  xTitle?: string
  valueUnit?: string
  baseline?: boolean
  rank?: boolean
  stacked?: boolean
  showLegend?: boolean
  gpTicks?: boolean
}

export function leadingPairChart(data: Championship, i18n: Localizer = localizer('en')): SeasonChart | null {
  const { t, number } = i18n
  const [leader, runnerUp] = data.standings
  const evidence = data.leading_pair
  if (!leader || !runnerUp || !evidence?.history.length ||
      evidence.rider_ids[0] !== leader.rider_id || evidence.rider_ids[1] !== runnerUp.rider_id ||
      evidence.history.some((point) => point.margin == null || !Number.isFinite(point.margin))) return null
  const last = evidence.history.at(-1)!
  const comparison = last.leader_points != null && last.runner_up_points != null
    ? t('After {event}: {leader} {leaderPoints}, {runnerUp} {runnerUpPoints}; margin {margin} points. ', {
      event: last.event, leader: leader.rider, leaderPoints: number(last.leader_points),
      runnerUp: runnerUp.rider, runnerUpPoints: number(last.runner_up_points), margin: number(last.margin),
    }) +
      (last.leader_points === leader.points && last.runner_up_points === runnerUp.points
        ? t('Both cumulative totals match the displayed standings.')
        : t('Displayed standings: {leaderPoints} and {runnerUpPoints}; margin {margin} points. Race scores and standings differ; adjustments outside the race archive are not inferred.', {
          leaderPoints: number(leader.points), runnerUpPoints: number(runnerUp.points), margin: number(leader.points - runnerUp.points),
        }))
    : t('Cumulative totals stop where a session score is absent; later totals and margins are not reconstructed.')
  return {
    id: 'leading-pair-margin', title: t('The margin, Grand Prix by Grand Prix'),
    description: t('{leader} minus {runnerUp}, the first two riders in the displayed standings. Positive means {leader} ahead; negative means {runnerUp} ahead; zero means level on points.', { leader: leader.rider, runnerUp: runnerUp.rider }),
    note: t('Cumulative classification points after each GP, including preceding Sprints and race parts. {sessions} finished race/Sprint sessions; {missing} missing pair scores. Missing scores are not zero. This covers stored finished sessions, not a reconstructed calendar. {comparison}', {
      sessions: number(evidence.session_count), missing: number(evidence.missing_scores.length), comparison,
    }),
    kind: 'line', xTitle: t('Grand Prix'), yTitle: t('Points margin'), baseline: true, showLegend: true,
    series: [{
      id: leader.rider_id, name: t('{leader} minus {runnerUp}', { leader: leader.rider, runnerUp: runnerUp.rider }),
      x: evidence.history.map((point, index) => `${index + 1} / ${point.event}`),
      y: evidence.history.map((point) => point.margin),
      text: evidence.history.map((point) => point.label),
      // Explicit alignment avoids Plotly rewriting a signed format into an invalid trim prefix.
      hovertemplate: t('%{text}<br>%{y:0=+,.3~f} points margin<extra>%{fullData.name}</extra>'),
    }],
  }
}

function label(rider: Standing) {
  return `P${rider.position} ${rider.rider.split(' ').at(-1)}`
}

function pointsBars(data: Championship, i18n: Localizer): SeasonChart {
  const { t } = i18n
  const riders = data.standings.slice(0, 10)
  return {
    id: 'points', title: t("The points that set them apart"),
    description: t("The leading ten, in the preserved championship order."),
    note: data.standings_source === 'official'
      ? confirmedFinal(data.lifecycle) ? t('Official final points; period counting rules and decimal totals are preserved.')
        : t('Official snapshot points; period counting rules and decimal totals are preserved.')
      : t("Imported championship totals; unrecorded results or adjustments are not included."),
    kind: 'bar', xTitle: t("Championship points"), yTitle: '',
    series: [{
      id: riders[0].rider_id, name: t("Championship points"), type: 'bar', orientation: 'h',
      x: riders.map((rider) => rider.points), y: riders.map(label),
      text: riders.map((rider) => rider.rider), colors: riders.map((rider) => riderStyle(rider.rider_id).token),
      hovertemplate: t("%{text}<br>%{x:,.3~f} points<extra></extra>"),
    }],
  }
}

function margins(data: Championship, i18n: Localizer): SeasonChart {
  const { t } = i18n
  const progression = contenderPointsChart(data, i18n)
  if (progression) return progression
  const riders = data.standings.filter((rider): rider is Standing & { gap: number } =>
    rider.gap != null && Number.isFinite(rider.gap)).slice(0, 8)
  if (data.standings_source !== 'official' || data.season >= 1990 || data.rounds.length > 0) {
    return {
      id: 'margins', title: t("How close was the field?"),
      description: t("Each gap is measured against the rider ranked first, not against the next rider."),
      note: t("Equal points remain equal. Gaps never replace the official ranks or imply a race-by-race history."),
      kind: 'lollipop', xTitle: t("Points behind the top-ranked rider"), yTitle: t("Championship rank"), rank: true,
      series: riders.map((rider) => ({
        id: rider.rider_id, name: rider.rider, x: [0, rider.gap], y: [rider.position, rider.position],
        hovertemplate: t("%{x:,.3~f} points behind<extra>%{fullData.name}</extra>"),
      })),
    }
  }
  return {
    id: 'margins', title: t("How close was the field?"),
    description: t("Each gap is measured against the rider ranked first, not against the next rider."),
    note: t("Equal points remain equal. Gaps never replace the official ranks or imply a race-by-race history."),
    kind: 'bar', xTitle: t("Gap to first (points)"), yTitle: '',
    series: [{ id: riders[0].rider_id, name: t("Gap to first"), type: 'bar', orientation: 'h', showValues: true,
      x: riders.map((rider) => rider.gap), y: riders.map((rider) => `P${rider.position} ${rider.rider}`),
      text: riders.map((rider) => rider.rider), colors: riders.map((rider) => riderStyle(rider.rider_id).token),
      hovertemplate: t("%{y}<br>%{x:,.3~f} points behind<extra></extra>"),
    }],
  }
}

function contenderPointsChart(data: Championship, i18n: Localizer): SeasonChart | null {
  const { t, number } = i18n
  const evidence = data.contender_points
  const riders = data.standings.slice(0, 8)
  if (!evidence?.history.length || evidence.rider_ids.length !== riders.length ||
      riders.some((rider, index) => rider.rider_id !== evidence.rider_ids[index])) return null
  const latest = evidence.history.at(-1)!
  const differences = riders.filter((rider) => latest.points[rider.rider_id] != null &&
    latest.points[rider.rider_id] !== rider.points)
  const unavailable = riders.filter((rider) => latest.points[rider.rider_id] == null)
  const symbols = ['circle', 'square', 'diamond', 'triangle-up', 'triangle-down', 'cross', 'x', 'star'] as const
  const comparison = differences.length
    ? t('Ending totals differ from displayed standings: {differences}. Adjustments outside the race archive are not inferred.', {
      differences: differences.map(rider => t('{rider}: {racePoints} race points / {standingsPoints} standings points', {
        rider: rider.rider, racePoints: number(latest.points[rider.rider_id]), standingsPoints: number(rider.points),
      })).join('; '),
    })
    : unavailable.length === riders.length ? t('No ending cumulative totals are available because session scores are missing.')
      : unavailable.length ? t('{count} available ending totals match the displayed standings.', { count: number(riders.length - unavailable.length) })
      : t('All ending totals match the displayed standings.')
  return {
    id: 'contender-points', title: t('The contenders, Grand Prix by Grand Prix'),
    description: t('Cumulative championship points for the top {count} in the displayed standings, from the first GP to the last.', { count: number(riders.length) }),
    note: t('Each point follows the last race part of a GP, including preceding Sprint scores. {sessions} finished race/Sprint sessions; {missing} missing contender scores. Missing scores are not zero: affected curves stop rather than reconstruct later totals. This covers stored finished sessions, not a reconstructed calendar. {comparison}', {
      sessions: number(evidence.session_count), missing: number(evidence.missing_scores.length), comparison,
    }),
    kind: 'line', xTitle: t('Grand Prix'), yTitle: t('Cumulative championship points'), gpTicks: true,
    series: riders.map((rider, index) => ({
      id: rider.rider_id, name: rider.rider,
      markerSymbol: symbols[index],
      x: evidence.history.map((point, index) => `${index + 1} / ${point.event}`),
      y: evidence.history.map((point) => point.points[rider.rider_id] ?? null),
      text: evidence.history.map((point) => point.label),
      hovertemplate: t('%{text}<br>%{y:,.3~f} cumulative points<extra>%{fullData.name}</extra>'),
    })),
  }
}

function suppliedScores(data: Championship, i18n: Localizer): [SeasonChart, SeasonChart] {
  const { t } = i18n
  const official = data.standings_source === 'official'
  const riders = data.standings.slice(0, 10)
  const corrected = Boolean(data.points_correction)
  const note = corrected
    ? t("Official ranks with two independently sourced point corrections; other totals retain their source scores.")
    : t("Source ranks and supplied scores are shown unchanged.")
  const pointsLabel = corrected ? t("Reported points") : t("Supplied points")
  const bars = pointsBars(data, i18n)
  return [{
    ...bars, id: 'supplied-scores', title: corrected ? t("Reported scores, in official order") : t("Supplied scores, in source order"),
    description: corrected ? t("The leading ten by official rank, including two independent corrections.") : t("The leading ten by source rank, not sorted or corrected by supplied score."),
    note, xTitle: pointsLabel,
    series: bars.series.map((series) => ({
      ...series, name: pointsLabel,
      hovertemplate: `%{text}<br>%{x:,.3~f} ${pointsLabel.toLowerCase()}<extra></extra>`,
    })),
  }, {
    id: 'rank-versus-supplied-score', title: official ? t("Official rank versus reported score") : t("Imported rank versus supplied score"),
    description: corrected ? t("Official ranks paired with reported totals, including two independent corrections.") : t("Each source rank paired with its unchanged supplied point total."),
    note, kind: 'scatter', xTitle: pointsLabel, yTitle: official ? t("Official rank") : t("Imported rank"), rank: true,
    series: riders.map((rider) => ({
      id: rider.rider_id, name: rider.rider, type: 'scatter', x: [rider.points], y: [rider.position],
      hovertemplate: t('%{x:,.3~f} {points}<br>Source rank %{y}<extra>%{fullData.name}</extra>', { points: pointsLabel.toLowerCase() }),
    })),
  }]
}

export function seasonCharts(data: Championship, i18n: Localizer = localizer('en')): { layout: string; charts: [SeasonChart, SeasonChart] } {
  const { t, number } = i18n
  if (!data.standings.length) {
    if (!data.coverage) throw new Error('Championship coverage evidence is missing.')
    const coverage = data.coverage
    return {
      layout: 'coverage',
      charts: [{
        id: 'record-coverage', title: t("The season at a glance"),
        description: t("Available records are evidence, not a reconstructed championship."),
        note: t("These are actual counts for finished sessions in this season/category. Zero means no rows are stored."),
        kind: 'bar', yTitle: t("Stored rows"), valueUnit: 'rows',
        series: [{ id: 'records', name: t("Stored rows"), type: 'bar', showValues: true,
          x: [t('Classification rows'), t('Lap records')], y: [coverage.classification_rows, coverage.lap_rows] }],
      }, {
        id: 'session-coverage', title: t("Where the classifications are missing"),
        description: t("Finished imported sessions, with and without classification rows."),
        note: t("The archive can be incomplete. A missing classification is not a zero-point finish."),
        kind: 'bar', yTitle: t("Imported sessions"), valueUnit: 'sessions',
        series: [{ id: 'sessions', name: t("Finished sessions"), type: 'bar', showValues: true,
          x: [t("With classification"), t("Without classification")],
          y: [coverage.classified_sessions, coverage.sessions - coverage.classified_sessions] }],
      }],
    }
  }
  const [leader, second] = data.standings
  const official = data.standings_source === 'official'
  const flagged = official && (data.official_points_inconsistent || Boolean(data.points_warning))
  const gapsAvailable = data.standings.every((rider) => rider.gap != null && Number.isFinite(rider.gap) && rider.gap >= 0)
  if (flagged || !gapsAvailable) {
    return { layout: flagged ? 'source-verification' : 'standings', charts: suppliedScores(data, i18n) }
  }
  const kind = data.story.kind
  const featured = kind === 'comeback' && data.comeback?.rider_id === MARC_ID && data.comeback.verified_102
  if (!featured && data.leading_pair?.history.some((point) => point.margin == null || !Number.isFinite(point.margin))) {
    const progression = contenderPointsChart(data, i18n)
    if (progression) return { layout: 'standings', charts: [pointsBars(data, i18n), progression] }
  }
  const history = featured ? data.comeback!.history : (!official && leader.series.length === data.rounds.length
    ? data.rounds.map((round, index) => {
      const rivals = data.standings.slice(1).map((rider) => rider.series[index])
      return { ...round, points: leader.series[index], margin: leader.series[index] - (rivals.length ? Math.max(...rivals) : 0) }
    }) : [])

  if ((kind === 'comeback' && history.length > 0) || (kind === 'late-surge' && history.length > 1)) {
    const low = history.reduce((best, point) => point.margin < best.margin ? point : best)
    const latest = history.at(-1)!
    const subjectId = featured ? MARC_ID : leader.rider_id
    const subjectName = featured ? data.standings.find((rider) => rider.rider_id === MARC_ID)?.rider ?? 'Marc Marquez' : leader.rider
    const curve: SeasonChart = {
      id: 'gap', title: featured ? t("The comeback curve") : t("The lead changed hands"),
      description: t("Points relative to the strongest imported rival after each scoring session."),
      note: t("This is an imported race-points curve, independent of any official standings snapshot."),
      kind: 'line', yTitle: t("Points vs strongest rival"), baseline: true,
      series: [{ id: subjectId, name: subjectName, x: history.map((point) => point.label), y: history.map((point) => point.margin) }],
    }
    if (kind === 'late-surge' && second && !official && second.series.length === data.rounds.length) {
      const start = Math.max(0, data.rounds.length - 3)
      return { layout: 'late-surge', charts: [curve, {
        id: 'decisive-sessions', title: t("The sessions that swung the lead"),
        description: t("Points added by the leading pair in the last three sessions."),
        note: t("Actual changes in imported cumulative points; these are not inferred from official final totals."),
        kind: 'bar', yTitle: t("Imported session points"),
        series: [leader, second].map((rider) => ({
          id: rider.rider_id, name: rider.rider, type: 'bar',
          x: data.rounds.slice(start).map((round) => round.label),
          y: rider.series.slice(start).map((value, index) => value - (rider.series[start + index - 1] ?? 0)),
        })),
      }] }
    }
    return { layout: 'comeback', charts: [curve, {
      id: 'recovery-bridge', title: t("From the low to the latest gap"),
      description: t("The floating middle bar bridges the lowest margin and the latest margin."),
      note: t('{points} points of net gap improvement. This is not points earned or a forecast.', { points: number(latest.margin - low.margin) }),
      kind: 'bridge', yTitle: t("Points vs strongest rival"), baseline: true,
      series: [{ id: subjectId, name: t("Championship gap"), type: 'bar',
        x: [t('Low / {event}', { event: low.event }), t("Gap recovered"), t('Latest / {event}', { event: latest.event })],
        y: [low.margin, latest.margin - low.margin, latest.margin],
        base: [0, low.margin, 0], colors: ['--cp-danger', '--cp-accent', latest.margin >= 0 ? '--cp-success' : '--cp-danger'] }],
    }] }
  }

  const winRiders = data.standings.filter((rider) => rider.wins != null)
  const totalWins = winRiders.reduce((sum, rider) => sum + rider.wins!, 0)
  const consistency = kind === 'consistency' || (second?.wins != null && leader.wins != null && second.wins > leader.wins)
  if (consistency && leader.wins != null && leader.podiums != null && second?.wins != null && second.podiums != null) {
    const pair = [leader, second]
    return { layout: 'consistency', charts: [{
      id: 'wins-versus-points', title: t("Winning races is not the same as winning points"),
      description: t("The leading riders placed by their GP wins and championship points."),
      note: t("Win counts come from imported scoring GP classifications and may be incomplete. Points keep their original standings source."),
      kind: 'scatter', xTitle: t("Imported GP wins"), yTitle: t("Championship points"),
      series: winRiders.slice(0, 10).map((rider) => ({
        id: rider.rider_id, name: rider.rider, type: 'scatter', x: [rider.wins!], y: [rider.points],
        hovertemplate: t("%{x} imported GP wins<br>%{y:,.3~f} championship points<extra>%{fullData.name}</extra>"),
      })),
    }, {
      id: 'podium-recipe', title: t("Two different routes to the podium"),
      description: t("Wins and other podium finishes for the top two in the standings."),
      note: t("Only imported scoring GP finishes are counted. Sprint podiums and unknown historical finishes are not added."),
      kind: 'stacked', yTitle: t("Imported GP podiums"), valueUnit: 'podiums', stacked: true,
      series: [{
        id: leader.rider_id, name: t("Wins"), type: 'bar', x: pair.map((rider) => rider.rider), y: pair.map((rider) => rider.wins!),
      }, {
        id: second.rider_id, name: t("Other podiums"), type: 'bar', x: pair.map((rider) => rider.rider),
        y: pair.map((rider) => rider.podiums! - rider.wins!),
      }],
    }] }
  }
  if (totalWins > 0 && leader.wins != null && (kind === 'dominance' || leader.wins >= totalWins / 2)) {
    const winners = winRiders.filter((rider) => rider.wins! > 0).sort((a, b) => b.wins! - a.wins!).slice(0, 8)
    return { layout: 'dominance', charts: [{
      id: 'victories', title: t("Who took the victories?"),
      description: t("The riders with the most GP victories, rather than championship rank."),
      note: t("Imported scoring GP classifications only; the count is not a guarantee of full-season coverage."),
      kind: 'bar', xTitle: t("Imported GP wins"), yTitle: '', valueUnit: 'wins',
      series: [{ id: leader.rider_id, name: t("Imported GP wins"), type: 'bar', orientation: 'h',
        x: winners.map((rider) => rider.wins!), y: winners.map(label),
        text: winners.map((rider) => rider.rider), colors: winners.map((rider) => riderStyle(rider.rider_id).token),
        hovertemplate: t("%{text}<br>%{x} imported GP wins<extra></extra>") }],
    }, {
      id: 'wins-share', title: t("One rider against the rest"),
      description: t("The share of victories belonging to the top-ranked rider."),
      note: t('{count} imported GP wins form this denominator, not the number of scheduled weekends or official title points.', { count: number(totalWins) }),
      kind: 'doughnut', yTitle: '', valueUnit: 'wins',
      series: [{ id: leader.rider_id, name: t("Wins"), type: 'pie',
        x: [leader.rider, t("All other riders")], y: [leader.wins, totalWins - leader.wins],
        colors: ['--cp-accent', '--cp-text-muted'] }],
    }] }
  }
  if (second && second.gap != null && (kind === 'tie-break' || kind === 'close-finish' || second.gap <= 10)) {
    const historical = official && data.season < 1990 && data.rounds.length === 0
    return { layout: kind === 'tie-break' || second.gap === 0 ? 'tie-break' : 'close-finish', charts: [{
      id: 'leading-pair', title: second.gap === 0
        ? leader.position === second.position ? t("Same points. Shared rank.") : t("Same points. Different ranks.")
        : t("The separation at the top"),
      description: official ? t("The official leading pair, with their ranks left intact.") : t("The leading pair in the imported standings."),
      note: official ? t("These are official positions, not a tie-break recalculated from the incomplete race archive.") : t("Imported totals; the comparison does not certify final championship positions."),
      kind: historical ? 'comparison' : 'scatter', xTitle: t("Championship points"), yTitle: t("Championship rank"), rank: true,
      series: [leader, second].map((rider) => ({
        id: rider.rider_id, name: rider.rider, type: 'scatter', x: [rider.points], y: [rider.position],
        hovertemplate: t("%{x:,.3~f} points<br>Rank %{y}<extra>%{fullData.name}</extra>"),
      })),
    }, margins(data, i18n)] }
  }
  const progression = contenderPointsChart(data, i18n)
  if (progression) return { layout: 'standings', charts: [pointsBars(data, i18n), progression] }
  const totalPoints = data.standings.reduce((sum, rider) => sum + rider.points, 0)
  if (totalPoints > 0 && data.standings.every((rider) => rider.points >= 0)) {
    const top = data.standings.slice(0, 3)
    const others = totalPoints - top.reduce((sum, rider) => sum + rider.points, 0)
    return { layout: 'standings', charts: [pointsBars(data, i18n), {
      id: 'points-share', title: t("The weight of the leading scores"),
      description: t("The top three compared with the rest of the classified field."),
      note: t("Share of points in this standings table, not share of all points awarded in races. Historical dropped-score rules are preserved."),
      kind: 'doughnut', yTitle: '',
      series: [{ id: leader.rider_id, name: t("Classified points"), type: 'pie',
        x: [...top.map(label), t("Rest of field")], y: [...top.map((rider) => rider.points), others],
        colors: [...top.map((rider) => riderStyle(rider.rider_id).token), '--cp-text-soft'] }],
    }] }
  }
  return { layout: 'standings', charts: [pointsBars(data, i18n), margins(data, i18n)] }
}
