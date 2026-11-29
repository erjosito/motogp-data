import { afterEach, expect, it, vi } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import CircuitHistory from './CircuitHistory'
import { classicPath, profilePath, reportQueryError } from './selection'
import { savedCircuitHistory } from './drillDown'
import * as api from './api'

afterEach(() => vi.restoreAllMocks())

it('preserves exact keyed history, actual class and restarted session identities without inventing a historical outline', () => {
  vi.spyOn(api, 'useResource').mockImplementation((url) => ({ key: '', loading: false, error: null, retry: () => {}, data:
    url?.includes('/events?') ? { circuit_key: 'unknown:town-b', total: 1, limit: 50, offset: 0, events: [{
      event_id: 'old-event', season: 1969, event_name: 'Old Grand Prix', circuit_name: 'Shared Name',
      circuit_place: 'Town B', country_name: null, circuit_key: 'unknown:town-b',
      sessions: [{ event_id: 'old-event', session_id: 'exact-restart', class: '500cc', session_label: 'Race',
        session_type: 'RAC', session_number: 2, session_date: null }],
    }] } : { status: 'not_collected', circuit: null },
  }))
  const markup = renderToStaticMarkup(<CircuitHistory params={new URLSearchParams('view=circuits&circuit=unknown%3Atown-b&category=premier&clawpilotTheme=dark')} category="premier" />)
  expect(markup).toContain('event=old-event')
  expect(markup).toContain('session=exact-restart')
  expect(markup).toContain('class=500cc')
  expect(markup).toContain('circuit=unknown%3Atown-b')
  expect(markup).toContain('Town B')
  expect(markup).toContain('not a complete circuit chronology')
  expect(markup).not.toContain('<svg')
})

it('does not turn an unsupported circuit or malformed actual-class scope into a different destination', () => {
  expect(reportQueryError(new URLSearchParams('view=circuits&circuit=a&circuit=b'))).toContain('Repeated circuit')
  expect(reportQueryError(new URLSearchParams('view=circuits&circuit='))).toContain('nonempty')
  expect(reportQueryError(new URLSearchParams('class=Moto2&category=premier'))).toContain('inconsistent')
  expect(reportQueryError(new URLSearchParams('class=motogp'))).toContain('unsupported')
  expect(reportQueryError(new URLSearchParams('lang=unknown'))).toContain('unsupported')
  const changed = new URLSearchParams(profilePath(new URLSearchParams('season=2026&category=premier&class=MotoGP&circuit=old&event=old-event&session=old-session'),
    { view: 'results', season: '1969', category: 'premier', class: '500cc', event: 'actual-event', session: 'actual-session' }).slice(1))
  expect(changed.get('class')).toBe('500cc')
  expect(changed.get('event')).toBe('actual-event')
  expect(changed.has('circuit')).toBe(false)
  expect(savedCircuitHistory({ circuit: 'exact', category: 'premier', season: 1969, class: '500cc', offset: 50 })?.offset).toBe(50)
  expect(savedCircuitHistory({ circuit: 'exact', category: 'premier', offset: -1 })).toBeUndefined()
})

it('links only supported Classic report context without falsely promising the same timing cohort', () => {
  const url = new URL(classicPath('https://example.com/', new URLSearchParams(
    'view=laps&season=2026&category=premier&event=event&session=exact-session&riders=&exclude_pit=0&exclude_slow=0&class=MotoGP&circuit=key&lang=it&clawpilotTheme=dark&return=https://untrusted.test',
  )))
  expect(url.searchParams.get('session')).toBe('exact-session')
  expect(url.searchParams.get('riders')).toBe('')
  for (const key of ['exclude_pit', 'exclude_slow', 'clawpilotTheme', 'return']) expect(url.searchParams.has(key)).toBe(false)
  expect(url.searchParams.get('class')).toBe('MotoGP')
  expect(url.searchParams.get('circuit')).toBe('key')
  expect(url.searchParams.get('lang')).toBe('it')
  expect(new URL(classicPath('https://example.com/', new URLSearchParams('view=circuits&circuit=exact'))).searchParams.get('circuit')).toBe('exact')
})
