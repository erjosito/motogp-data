import { describe, expect, it } from 'vitest'
import { english, languages, localizer, messages, selectedLanguage } from './i18n'
import type { Language, MessageKey } from './i18n'
import { classicPath, navigationPath, profilePath, reportQueryError, selectionParams } from './selection'
import { reportLanguage } from './reportNavigation'

it('defaults to English while invalid or ambiguous language links retain explicit query errors', () => {
  for (const search of ['', 'lang=unknown', 'lang=']) {
    expect(selectedLanguage(new URLSearchParams(search))).toBe('en')
  }
  expect(reportQueryError(new URLSearchParams('lang=unknown'))).toContain('unsupported')
  expect(reportQueryError(new URLSearchParams('lang=es&lang=it'))).toContain('ambiguos')
  for (const language of Object.keys(languages) as Language[]) {
    expect(selectedLanguage(new URLSearchParams(`lang=${language}`))).toBe(language)
  }
})

it('covers every initial message and preserves interpolation placeholders in all catalogs', () => {
  const placeholders = (text: string) => [...text.matchAll(/\{([^}]+)\}/g)].map((match) => match[1]).sort()
  for (const catalog of Object.values(messages)) {
    expect(Object.keys(catalog).sort()).toEqual(Object.keys(english).sort())
    for (const key of Object.keys(english) as MessageKey[]) {
      expect(catalog[key].trim()).not.toBe('')
      expect(placeholders(catalog[key])).toEqual(placeholders(english[key]))
    }
  }
  expect(localizer('es').t('shell.unavailableSeason', { season: 1984 })).toBe('1984 · no disponible')
  expect(localizer('it').t('shell.footer', { language: 'Italiano' })).toBe('Anteprima del motore · Italiano')
  expect(localizer('en').t('shell.footer', { language: '{literal}' })).toBe('Engine preview · {literal}')
})

it('requires interpolation values at compile time and reports missing values at runtime', () => {
  expect(() => {
    // @ts-expect-error A message with placeholders requires its typed values.
    return localizer('es').t('shell.footer')
  }).toThrow('Missing translation value: shell.footer.language')
})

it('preserves Plotly substitutions while interpolating only application placeholders', () => {
  expect(localizer('es').t('%{text}<br>%{x:,.3~f} points<extra></extra>')).toBe('%{text}<br>%{x:,.3~f} puntos<extra></extra>')
  expect(localizer('it').t('%{x:,.3~f} {points}<br>Source rank %{y}<extra>%{fullData.name}</extra>', {
    points: '%{literal}',
  })).toBe('%{x:,.3~f} %{literal}<br>Posizione sorgente %{y}<extra>%{fullData.name}</extra>')
})

it('formats numbers and UTC dates by selected locale without turning missing values into zero', () => {
  expect(localizer('en').number(12345.67)).toBe('12,345.67')
  expect(localizer('es').number(12345.67)).toBe('12.345,67')
  expect(localizer('it').number(12345.67)).toBe('12.345,67')
  expect(localizer('es').number(0)).toBe('0')
  expect(localizer('it').number(0.125, { style: 'percent', maximumFractionDigits: 1 })).toBe('12,5%')
  for (const language of Object.keys(languages) as Language[]) {
    expect(localizer(language).number(null)).toBe('—')
    expect(localizer(language).number(undefined)).toBe('—')
    expect(localizer(language).date(null)).toBe('—')
    expect(localizer(language).date('2026-08-01', { month: 'long' })).toBe(
      { en: 'August', es: 'agosto', it: 'agosto' }[language])
    expect(localizer(language).date('2026-08-01T23:30:00-03:00', { day: 'numeric' })).toBe('2')
  }
})

describe.each(['en', 'es', 'it'] as const)('%s language route retention', (language) => {
  it('changes only language, retaining canonical IDs, empty selection, filters and theme across apps', () => {
    const source = new URLSearchParams('view=laps&season=2026&category=premier&class=MotoGP&event=gp&session=exact-session&rider=one&riders=&exclude_pit=0&exclude_slow=0&highlight=one&clawpilotTheme=dark')
    const next = selectionParams(source, { lang: language })
    expect(Object.fromEntries(next)).toEqual({ ...Object.fromEntries(source), lang: language })
    for (const path of [navigationPath(next, 'sectors'), profilePath(next, { view: 'results' }),
      classicPath('https://example.com', next)]) {
      const query = new URL(path, 'https://example.com').searchParams
      expect(query.get('lang')).toBe(language)
      expect(query.get('session')).toBe('exact-session')
      expect(query.get('riders')).toBe('')
      expect(query.get('class')).toBe('MotoGP')
    }
  })

  it('retains nested source-return evidence, disclosures and scroll while updating only language', () => {
    const source = { search: '?view=riders&rider=one&lang=en', scroll: 120, disclosures: [true, false],
      riderEvidence: { riderId: 'one', scope: { metric: 'gp_wins' as const, expected: 2 }, offset: 50 } }
    const detail = { search: '?view=results&session=exact&riders=&exclude_pit=0&lang=en', scroll: 400, returnTo: source }
    const localized = reportLanguage(detail, language)!
    expect(localized).toEqual({ ...detail, search: detail.search.replace('lang=en', `lang=${language}`),
      returnTo: { ...source, search: source.search.replace('lang=en', `lang=${language}`) } })
    expect(source.search).toContain('lang=en')
  })
})
