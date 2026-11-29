import { createContext, useContext } from 'react'
import { reportMessages } from './reportMessages'

export const languages = { en: 'English', es: 'Español', it: 'Italiano' } as const
export type Language = keyof typeof languages
const locales: Record<Language, string> = { en: 'en-GB', es: 'es-ES', it: 'it-IT' }

export function isLanguage(value: string | null): value is Language {
  return value != null && Object.hasOwn(languages, value)
}

export function selectedLanguage(params: URLSearchParams): Language {
  const value = params.get('lang')
  return isLanguage(value) ? value : 'en'
}

const shellEnglish = {
  'nav.riders': 'The riders',
  'nav.championship': 'The title fight',
  'nav.results': 'Session results',
  'nav.laps': 'Lap comparison',
  'nav.sectors': 'Sector analysis',
  'nav.circuits': 'Circuit history',
  'nav.riders.detail': 'Remarkable careers. Unforgettable rides.',
  'nav.championship.detail': 'The season, in perspective',
  'nav.results.detail': 'Every position. Every point.',
  'nav.laps.detail': 'Find the difference in pace',
  'nav.sectors.detail': 'Where the time is won',
  'nav.circuits.detail': 'Stored weekends, exact identities',
  'shell.skip': 'Skip to content',
  'shell.brand': 'RACE INTELLIGENCE',
  'shell.toggleNavigation': 'Toggle navigation',
  'shell.navigation': 'Main navigation',
  'shell.paddock': 'The paddock',
  'shell.preview': 'NEW ENGINE / PREVIEW',
  'shell.people': 'The people behind the points.',
  'shell.description': 'Rider stories, season battles and race analysis. The complete suite is in Classic.',
  'shell.readOnly': 'Read-only access',
  'shell.riderStories': 'Rider stories',
  'shell.allYears': 'All available years',
  'shell.season': 'Season',
  'shell.category': 'Category',
  'shell.unknownCategory': 'Unknown category',
  'shell.unsupportedCategory': 'Unsupported category',
  'shell.unavailableSeason': '{season} · unavailable',
  'shell.language': 'Language',
  'shell.analysis': 'Data analysis',
  'shell.openAnalysis': 'Open Data analysis in this report context',
  'shell.theme.light': 'Switch to light theme',
  'shell.theme.dark': 'Switch to dark theme',
  'shell.refresh': 'Refresh data',
  'shell.return': 'Back to source report',
  'shell.footer': 'Engine preview · {language}',
  'shell.sources': 'Official API, timing PDFs & labeled archives',
  'session.inside': 'INSIDE THE WEEKEND',
} as const

type ShellKey = keyof typeof shellEnglish
const spanish = {
  'nav.riders': 'Los pilotos',
  'nav.championship': 'La lucha por el título',
  'nav.results': 'Resultados de sesión',
  'nav.laps': 'Comparación de vueltas',
  'nav.sectors': 'Análisis de sectores',
  'nav.circuits': 'Historia del circuito',
  'nav.riders.detail': 'Carreras extraordinarias. Actuaciones inolvidables.',
  'nav.championship.detail': 'La temporada, en perspectiva',
  'nav.results.detail': 'Cada posición. Cada punto.',
  'nav.laps.detail': 'Encuentra la diferencia de ritmo',
  'nav.sectors.detail': 'Dónde se gana tiempo',
  'nav.circuits.detail': 'Fines de semana registrados, identidades exactas',
  'shell.skip': 'Saltar al contenido',
  'shell.brand': 'ANÁLISIS DE CARRERAS',
  'shell.toggleNavigation': 'Mostrar u ocultar navegación',
  'shell.navigation': 'Navegación principal',
  'shell.paddock': 'El paddock',
  'shell.preview': 'NUEVO MOTOR / VISTA PREVIA',
  'shell.people': 'Las personas detrás de los puntos.',
  'shell.description': 'Historias de pilotos, duelos de temporada y análisis de carreras. La colección completa está en Classic.',
  'shell.readOnly': 'Acceso de solo lectura',
  'shell.riderStories': 'Historias de pilotos',
  'shell.allYears': 'Todos los años disponibles',
  'shell.season': 'Temporada',
  'shell.category': 'Categoría',
  'shell.unknownCategory': 'Categoría desconocida',
  'shell.unsupportedCategory': 'Categoría no admitida',
  'shell.unavailableSeason': '{season} · no disponible',
  'shell.language': 'Idioma',
  'shell.analysis': 'Análisis de datos',
  'shell.openAnalysis': 'Abrir el análisis de datos en este contexto de informe',
  'shell.theme.light': 'Cambiar al tema claro',
  'shell.theme.dark': 'Cambiar al tema oscuro',
  'shell.refresh': 'Actualizar datos',
  'shell.return': 'Volver al informe de origen',
  'shell.footer': 'Vista previa del motor · {language}',
  'shell.sources': 'API oficial, PDF de tiempos y archivos etiquetados',
  'session.inside': 'DENTRO DEL FIN DE SEMANA',
} satisfies Record<ShellKey, string>

const italian = {
  'nav.riders': 'I piloti',
  'nav.championship': 'La lotta per il titolo',
  'nav.results': 'Risultati della sessione',
  'nav.laps': 'Confronto dei giri',
  'nav.sectors': 'Analisi dei settori',
  'nav.circuits': 'Storia del circuito',
  'nav.riders.detail': 'Carriere straordinarie. Gare indimenticabili.',
  'nav.championship.detail': 'La stagione, in prospettiva',
  'nav.results.detail': 'Ogni posizione. Ogni punto.',
  'nav.laps.detail': 'Trova la differenza di passo',
  'nav.sectors.detail': 'Dove si guadagna tempo',
  'nav.circuits.detail': 'Weekend registrati, identità esatte',
  'shell.skip': 'Vai al contenuto',
  'shell.brand': 'ANALISI DELLE GARE',
  'shell.toggleNavigation': 'Mostra o nascondi navigazione',
  'shell.navigation': 'Navigazione principale',
  'shell.paddock': 'Il paddock',
  'shell.preview': 'NUOVO MOTORE / ANTEPRIMA',
  'shell.people': 'Le persone dietro i punti.',
  'shell.description': 'Storie di piloti, sfide stagionali e analisi delle gare. La raccolta completa è in Classic.',
  'shell.readOnly': 'Accesso in sola lettura',
  'shell.riderStories': 'Storie di piloti',
  'shell.allYears': 'Tutti gli anni disponibili',
  'shell.season': 'Stagione',
  'shell.category': 'Categoria',
  'shell.unknownCategory': 'Categoria sconosciuta',
  'shell.unsupportedCategory': 'Categoria non supportata',
  'shell.unavailableSeason': '{season} · non disponibile',
  'shell.language': 'Lingua',
  'shell.analysis': 'Analisi dei dati',
  'shell.openAnalysis': 'Apri l’analisi dei dati nel contesto di questo rapporto',
  'shell.theme.light': 'Passa al tema chiaro',
  'shell.theme.dark': 'Passa al tema scuro',
  'shell.refresh': 'Aggiorna dati',
  'shell.return': 'Torna al rapporto di origine',
  'shell.footer': 'Anteprima del motore · {language}',
  'shell.sources': 'API ufficiale, PDF dei tempi e archivi etichettati',
  'session.inside': 'DENTRO IL WEEKEND',
} satisfies Record<ShellKey, string>

type ReportKey = keyof typeof reportMessages
const reportEnglish = Object.fromEntries(Object.keys(reportMessages).map(key => [key, key])) as { [K in ReportKey]: K }
const reportSpanish = Object.fromEntries(Object.entries(reportMessages).map(([key, value]) => [key, value.es])) as Record<ReportKey, string>
const reportItalian = Object.fromEntries(Object.entries(reportMessages).map(([key, value]) => [key, value.it])) as Record<ReportKey, string>
export const english = { ...shellEnglish, ...reportEnglish }
export type MessageKey = keyof typeof english
export const messages = {
  en: english, es: { ...spanish, ...reportSpanish }, it: { ...italian, ...reportItalian },
}
type Placeholders<S extends string> = S extends `${infer Prefix}{${infer P}}${infer Rest}`
  ? (Prefix extends `${string}%` ? never : P) | Placeholders<Rest> : never
type Values<K extends MessageKey> = Record<Placeholders<typeof english[K]>, string | number>

export function localizer(language: Language) {
  const locale = locales[language]
  return {
    language,
    t<K extends MessageKey>(key: K, ...args: Placeholders<typeof english[K]> extends never ? [] : [Values<K>]): string {
      const template = messages[language][key]
      const values: Record<string, string | number> = args[0] ?? {}
      return template.replace(/(?<!%)\{([^}]+)\}/g, (_, name: string) => {
        if (!Object.hasOwn(values, name)) throw new Error(`Missing translation value: ${key}.${name}`)
        return String(values[name])
      })
    },
    number(value: number | null | undefined, options?: Intl.NumberFormatOptions) {
      return value == null ? '\u2014' : new Intl.NumberFormat(locale, options).format(value)
    },
    date(value: string | null | undefined, options: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short' }) {
      return value == null ? '\u2014' : new Intl.DateTimeFormat(locale, { ...options, timeZone: 'UTC' }).format(new Date(value))
    },
  }
}

export type Localizer = ReturnType<typeof localizer>
export const I18nContext = createContext(localizer('en'))
export function useI18n() {
  return useContext(I18nContext)
}
