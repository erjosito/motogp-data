import { describe, expect, it } from 'vitest'
import { appPath } from './paths'
import { categories, categoryPath, classicPath, navigationPath, profilePath, seasonCategory, selectedCategory, selectedSeason, selectedView, selectionParams } from './selection'

describe('category selection', () => {
  it('uses the actual season class on each side of the three name transitions, retaining lineage filters', () => {
    expect([2001, 2002].map((year) => seasonCategory('premier', year))).toEqual(['500cc', 'MotoGP'])
    expect([2009, 2010].map((year) => seasonCategory('intermediate', year))).toEqual(['250cc', 'Moto2'])
    expect([2011, 2012].map((year) => seasonCategory('lightweight', year))).toEqual(['125cc', 'Moto3'])
    for (const [category, year] of [['350cc', 1967], ['50cc', 1983], ['80cc', 1989]] as const) {
      expect(seasonCategory(category, year)).toBe(category)
    }
    expect(categories.premier).toBe('MotoGP / 500cc')
    expect(categories.intermediate).toBe('Moto2 / 250cc')
    expect(categories.lightweight).toBe('Moto3 / 125cc')
  })
  it('defaults to riders while preserving season and session deep links', () => {
    for (const search of ['', 'clawpilotTheme=light', 'rider=other']) expect(selectedView(new URLSearchParams(search))).toBe('riders')
    expect(selectedView(new URLSearchParams('season=1967'))).toBe('championship')
    expect(selectedView(new URLSearchParams('category=50cc'))).toBe('championship')
    expect(selectedView(new URLSearchParams('session=race'))).toBe('results')
    expect(selectedView(new URLSearchParams('view=riders&season=1967'))).toBe('riders')
    expect(selectedView(new URLSearchParams('view=laps&session=race'))).toBe('laps')
    const link = profilePath(new URLSearchParams('view=laps&session=old&clawpilotTheme=dark'), { view: 'championship', category: '350cc', season: '1970' })
    expect(new URLSearchParams(link.slice(1)).get('view')).toBe('championship')
    expect(new URLSearchParams(link.slice(1)).get('session')).toBeNull()
    expect(new URLSearchParams(link.slice(1)).get('clawpilotTheme')).toBe('dark')
  })
  it('defaults only an absent category and rejects unsupported or inherited keys', () => {
    expect(selectedCategory(null)).toBe('premier')
    for (const key of Object.keys(categories)) expect(selectedCategory(key)).toBe(key)
    for (const key of ['', 'Moto2', 'constructor', '__proto__']) expect(selectedCategory(key)).toBeNull()
    expect(Object.keys(categories)).toEqual(['premier', 'intermediate', 'lightweight', '350cc', '50cc', '80cc'])
  })

  it('drops dependent selections on category or season change but preserves view and theme', () => {
    const params = new URLSearchParams('category=premier&season=2026&event=gp&session=race&view=laps&clawpilotTheme=dark')
    const next = selectionParams(params, { category: '80cc' })
    expect(next.toString()).toBe('category=80cc&view=laps&clawpilotTheme=dark')
    expect(params.get('session')).toBe('race')
    const year = selectionParams(params, { season: '1984' })
    expect(year.get('category')).toBe('premier')
    expect(year.has('event')).toBe(false)
    expect(year.has('session')).toBe(false)
    expect(selectionParams(params, { event: 'another' }).has('session')).toBe(false)
    expect(selectionParams(params, { event: 'gp', session: 'other' }).get('session')).toBe('other')
    expect(selectionParams(params, { view: 'results' }).get('session')).toBe('race')
  })

  it('binds every resource URL and keeps root and native paddock routing', () => {
    for (const path of ['/api/seasons', '/api/events?season=1969', '/api/events/gp/sessions', '/api/sessions/race/analysis', '/api/championship?season=1969']) {
      const scoped = categoryPath(path, '50cc')
      expect(new URL(scoped, 'https://example.com').searchParams.get('category')).toBe('50cc')
      expect(appPath(scoped, '/paddock/')).toBe(`/paddock${scoped}`)
      expect(appPath(scoped, '/')).toBe(scoped)
    }
    expect(categoryPath('/api/championship?season=1969&category=premier', '350cc'))
      .toBe('/api/championship?season=1969&category=350cc')
  })

  it('keeps an explicitly requested no-data season instead of silently crossing eras', () => {
    expect(selectedSeason(new URLSearchParams('season=2026'), [1984])).toBe(2026)
    expect(selectedSeason(new URLSearchParams(), [1989, 1984])).toBe(1989)
    expect(selectedSeason(new URLSearchParams('season=invalid'), [1984])).toBe(1984)
    expect(selectedSeason(new URLSearchParams(), [])).toBeUndefined()
  })

  it('keeps deep-linked category, season, session and theme when opening a navigation link', () => {
    const params = new URLSearchParams('category=80cc&season=1984&event=gp&session=race&clawpilotTheme=dark')
    const link = navigationPath(params, 'championship')
    const url = new URL(link, 'https://example.com/paddock/')
    expect(url.pathname).toBe('/paddock/')
    expect(url.searchParams.get('category')).toBe('80cc')
    expect(url.searchParams.get('season')).toBe('1984')
    expect(url.searchParams.get('session')).toBe('race')
    expect(url.searchParams.get('clawpilotTheme')).toBe('dark')
    expect(navigationPath(new URLSearchParams(), 'laps')).toContain('category=premier')
  })

  it('preserves source comparison scope on rider links without admitting return URLs', () => {
    const source = new URLSearchParams('view=laps&category=premier&season=2026&event=gp&session=q2&riders=one,two&exclude_pit=0&exclude_slow=1&clawpilotTheme=dark&return=https://example.com')
    const target = new URLSearchParams(profilePath(source, { view: 'riders', rider: 'one' }).slice(1))
    for (const key of ['category', 'season', 'event', 'session', 'riders', 'exclude_pit', 'exclude_slow', 'clawpilotTheme']) {
      expect(target.get(key)).toBe(source.get(key))
    }
    expect(target.get('rider')).toBe('one')
    expect(target.has('return')).toBe(false)
    const season = new URLSearchParams(profilePath(source, { view: 'championship', category: '50cc', season: '1969' }).slice(1))
    expect(season.has('session')).toBe(false)
    expect(season.has('event')).toBe(false)
    expect(season.get('riders')).toBe('one,two')
    expect(selectionParams(source, { category: '50cc', season: '1969' }).get('season')).toBe('1969')
    expect(selectionParams(source, { session: 'race' }).has('lap')).toBe(false)
  })

  it('emits circuit-report scope without session or rider-analysis context while retaining exact race links', () => {
    const source = new URLSearchParams('view=laps&season=2026&category=premier&class=MotoGP&event=gp&session=fp1&rider=one&riders=one,two&highlight=one&exclude_pit=0&exclude_slow=0&lang=es&clawpilotTheme=dark')
    const circuit = new URLSearchParams(profilePath(source, { view: 'circuits', circuit: 'exact:place' }).slice(1))
    expect(circuit.has('event')).toBe(false)
    expect(circuit.has('session')).toBe(false)
    expect(circuit.get('clawpilotTheme')).toBe('dark')
    const classic = new URL(classicPath('https://example.com/', circuit)).searchParams
    expect(Object.fromEntries(classic)).toEqual({ view: 'circuits', season: '2026', category: 'premier',
      class: 'MotoGP', circuit: 'exact:place', lang: 'es' })
    const race = new URLSearchParams(profilePath(circuit, { view: 'results', event: 'gp', session: 'fp1',
      class: 'MotoGP', circuit: 'exact:place', highlight: 'one' }).slice(1))
    const raceClassic = new URL(classicPath('https://example.com/', race)).searchParams
    for (const key of ['event', 'session', 'class', 'circuit', 'highlight', 'riders']) {
      expect(raceClassic.get(key)).toBe(race.get(key))
    }
  })
})
