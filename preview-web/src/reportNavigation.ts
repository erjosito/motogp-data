import { useEffect, useRef, useState } from 'react'
import type { MouseEvent } from 'react'
import { reportParams } from './selection'
import { savedEvidence } from './drillDown'
import type { SavedEvidence } from './drillDown'

interface ReportLocation {
  search: string
  scroll: number
  disclosures?: boolean[]
  riderEvidence?: SavedEvidence
}

interface ReportHistory {
  scroll?: number
  returnTo?: ReportLocation
  disclosures?: boolean[]
  riderEvidence?: SavedEvidence
}

function historyReport(): ReportHistory {
  const state: unknown = window.history.state?.paddock
  if (!state || typeof state !== 'object') return {}
  const result: ReportHistory = {}
  if ('riderEvidence' in state) result.riderEvidence = savedEvidence(state.riderEvidence)
  if ('disclosures' in state && Array.isArray(state.disclosures) && state.disclosures.every((value) => typeof value === 'boolean')) {
    result.disclosures = state.disclosures
  }
  if ('scroll' in state && typeof state.scroll === 'number' && Number.isFinite(state.scroll)) {
    result.scroll = Math.max(0, state.scroll)
  }
  if ('returnTo' in state && state.returnTo && typeof state.returnTo === 'object') {
    const source = state.returnTo
    if ('search' in source && typeof source.search === 'string' && source.search.startsWith('?') &&
        'scroll' in source && typeof source.scroll === 'number' && Number.isFinite(source.scroll)) {
      result.returnTo = { search: `?${reportParams(new URLSearchParams(source.search))}`, scroll: Math.max(0, source.scroll) }
      if ('riderEvidence' in source) result.returnTo.riderEvidence = savedEvidence(source.riderEvidence)
      if ('disclosures' in source && Array.isArray(source.disclosures) && source.disclosures.every((value) => typeof value === 'boolean')) {
        result.returnTo.disclosures = source.disclosures
      }
    }
  }
  return result
}

export function useReportNavigation(setParams: (params: URLSearchParams) => void) {
  const [returnTo, setReturnTo] = useState<ReportLocation | undefined>(() =>
    typeof window !== 'undefined' && window.history ? historyReport().returnTo : undefined)
  const pendingScroll = useRef<number | null>(null)
  const pendingDisclosures = useRef<boolean[] | undefined>(undefined)
  const disclosures = () => Array.from(document.querySelectorAll<HTMLDetailsElement>('main details')).map((element) => element.open)

  const navigate = (params: URLSearchParams, drillDown = false, restore?: ReportLocation) => {
    const previous = historyReport()
    const source = { search: `?${reportParams(new URLSearchParams(window.location.search))}`, scroll: window.scrollY, disclosures: disclosures(), riderEvidence: previous.riderEvidence }
    window.history.replaceState({ ...window.history.state, paddock: { ...previous, scroll: source.scroll, disclosures: source.disclosures } }, '')
    const nextReturn = restore != null ? undefined : drillDown ? source : previous.returnTo
    window.history.pushState({ paddock: { scroll: restore?.scroll ?? window.scrollY, disclosures: restore?.disclosures, riderEvidence: restore?.riderEvidence, returnTo: nextReturn } }, '',
      `${window.location.pathname}?${params}`)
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

  return { navigate, followLink, returnTo }
}
