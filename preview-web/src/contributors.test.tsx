import { afterEach, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import TimingEvidence from './TimingEvidence'
import Q2Evidence from './Q2Evidence'
import { savedQ2Evidence, savedTimingEvidence, timingEvidencePath } from './drillDown'
import type { TimingEvidenceScope } from './drillDown'
import * as api from './api'

afterEach(() => vi.restoreAllMocks())

const scope: TimingEvidenceScope = { metric: 'paddock_timed_laps', sessionId: 'exact-session', category: 'premier',
  selection: ['one'], riders: ['one'], excludePit: false, excludeSlow: true, expected: 4 }

it('reproduces explicit timing filters and keeps all-rider benchmarks separate from selected-rider minima', () => {
  const query = new URL(timingEvidencePath(scope, 50), 'https://example.com').searchParams
  expect(Object.fromEntries(query)).toEqual({ metric: 'paddock_timed_laps', category: 'premier', exclude_pit: '0',
    exclude_slow: '1', limit: '50', offset: '50', riders: 'one' })
  const benchmark = { ...scope, metric: 'paddock_sector_benchmark' as const, riders: undefined, sector: 4 }
  expect(new URL(timingEvidencePath(benchmark, 0), 'https://example.com').searchParams.has('riders')).toBe(false)
  expect(savedTimingEvidence({ scope: { ...scope, metric: 'paddock_sector_benchmark' } })).toBeUndefined()
  expect(savedTimingEvidence({ scope: { ...scope, sector: 2 } })).toBeUndefined()
  expect(savedQ2Evidence({ riderId: 'one', scope: { metric: 'poles', season: 1969, category: 'premier', expected: null, observed: 0 } })).toBeUndefined()
})

it('shows all tied sector contributions, null sectors and exact session links without calling them a measured lap', () => {
  vi.spyOn(api, 'useResource').mockReturnValue({ key: '', loading: false, error: null, retry: () => {}, data: {
    total: 2, offset: 0, limit: 50, session: { session_id: 'exact-session', event_id: 'exact-event', event_name: 'GP', class: 'MotoGP', season: 2026 },
    records: [2, 3].map((lap_number) => ({ rider_id: 'one', rider: 'One', lap_number, lap_seconds: 100,
      sectors: [20, 24, null, 25], contributing_sectors: [2] })),
  } })
  const markup = renderToStaticMarkup(<TimingEvidence scope={{ ...scope, metric: 'paddock_sector_best', sector: 2, expected: 1 }}
    params={new URLSearchParams('view=sectors&riders=one&exclude_pit=0')} close={() => {}} />)
  expect(markup).toContain('current timing record count (2) differs from the source sample (1)')
  expect(markup).toContain('sector-minimum ties')
  expect(markup.match(/S2 · 24.000s/g)).toHaveLength(2)
  expect(markup).toContain('class="numeric">—</td>')
  expect(markup).toContain('session=exact-session')
  expect(markup).toContain('class=MotoGP')
  expect(markup).toContain('a lap can contribute more than one sector')
  expect(markup).toContain('not an actual completed lap')
})

it('counts a Q2 event once while exposing duplicate exact source rows and explicitly invalid ranks', () => {
  vi.spyOn(api, 'useResource').mockReturnValue({ key: '', loading: false, error: null, retry: () => {}, data: {
    total: 1, observed_events: 2, offset: 0, limit: 50, records: [{ event_id: 'event', event_name: 'GP', class: 'MotoGP', pole: true,
      classifications: [
        { session_id: 'q-one', position: 1, contributes: true, source_kind: 'official-api' },
        { session_id: 'q-duplicate', position: 1, contributes: true, source_kind: 'official-api' },
        { session_id: 'q-invalid', position: 0, contributes: false, source_kind: 'official-api' },
      ] }],
  } })
  const markup = renderToStaticMarkup(<Q2Evidence riderId="rider" scope={{ metric: 'poles', season: 2026, category: 'premier', expected: 1, observed: 2 }}
    params={new URLSearchParams('view=riders&rider=rider')} close={() => {}} />)
  expect(markup).toContain('1 matching event/class groups · 2 observed groups')
  for (const session of ['q-one', 'q-duplicate', 'q-invalid']) expect(markup).toContain(`session=${session}`)
  expect(markup).toContain('Invalid/unclassified row; does not count')
  expect(markup).toContain('not complete historical, official grid or penalty-adjusted poles')
  expect(markup).not.toContain('Current Q2 evidence differs')
})
