import { useEffect, useState } from 'react'
import { profilePath, reportQueryError, selectedCategory } from './selection'
import type { Category } from './selection'
import type { ContenderPointsPoint, LeadingPairPoint, Round, Standing } from './types'
import { localizer, selectedLanguage } from './i18n'

export type EvidenceMetric = 'gp_wins' | 'gp_podiums' | 'gp_other_podiums' | 'gp_appearances' | 'sprint_wins' | 'sprint_appearances'

export interface EvidenceScope {
  metric: EvidenceMetric
  season?: number
  category?: Category
  circuit?: string
  expected: number
}

export interface PointDetail {
  title: string
  description: string
  links: { label: string; href: string }[]
  evidence?: EvidenceScope
  action?: { label: string; run: () => void }
}

export type TimingMetric = 'paddock_timed_laps' | 'paddock_sector_best' | 'paddock_sector_benchmark'
export interface TimingEvidenceScope {
  metric: TimingMetric
  sessionId: string
  category: Category
  selection: string[]
  riders?: string[]
  excludePit: boolean
  excludeSlow: boolean
  sector?: number
  expected: number
}
export type OpenTimingEvidence = (metric: TimingMetric, expected: number, riders?: string[], sector?: number) => void

export interface Q2EvidenceScope {
  metric: 'poles' | 'observed'
  season: number
  category: Category
  expected: number
  observed: number
}

export interface SavedTimingEvidence { scope: TimingEvidenceScope; offset: number }
export interface SavedQ2Evidence { riderId: string; scope: Q2EvidenceScope; offset: number }

function riderList(value: unknown): value is string[] {
  return Array.isArray(value) && value.length <= 100 && value.every((id) => typeof id === 'string' && !!id)
    && new Set(value).size === value.length
}

export function savedTimingEvidence(value: unknown): SavedTimingEvidence | undefined {
  if (!value || typeof value !== 'object' || !('scope' in value) || !value.scope || typeof value.scope !== 'object') return
  const scope = value.scope
  if (!('metric' in scope) || typeof scope.metric !== 'string' || !['paddock_timed_laps', 'paddock_sector_best', 'paddock_sector_benchmark'].includes(scope.metric) ||
      !('sessionId' in scope) || typeof scope.sessionId !== 'string' || !scope.sessionId ||
      !('category' in scope) || typeof scope.category !== 'string' ||
      !('selection' in scope) || !riderList(scope.selection) ||
      !('excludePit' in scope) || typeof scope.excludePit !== 'boolean' ||
      !('excludeSlow' in scope) || typeof scope.excludeSlow !== 'boolean' ||
      !('expected' in scope) || typeof scope.expected !== 'number' || !Number.isSafeInteger(scope.expected) || scope.expected < 0) return
  const category = selectedCategory(scope.category)
  if (!category) return
  const result: TimingEvidenceScope = { metric: scope.metric as TimingMetric, sessionId: scope.sessionId, category,
    selection: scope.selection, excludePit: scope.excludePit, excludeSlow: scope.excludeSlow, expected: scope.expected }
  if ('riders' in scope) {
    if (!riderList(scope.riders) || result.metric === 'paddock_sector_benchmark') return
    result.riders = scope.riders
  }
  if ('sector' in scope) {
    if (typeof scope.sector !== 'number' || !Number.isInteger(scope.sector) || scope.sector < 1 || scope.sector > 4 ||
        result.metric === 'paddock_timed_laps') return
    result.sector = scope.sector
  }
  const offset = 'offset' in value && typeof value.offset === 'number' && Number.isSafeInteger(value.offset) && value.offset >= 0 ? value.offset : 0
  return { scope: result, offset }
}

export function savedQ2Evidence(value: unknown): SavedQ2Evidence | undefined {
  if (!value || typeof value !== 'object' || !('riderId' in value) || typeof value.riderId !== 'string' ||
      !('scope' in value) || !value.scope || typeof value.scope !== 'object') return
  const scope = value.scope
  if (!('metric' in scope) || (scope.metric !== 'poles' && scope.metric !== 'observed') ||
      !('season' in scope) || typeof scope.season !== 'number' || !Number.isInteger(scope.season) || scope.season < 1949 || scope.season > 3000 ||
      !('category' in scope) || typeof scope.category !== 'string' ||
      !('expected' in scope) || typeof scope.expected !== 'number' || !Number.isSafeInteger(scope.expected) || scope.expected < 0 ||
      !('observed' in scope) || typeof scope.observed !== 'number' || !Number.isSafeInteger(scope.observed) || scope.observed < 0) return
  const category = selectedCategory(scope.category)
  if (!category) return
  const offset = 'offset' in value && typeof value.offset === 'number' && Number.isSafeInteger(value.offset) && value.offset >= 0 ? value.offset : 0
  return { riderId: value.riderId, scope: { metric: scope.metric, season: scope.season, category, expected: scope.expected, observed: scope.observed }, offset }
}

export function writeTimingEvidence(scope: TimingEvidenceScope | undefined, offset = 0) {
  window.history.replaceState({ ...window.history.state, paddock: { ...window.history.state?.paddock,
    timingEvidence: scope ? { scope, offset } : undefined,
  } }, '')
}

export function writeQ2Evidence(riderId: string, scope: Q2EvidenceScope | undefined, offset = 0) {
  window.history.replaceState({ ...window.history.state, paddock: { ...window.history.state?.paddock,
    q2Evidence: scope ? { riderId, scope, offset } : undefined,
  } }, '')
}

export function timingEvidencePath(scope: TimingEvidenceScope, offset: number) {
  const query = new URLSearchParams({ metric: scope.metric, category: scope.category,
    exclude_pit: scope.excludePit ? '1' : '0', exclude_slow: scope.excludeSlow ? '1' : '0', limit: '50', offset: String(offset) })
  if (scope.riders != null && scope.metric !== 'paddock_sector_benchmark') query.set('riders', scope.riders.join(','))
  if (scope.sector != null) query.set('sector', String(scope.sector))
  return `/api/sessions/${encodeURIComponent(scope.sessionId)}/timing-evidence?${query}`
}

export function createEvidenceFocus(label: string) {
  let opener: HTMLElement | null = null
  let frame: number | undefined
  const cancel = () => {
    if (frame != null) window.cancelAnimationFrame(frame)
    frame = undefined
  }
  return {
    reveal() {
      cancel()
      opener = document.activeElement instanceof HTMLElement && document.activeElement !== document.body
        ? document.activeElement : null
      frame = window.requestAnimationFrame(() => {
        frame = undefined
        const panel = document.querySelector<HTMLElement>(`section[data-evidence="${label}"]`)
        panel?.scrollIntoView({ block: 'start' })
        panel?.focus({ preventScroll: true })
      })
    },
    restore() {
      cancel()
      const target = opener
      opener = null
      frame = window.requestAnimationFrame(() => {
        frame = undefined
        if (target?.isConnected) target.focus()
      })
    },
    dispose() { cancel(); opener = null },
  }
}

export function useEvidenceFocus(label: string) {
  const [focus] = useState(() => createEvidenceFocus(label))
  useEffect(() => () => focus.dispose(), [focus])
  return focus
}

export interface SavedEvidence {
  riderId: string
  scope: EvidenceScope
  offset: number
}

export interface SavedCircuitHistory {
  circuit: string
  category: Category
  season?: number
  class?: string
  offset: number
}

export function savedCircuitHistory(value: unknown): SavedCircuitHistory | undefined {
  if (!value || typeof value !== 'object' || !('circuit' in value) || typeof value.circuit !== 'string' ||
      !value.circuit.trim() || !('category' in value) || typeof value.category !== 'string' ||
      !('offset' in value) || typeof value.offset !== 'number' || !Number.isSafeInteger(value.offset) || value.offset < 0) return
  const category = selectedCategory(value.category)
  if (!category) return
  const result: SavedCircuitHistory = { circuit: value.circuit, category, offset: value.offset }
  const query = new URLSearchParams({ view: 'circuits', category })
  if ('season' in value) {
    if (typeof value.season !== 'number') return
    result.season = value.season
    query.set('season', String(value.season))
  }
  if ('class' in value) {
    if (typeof value.class !== 'string') return
    result.class = value.class
    query.set('class', value.class)
  }
  return reportQueryError(query) ? undefined : result
}

export function savedEvidence(value: unknown): SavedEvidence | undefined {
  if (!value || typeof value !== 'object' || !('riderId' in value) || typeof value.riderId !== 'string' ||
      !('scope' in value) || !value.scope || typeof value.scope !== 'object') return
  const scope = value.scope
  if (!('metric' in scope) || typeof scope.metric !== 'string' ||
      !['gp_wins', 'gp_podiums', 'gp_other_podiums', 'gp_appearances', 'sprint_wins', 'sprint_appearances'].includes(scope.metric) ||
      !('expected' in scope) || typeof scope.expected !== 'number' || !Number.isFinite(scope.expected) || scope.expected < 0) return
  const metric = scope.metric as EvidenceMetric
  const result: EvidenceScope = { metric, expected: scope.expected }
  if ('season' in scope) {
    if (typeof scope.season !== 'number' || !Number.isInteger(scope.season) || scope.season < 1949 || scope.season > 3000) return
    result.season = scope.season
  }
  if ('category' in scope) {
    if (typeof scope.category !== 'string') return
    const category = selectedCategory(scope.category)
    if (!category) return
    result.category = category
  }
  if ('circuit' in scope) {
    if (typeof scope.circuit !== 'string' || !scope.circuit) return
    result.circuit = scope.circuit
  }
  const offset = 'offset' in value && typeof value.offset === 'number' && Number.isInteger(value.offset) && value.offset >= 0 ? value.offset : 0
  return { riderId: value.riderId, scope: result, offset }
}

export function readEvidence(riderId: string) {
  if (typeof window === 'undefined' || !window.history) return
  const saved = savedEvidence(window.history.state?.paddock?.riderEvidence)
  return saved?.riderId === riderId ? saved : undefined
}

export function writeEvidence(riderId: string, scope: EvidenceScope | undefined, offset = 0) {
  window.history.replaceState({ ...window.history.state, paddock: {
    ...window.history.state?.paddock, riderEvidence: scope ? { riderId, scope, offset } : undefined,
  } }, '')
}

function sessionClassificationLink(round: Round, riderId: string, season: number, category: Category,
  current: URLSearchParams) {
  if (!round.event_id || !round.session_id) return null
  const { t } = localizer(selectedLanguage(current))
  return { label: t('Open exact session classification'), href: profilePath(current, {
    view: 'results', season: String(season), category, event: round.event_id, session: round.session_id,
    highlight: riderId,
  }) }
}

export function sessionPoint(round: Round, riderId: string, season: number, category: Category,
  current: URLSearchParams, value: number, measure: 'margin' | 'session' = 'margin'): PointDetail | null {
  const classification = sessionClassificationLink(round, riderId, season, category, current)
  if (!classification) return null
  const { t, number } = localizer(selectedLanguage(current))
  return {
    title: `${round.label} · ${round.type}`,
    description: measure === 'session' ? t('{value} imported session points. Counts may be incomplete; source adjustments are not inferred.', { value: number(value) })
      : t('{value} points relative to the strongest imported rival after this exact session; a margin is not points earned in this race.', { value: number(value) }),
    links: [classification, { label: t('Rider profile'), href: profilePath(current, { view: 'riders', rider: riderId }) }],
  }
}

export function leadingPairPoint(point: LeadingPairPoint, pair: Standing[], season: number,
  category: Category, current: URLSearchParams): PointDetail {
  const { t, number } = localizer(selectedLanguage(current))
  const [leader, runnerUp] = pair
  return {
    title: point.label,
    description: point.margin == null
      ? t('A preceding session score is missing. No cumulative margin is assigned to this GP.')
      : t('{leader} {leaderPoints} minus {runnerUp} {runnerUpPoints} = {margin} points after this GP. This is a cumulative margin, not points earned in this race.', {
        leader: leader.rider, leaderPoints: number(point.leader_points), runnerUp: runnerUp.rider,
        runnerUpPoints: number(point.runner_up_points), margin: number(point.margin),
      }),
    links: [
      ...point.sessions.flatMap((round) => {
        const link = sessionClassificationLink(round, leader.rider_id, season, category, current)
        return link ? [{ ...link, label: t('Classification: {session}', { session: round.label }) }] : []
      }),
      ...[leader, runnerUp].map((rider) => ({
        label: rider.rider, href: profilePath(current, { view: 'riders', rider: rider.rider_id }),
      })),
    ],
  }
}

export function contenderPointsPoint(point: ContenderPointsPoint, rider: Standing, season: number,
  category: Category, current: URLSearchParams): PointDetail {
  const { t, number } = localizer(selectedLanguage(current))
  const value = point.points[rider.rider_id]
  return {
    title: point.label,
    description: value == null
      ? t('{rider}: a preceding session score is missing. No cumulative total is assigned to this GP.', { rider: rider.rider })
      : t('{rider}: {points} cumulative championship points after this GP, not points earned in this race.', { rider: rider.rider, points: number(value) }),
    links: [
      ...point.sessions.flatMap((round) => {
        const link = sessionClassificationLink(round, rider.rider_id, season, category, current)
        return link ? [{ ...link, label: t('Classification: {session}', { session: round.label }) }] : []
      }),
      { label: rider.rider, href: profilePath(current, { view: 'riders', rider: rider.rider_id }) },
    ],
  }
}

export function evidencePath(riderId: string, scope: EvidenceScope, offset: number) {
  const query = new URLSearchParams({ metric: scope.metric, limit: '50', offset: String(offset) })
  if (scope.season != null) query.set('season', String(scope.season))
  if (scope.category) query.set('category', scope.category)
  if (scope.circuit) query.set('circuit', scope.circuit)
  return `/api/riders/${encodeURIComponent(riderId)}/race-evidence?${query}`
}
