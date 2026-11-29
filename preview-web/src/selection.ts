import { isLanguage, localizer, selectedLanguage } from './i18n'

export const categories = {
  premier: 'MotoGP / 500cc',
  intermediate: 'Moto2 / 250cc',
  lightweight: 'Moto3 / 125cc',
  '350cc': '350cc',
  '50cc': '50cc',
  '80cc': '80cc',
} as const

export type Category = keyof typeof categories

export function seasonCategory(category: Category, season: number) {
  if (category === 'premier') return season < 2002 ? '500cc' : 'MotoGP'
  if (category === 'intermediate') return season < 2010 ? '250cc' : 'Moto2'
  if (category === 'lightweight') return season < 2012 ? '125cc' : 'Moto3'
  return categories[category]
}

export function selectedView(params: URLSearchParams) {
  const requested = params.get('view')
  if (requested && ['riders', 'championship', 'results', 'laps', 'sectors', 'circuits'].includes(requested)) return requested as 'riders' | 'championship' | 'results' | 'laps' | 'sectors' | 'circuits'
  if (params.has('event') || params.has('session')) return 'results'
  return params.has('season') || params.has('category') ? 'championship' : 'riders'
}

export function profilePath(current: URLSearchParams, values: Record<string, string>) {
  const next = reportParams(current)
  if ((values.category && values.category !== current.get('category')) ||
      (values.season && values.season !== current.get('season'))) {
    for (const key of ['class', 'event', 'session', 'highlight', 'lap']) next.delete(key)
    if (values.view !== 'circuits') next.delete('circuit')
  } else if (values.event && values.event !== current.get('event')) {
    for (const key of ['class', 'circuit', 'session', 'highlight', 'lap']) next.delete(key)
  } else if (values.session && values.session !== current.get('session')) {
    for (const key of ['class', 'highlight', 'lap']) next.delete(key)
  }
  for (const [key, value] of Object.entries(values)) next.set(key, value)
  if (values.view === 'circuits') {
    next.delete('event')
    next.delete('session')
  }
  return `?${next}`
}

const reportKeys = ['view', 'season', 'category', 'class', 'rider', 'event', 'session', 'circuit',
  'riders', 'exclude_pit', 'exclude_slow', 'highlight', 'lang', 'clawpilotTheme'] as const

export function classicPath(base: string, params: URLSearchParams) {
  const url = new URL(base)
  for (const key of ['view', 'season', 'category', 'class', 'rider', 'event', 'session', 'circuit', 'riders', 'highlight', 'lang']) {
    const value = params.get(key)
    if (value != null) url.searchParams.set(key, value)
  }
  if (!url.searchParams.has('view')) url.searchParams.set('view', selectedView(params))
  if (url.searchParams.get('view') === 'circuits') {
    for (const key of ['rider', 'riders', 'event', 'session', 'highlight', 'exclude_pit', 'exclude_slow']) url.searchParams.delete(key)
  }
  return url.toString()
}

export function reportQueryError(params: URLSearchParams) {
  const { t } = localizer(selectedLanguage(params))
  for (const key of reportKeys) {
    if (params.getAll(key).length > 1) return t('Repeated {key} parameters are ambiguous. Open a link with one exact value.', { key })
  }
  const actualClasses: Record<string, Category> = { MotoGP: 'premier', '500cc': 'premier', Moto2: 'intermediate',
    '250cc': 'intermediate', Moto3: 'lightweight', '125cc': 'lightweight', '350cc': '350cc', '50cc': '50cc', '80cc': '80cc' }
  const actual = params.get('class')
  if (actual != null && (!Object.hasOwn(actualClasses, actual) ||
      (params.has('category') && selectedCategory(params.get('category')) !== actualClasses[actual]))) {
    return t('The requested actual class is unsupported or inconsistent with the category family.')
  }
  if (params.has('circuit') && !params.get('circuit')?.trim()) return t('An exact, nonempty circuit identity is required.')
  if (params.has('lang') && !isLanguage(params.get('lang'))) return t('The requested language key is unsupported.')
  if (selectedView(params) === 'circuits' && params.has('season')) {
    const year = Number(params.get('season'))
    if (!Number.isInteger(year) || year < 1949 || year > 3000) return t('The requested circuit-history season is invalid.')
  }
  return null
}

export function reportParams(current: URLSearchParams) {
  const next = new URLSearchParams()
  for (const key of reportKeys) {
    const value = current.get(key)
    if (value != null) next.set(key, value)
  }
  return next
}

export function selectedCategory(value: string | null): Category | null {
  if (value === null) return 'premier'
  return Object.hasOwn(categories, value) ? value as Category : null
}

export function categoryPath(path: string, category: Category) {
  const url = new URL(path, 'https://paddock.invalid')
  url.searchParams.set('category', category)
  return `${url.pathname}${url.search}`
}

export function selectionParams(current: URLSearchParams, values: Record<string, string | null>) {
  const next = new URLSearchParams(current)
  const updates = { ...values }
  if ('category' in values) Object.assign(updates, { season: null, class: null, event: null, session: null, highlight: null, lap: null }, values)
  else if ('season' in values) Object.assign(updates, { class: null, event: null, session: null, highlight: null, lap: null }, values)
  else if ('event' in values) Object.assign(updates, { class: null, circuit: null, session: null, highlight: null, lap: null }, values)
  else if ('session' in values) Object.assign(updates, { class: null, highlight: null, lap: null }, values)
  for (const [key, value] of Object.entries(updates)) {
    if (value == null) next.delete(key)
    else next.set(key, value)
  }
  return next
}

export function selectedSeason(params: URLSearchParams, seasons: number[]) {
  const requested = Number(params.get('season'))
  return params.has('season') && Number.isInteger(requested) && requested >= 1949 && requested <= 3000
    ? requested : seasons[0]
}

export function navigationPath(current: URLSearchParams, view: string) {
  const next = selectionParams(current, { view })
  if (!next.has('category')) next.set('category', 'premier')
  return `?${next}`
}
