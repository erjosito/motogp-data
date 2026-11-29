import { useEffect, useRef, useState } from 'react'
import type { MouseEvent } from 'react'
import { reportParams, selectionParams } from './selection'
import { selectedLanguage } from './i18n'
import type { Language } from './i18n'
import { savedCircuitHistory, savedEvidence, savedQ2Evidence, savedTimingEvidence } from './drillDown'
import type { SavedCircuitHistory, SavedEvidence, SavedQ2Evidence, SavedTimingEvidence } from './drillDown'
import { savedChartPoints, savedSourceEvidence } from './sourceRecords'
import type { SavedChartPoints, SavedSourceEvidence } from './sourceRecords'

export interface ReportLocation {
  search: string
  scroll: number
  disclosures?: boolean[]
  riderEvidence?: SavedEvidence
  circuitHistory?: SavedCircuitHistory
  timingEvidence?: SavedTimingEvidence
  q2Evidence?: SavedQ2Evidence
  sourceEvidence?: SavedSourceEvidence
  chartPoints?: SavedChartPoints
  returnTo?: ReportLocation
}

export function reportLanguage(location: ReportLocation | undefined, language: Language): ReportLocation | undefined {
  if (!location) return
  return { ...location, search: `?${selectionParams(new URLSearchParams(location.search), { lang: language })}`,
    returnTo: reportLanguage(location.returnTo, language) }
}

interface ReportHistory {
  scroll?: number
  returnTo?: ReportLocation
  disclosures?: boolean[]
  riderEvidence?: SavedEvidence
  circuitHistory?: SavedCircuitHistory
  timingEvidence?: SavedTimingEvidence
  q2Evidence?: SavedQ2Evidence
  sourceEvidence?: SavedSourceEvidence
  chartPoints?: SavedChartPoints
}

function reportLocation(value: unknown, depth = 0): ReportLocation | undefined {
  if (!value || typeof value !== 'object' || !('search' in value) || typeof value.search !== 'string' ||
      !value.search.startsWith('?') || !('scroll' in value) || typeof value.scroll !== 'number' || !Number.isFinite(value.scroll)) return
  const result: ReportLocation = { search: `?${reportParams(new URLSearchParams(value.search))}`, scroll: Math.max(0, value.scroll) }
  if ('riderEvidence' in value) result.riderEvidence = savedEvidence(value.riderEvidence)
  if ('circuitHistory' in value) result.circuitHistory = savedCircuitHistory(value.circuitHistory)
  if ('timingEvidence' in value) result.timingEvidence = savedTimingEvidence(value.timingEvidence)
  if ('q2Evidence' in value) result.q2Evidence = savedQ2Evidence(value.q2Evidence)
  if ('sourceEvidence' in value) result.sourceEvidence = savedSourceEvidence(value.sourceEvidence)
  if ('chartPoints' in value) result.chartPoints = savedChartPoints(value.chartPoints)
  if ('disclosures' in value && Array.isArray(value.disclosures) && value.disclosures.every((item) => typeof item === 'boolean')) {
    result.disclosures = value.disclosures
  }
  if ('returnTo' in value && depth < 8) result.returnTo = reportLocation(value.returnTo, depth + 1)
  return result
}

function historyReport(): ReportHistory {
  const state: unknown = window.history.state?.paddock
  if (!state || typeof state !== 'object') return {}
  const result: ReportHistory = {}
  if ('riderEvidence' in state) result.riderEvidence = savedEvidence(state.riderEvidence)
  if ('circuitHistory' in state) result.circuitHistory = savedCircuitHistory(state.circuitHistory)
  if ('timingEvidence' in state) result.timingEvidence = savedTimingEvidence(state.timingEvidence)
  if ('q2Evidence' in state) result.q2Evidence = savedQ2Evidence(state.q2Evidence)
  if ('sourceEvidence' in state) result.sourceEvidence = savedSourceEvidence(state.sourceEvidence)
  if ('chartPoints' in state) result.chartPoints = savedChartPoints(state.chartPoints)
  if ('disclosures' in state && Array.isArray(state.disclosures) && state.disclosures.every((value) => typeof value === 'boolean')) {
    result.disclosures = state.disclosures
  }
  if ('scroll' in state && typeof state.scroll === 'number' && Number.isFinite(state.scroll)) {
    result.scroll = Math.max(0, state.scroll)
  }
  if ('returnTo' in state) result.returnTo = reportLocation(state.returnTo)
  return result
}

export function useReportNavigation(setParams: (params: URLSearchParams) => void) {
  const [returnTo, setReturnTo] = useState<ReportLocation | undefined>(() =>
    typeof window !== 'undefined' && window.history ? historyReport().returnTo : undefined)
  const pendingScroll = useRef<number | null>(null)
  const pendingDisclosures = useRef<boolean[] | undefined>(undefined)
  const disclosures = () => Array.from(document.querySelectorAll<HTMLDetailsElement>('main details')).map((element) => element.open)

  const navigate = (params: URLSearchParams, drillDown = false, restore?: ReportLocation, presentationOnly = false) => {
    const previous = historyReport()
    const source: ReportLocation = { search: `?${reportParams(new URLSearchParams(window.location.search))}`, scroll: window.scrollY, disclosures: disclosures(),
      riderEvidence: previous.riderEvidence, circuitHistory: previous.circuitHistory, timingEvidence: previous.timingEvidence, q2Evidence: previous.q2Evidence,
      sourceEvidence: previous.sourceEvidence, chartPoints: previous.chartPoints, returnTo: previous.returnTo }
    // A language change is a history entry, not a new analysis scope.
    if (presentationOnly) restore = reportLanguage(source, selectedLanguage(params))
    window.history.replaceState({ ...window.history.state, paddock: { ...previous, scroll: source.scroll, disclosures: source.disclosures } }, '')
    const nextReturn = restore != null ? restore.returnTo : drillDown ? source : previous.returnTo
    window.history.pushState({ paddock: { scroll: restore?.scroll ?? window.scrollY, disclosures: restore?.disclosures,
      riderEvidence: restore?.riderEvidence, circuitHistory: restore?.circuitHistory, timingEvidence: restore?.timingEvidence,
      q2Evidence: restore?.q2Evidence, sourceEvidence: restore?.sourceEvidence, chartPoints: restore?.chartPoints, returnTo: nextReturn } }, '',
      `${window.location.pathname}?${params}`)
    window.dispatchEvent(new Event('paddock-report-navigation'))
    setReturnTo(nextReturn)
    pendingScroll.current = restore?.scroll ?? (drillDown ? 0 : null)
    pendingDisclosures.current = restore?.disclosures
    setParams(params)
  }

  useEffect(() => {
    const previousRestoration = window.history.scrollRestoration
    window.history.scrollRestoration = 'manual'
    const pop = () => {
      const state = historyReport()
      pendingScroll.current = state.scroll ?? 0
      pendingDisclosures.current = state.disclosures
      setReturnTo(state.returnTo)
      setParams(new URLSearchParams(window.location.search))
    }
    const save = () => window.history.replaceState({
      ...window.history.state, paddock: { ...historyReport(), scroll: window.scrollY, disclosures: disclosures() },
    }, '')
    window.addEventListener('popstate', pop)
    window.addEventListener('pagehide', save)
    window.addEventListener('scroll', save, { passive: true })
    return () => {
      window.history.scrollRestoration = previousRestoration
      window.removeEventListener('popstate', pop)
      window.removeEventListener('pagehide', save)
      window.removeEventListener('scroll', save)
    }
  }, [setParams])

  useEffect(() => {
    const restore = () => {
      const scroll = pendingScroll.current
      if (scroll == null) return
      if (document.querySelector('main [role="status"] .spinner, main .loading')) return
      if (pendingDisclosures.current) {
        document.querySelectorAll<HTMLDetailsElement>('main details').forEach((element, index) => {
          const open = pendingDisclosures.current?.[index]
          if (open != null) element.open = open
        })
        pendingDisclosures.current = undefined
      }
      if (document.documentElement.scrollHeight - window.innerHeight < scroll) return
      window.scrollTo(0, scroll)
      pendingScroll.current = null
    }
    const observer = new MutationObserver(restore)
    observer.observe(document.body, { childList: true, subtree: true })
    const frame = window.requestAnimationFrame(restore)
    const timeout = window.setTimeout(() => {
      if (pendingScroll.current != null) window.scrollTo(0, pendingScroll.current)
      pendingScroll.current = null
    }, 10000)
    return () => {
      observer.disconnect()
      window.cancelAnimationFrame(frame)
      window.clearTimeout(timeout)
    }
  })

  const followLink = (event: MouseEvent<HTMLElement>) => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
    const anchor = event.target instanceof Element ? event.target.closest('a') : null
    if (!anchor || anchor.target || anchor.hasAttribute('download')) return
    const url = new URL(anchor.href, window.location.href)
    if (url.origin !== window.location.origin || url.pathname !== window.location.pathname || url.hash || !url.searchParams.has('view')) return
    event.preventDefault()
    const isReturn = anchor.hasAttribute('data-return-report')
    navigate(reportParams(url.searchParams), !isReturn, isReturn ? returnTo : undefined)
  }

  const changeLanguage = (language: Language) => {
    navigate(selectionParams(new URLSearchParams(window.location.search), { lang: language }), false, undefined, true)
  }

  return { navigate, followLink, returnTo, changeLanguage }
}
