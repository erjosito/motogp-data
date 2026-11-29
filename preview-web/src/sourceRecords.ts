import { createContext, useContext } from 'react'
import { reportMessages } from './reportMessages'
import { reportParams, selectedCategory } from './selection'
import type { Category } from './selection'
import type { Analysis } from './types'

export interface SourceRecord {
  id: string
  kind: string
  derived: boolean
  contributes: boolean
  session_id?: string
  event_id?: string
  class?: string
  rider_id?: string
  rider?: string
  label?: string
  position?: number | null
  points?: number | null
  raw_points?: number | null
  source_url?: string | null
  source_kind?: string | null
  status?: string | null
  lap_number?: number
  lap_time?: string | null
  best_lap_time?: string | null
  seconds?: number | null
  missing_score?: boolean
  legacy_zero?: boolean
}

type SourceText = Exclude<keyof typeof reportMessages, `${string}{${string}`>
export interface SourceScope {
  title: SourceText
  description: SourceText
  category: Category
  season: number
  path?: string
  resultSession?: string
  resultMetric?: 'classification' | 'fastest'
  minimum?: number | null
  expected?: number
}
export interface SavedSourceEvidence { scope: SourceScope; source: string; offset: number }
export interface SavedChartPoints { source: string; points: Record<string, { series: number; point: number }> }

export function savedChartPoints(value: unknown): SavedChartPoints | undefined {
  if (!value || typeof value !== 'object' || !('source' in value) || typeof value.source !== 'string' ||
      !('points' in value) || !value.points || typeof value.points !== 'object' ||
      Array.isArray(value.points) || Object.keys(value.points).length > 16) return
  const points: SavedChartPoints['points'] = {}
  for (const [key, point] of Object.entries(value.points)) {
    if (!key || key.length > 128 || !point || typeof point !== 'object' ||
        !('series' in point) || !Number.isSafeInteger(point.series) || point.series < 0 ||
        !('point' in point) || !Number.isSafeInteger(point.point) || point.point < 0) return
    points[key] = { series: point.series, point: point.point }
  }
  return { source: value.source, points }
}

export function sourceIdentity(params: URLSearchParams) {
  const scope = reportParams(params)
  scope.delete('lang')
  scope.delete('clawpilotTheme')
  scope.sort()
  return scope.toString()
}

export function savedSourceEvidence(value: unknown): SavedSourceEvidence | undefined {
  if (!value || typeof value !== 'object' || !('source' in value) || typeof value.source !== 'string' ||
      !('scope' in value) || !value.scope || typeof value.scope !== 'object') return
  const scope = value.scope
  if (!('title' in scope) || typeof scope.title !== 'string' || !Object.hasOwn(reportMessages, scope.title) || scope.title.includes('{') ||
      !('description' in scope) || typeof scope.description !== 'string' || !Object.hasOwn(reportMessages, scope.description) || scope.description.includes('{') ||
      !('category' in scope) || typeof scope.category !== 'string' || !selectedCategory(scope.category) ||
      !('season' in scope) || typeof scope.season !== 'number' || !Number.isInteger(scope.season) ||
      scope.season < 1949 || scope.season > 3000) return
  if ('path' in scope && (typeof scope.path !== 'string' || !scope.path.startsWith('/api/championship/source-evidence?'))) return
  if ('resultSession' in scope && (typeof scope.resultSession !== 'string' || !scope.resultSession ||
      !('resultMetric' in scope) || !['classification', 'fastest'].includes(String(scope.resultMetric)))) return
  if ('minimum' in scope && scope.minimum !== null && (typeof scope.minimum !== 'number' || !Number.isFinite(scope.minimum))) return
  if (('path' in scope) === ('resultSession' in scope)) return
  if ('path' in scope && ('resultMetric' in scope || 'minimum' in scope)) return
  if ('resultSession' in scope && !('expected' in scope)) return
  if ('resultMetric' in scope && scope.resultMetric === 'fastest' && !('minimum' in scope)) return
  if ('expected' in scope && (typeof scope.expected !== 'number' || !Number.isSafeInteger(scope.expected) || scope.expected < 0)) return
  return { source: value.source, scope: scope as SourceScope,
    offset: 'offset' in value && typeof value.offset === 'number' && Number.isSafeInteger(value.offset) && value.offset >= 0 ? value.offset : 0 }
}

export function resultSourceRecords(data: Analysis, metric: 'classification' | 'fastest'): SourceRecord[] {
  const session = data.session
  const common = { session_id: session.session_id, event_id: session.event_id, class: session.class,
    label: session.session_label, derived: false }
  if (metric === 'classification') return data.results.map(row => ({
    ...common, id: `${session.session_id}:${row.rider_id}`, kind: 'classification', rider_id: row.rider_id,
    rider: row.rider, position: row.position, points: row.points, status: row.status,
    source_kind: row.source_kind, contributes: true,
  }))
  const inputs: SourceRecord[] = [
    ...data.laps.filter(lap => !lap.is_pit && lap.lap_seconds != null).map(lap => ({
      ...common, id: `${session.session_id}:${lap.rider_id}:lap:${lap.lap_number}`, kind: 'lap',
      rider_id: lap.rider_id, rider: lap.rider, lap_number: lap.lap_number, lap_time: lap.lap_time,
      seconds: lap.lap_seconds, contributes: false,
    })),
    ...data.results.filter(row => row.best_lap_seconds != null).map(row => ({
      ...common, id: `${session.session_id}:${row.rider_id}:classification-best`, kind: 'classification-best',
      rider_id: row.rider_id, rider: row.rider, best_lap_time: row.best_lap_time, seconds: row.best_lap_seconds,
      source_kind: row.source_kind, contributes: false,
    })),
  ]
  const fastest = inputs.length ? Math.min(...inputs.map(row => row.seconds!)) : null
  return inputs.map(row => ({ ...row, contributes: row.seconds === fastest }))
}

export const SourceContext = createContext<(scope: SourceScope) => void>(() => { throw new Error('Source evidence provider is missing.') })
export const useSourceEvidence = () => useContext(SourceContext)
