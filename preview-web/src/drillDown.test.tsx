import { afterEach, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { evidencePath, savedEvidence, sessionPoint } from './drillDown'
import RaceEvidence from './RaceEvidence'
import * as api from './api'

afterEach(() => vi.restoreAllMocks())

it('uses exact session identities even when race/restart display labels are identical', () => {
  const source = new URLSearchParams('view=championship&clawpilotTheme=dark&riders=one,two&exclude_pit=0')
  const original = { session_id: 'original-id', event_id: 'event-id', event: 'Example', type: 'RAC',
    label: 'Example Race', date: null }
  const restarted = { ...original, session_id: 'restart-id' }
  for (const round of [original, restarted]) {
    const detail = sessionPoint(round, 'rider-id', 2032, 'premier', source, -12)!
    const params = new URLSearchParams(detail.links[0].href.slice(1))
    expect(params.get('session')).toBe(round.session_id)
    expect(params.get('event')).toBe('event-id')
    expect(params.get('highlight')).toBe('rider-id')
    expect(params.get('riders')).toBe('one,two')
    expect(params.get('exclude_pit')).toBe('0')
    expect(detail.description).toContain('margin is not points earned')
  }
  expect(sessionPoint({ ...original, session_id: '' }, 'rider-id', 2032, 'premier', source, 0)).toBeNull()
  expect(sessionPoint(original, 'rider-id', 2032, 'premier', source, 25, 'session')!.description).toContain('25 imported session points')
})

it('requests the source metric/season/family/circuit without borrowing unrelated parent timing filters', () => {
  const url = new URL(evidencePath('rider-id', { metric: 'gp_other_podiums', expected: 2, season: 2026,
    category: 'premier', circuit: 'opaque:stable-key' }, 50), 'https://example.com')
  expect(Object.fromEntries(url.searchParams)).toEqual({
    metric: 'gp_other_podiums', limit: '50', offset: '50', season: '2026', category: 'premier', circuit: 'opaque:stable-key',
  })
  expect(url.searchParams.has('exclude_pit')).toBe(false)
  expect(savedEvidence({ riderId: 'one', scope: { metric: 'tyre_condition', expected: 2 } })).toBeUndefined()
  expect(savedEvidence({ riderId: 'one', scope: { metric: 'gp_wins', expected: 2, season: 1900 } })).toBeUndefined()
  expect(savedEvidence({ riderId: 'one', scope: { metric: 'gp_wins', expected: 2 }, offset: 50 })?.offset).toBe(50)
})

it('preserves null points and exact contributing IDs and exposes a changed-summary count honestly', () => {
  vi.spyOn(api, 'useResource').mockReturnValue({ key: '', loading: false, error: null, retry: () => {}, data: {
    metric: 'gp_podiums', total: 1, limit: 50, offset: 0, records: [{
      season: 1969, category: '50cc', class: '50cc', event_id: 'event-id', session_id: 'restart-id',
      event_name: 'Event', short_name: 'GP', session_type: 'RAC', session_label: 'Restart',
      session_number: 2, rider_id: 'rider-id', position: 3, points: null, source_kind: 'external',
      source_url: 'https://example.com/evidence',
    }],
  } })
  const html = renderToStaticMarkup(<RaceEvidence riderId="rider-id" riderName="Rider" params={new URLSearchParams('clawpilotTheme=dark')}
    scope={{ metric: 'gp_podiums', expected: 2, season: 1969, category: '50cc' }} close={() => {}} />)
  expect(html).toContain('current record count (1) differs from the source summary (2)')
  expect(html).toContain('session=restart-id')
  expect(html).toContain('highlight=rider-id')
  expect(html).toContain('class="numeric">—</td>')
  expect(html).toContain('1969 / 50cc')
  expect(html).toContain('Podiums include wins; other podiums exclude wins')
  expect(html).toContain('Q2 proxy counts are not inferred')
})
