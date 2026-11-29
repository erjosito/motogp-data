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
  if (requested && ['riders', 'championship', 'results', 'laps', 'sectors'].includes(requested)) return requested as 'riders' | 'championship' | 'results' | 'laps' | 'sectors'
  if (params.has('event') || params.has('session')) return 'results'
  return params.has('season') || params.has('category') ? 'championship' : 'riders'
}

export function profilePath(current: URLSearchParams, values: Record<string, string>) {
  const next = reportParams(current)
  if ((values.category && values.category !== current.get('category')) ||
      (values.season && values.season !== current.get('season'))) {
    for (const key of ['event', 'session', 'highlight', 'lap']) next.delete(key)
  }
  for (const [key, value] of Object.entries(values)) next.set(key, value)
  return `?${next}`
}

const reportKeys = ['view', 'season', 'category', 'rider', 'event', 'session',
  'riders', 'exclude_pit', 'exclude_slow', 'highlight', 'clawpilotTheme'] as const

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
  else if ('event' in values) Object.assign(updates, { session: null, highlight: null, lap: null }, values)
  else if ('session' in values) Object.assign(updates, { highlight: null, lap: null }, values)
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
