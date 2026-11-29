import { afterEach, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import TimingEvidence from './TimingEvidence'
import Q2Evidence from './Q2Evidence'
import { createEvidenceFocus, savedQ2Evidence, savedTimingEvidence, timingEvidencePath } from './drillDown'
import type { TimingEvidenceScope } from './drillDown'
import * as api from './api'

afterEach(() => { vi.restoreAllMocks(); vi.unstubAllGlobals() })

it.each(['Contributing timing records', 'Contributing classifications', 'Contributing Q2 records'])(
  'returns focus to the opening control after closing %s', (label) => {
    class Element {
      isConnected = true
      focus = vi.fn()
      scrollIntoView = vi.fn()
    }
    const opener = new Element()
    const panel = new Element()
    const document = { activeElement: opener, body: new Element(), querySelector: vi.fn(() => panel) }
    let nextFrame = 0
    const frames = new Map<number, FrameRequestCallback>()
    vi.stubGlobal('HTMLElement', Element)
    vi.stubGlobal('document', document)
    vi.stubGlobal('window', {
      requestAnimationFrame: (callback: FrameRequestCallback) => { frames.set(++nextFrame, callback); return nextFrame },
      cancelAnimationFrame: (id: number) => frames.delete(id),
    })
    const flush = () => { const pending = [...frames.values()]; frames.clear(); pending.forEach((run) => run(0)) }
    const focus = createEvidenceFocus(label)
    focus.reveal()
    document.activeElement = panel
    flush()
    expect(document.querySelector).toHaveBeenCalledWith(`section[data-evidence="${label}"]`)
    expect(panel.focus).toHaveBeenCalledWith({ preventScroll: true })
    focus.restore()
    expect(opener.focus).not.toHaveBeenCalled()
    flush()
    expect(opener.focus).toHaveBeenCalledOnce()

    opener.focus.mockClear()
    document.activeElement = opener
    focus.reveal()
    focus.restore()
    flush()
    expect(panel.focus).toHaveBeenCalledOnce()
    expect(opener.focus).toHaveBeenCalledOnce()

    opener.focus.mockClear()
    focus.reveal()
    flush()
    opener.isConnected = false
    focus.restore()
    flush()
    expect(opener.focus).not.toHaveBeenCalled()

    opener.isConnected = true
    focus.reveal()
    focus.restore()
    focus.dispose()
    flush()
    expect(opener.focus).not.toHaveBeenCalled()
  },
)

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
