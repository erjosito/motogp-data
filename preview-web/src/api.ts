import { useCallback, useEffect, useState } from 'react'
import { appPath } from './paths'
import { localizer, useI18n, type Language } from './i18n'

export function apiLanguagePath(url: string, language: Language) {
  const request = new URL(url, 'https://paddock.invalid')
  if (language === 'en') request.searchParams.delete('lang')
  else request.searchParams.set('lang', language)
  return `${request.pathname}${request.search}`
}

class ResponseFailure extends Error {}

export async function readResponse<T>(response: Response, language: Language): Promise<T> {
  if (response.ok) return response.json() as Promise<T>
  const { t } = localizer(language)
  let message = t('The request failed ({status}). Please retry.', { status: response.status })
  const text = await response.text()
  if (text) {
    try {
      const body: unknown = JSON.parse(text)
      if (typeof body === 'object' && body !== null && 'detail' in body && typeof body.detail === 'string') {
        message = body.detail
      }
    } catch (error) {
      console.error('Invalid Paddock error response', response.status, error)
    }
  }
  throw new ResponseFailure(message)
}

export function useResource<T>(url: string | null, languageOverride?: Language) {
  const contextLanguage = useI18n().language
  const language = languageOverride ?? contextLanguage
  const [attempt, setAttempt] = useState(0)
  const key = `${url}:${language}:${attempt}`
  const [state, setState] = useState<{
    key: string | null; url: string | null; language: Language; data: T | null; error: string | null; loading: boolean
  }>({ key: null, url: null, language, data: null, error: null, loading: false })
  const retry = useCallback(() => setAttempt((value) => value + 1), [])

  useEffect(() => {
    if (!url) return
    const { t } = localizer(language)
    const controller = new AbortController()
    fetch(appPath(apiLanguagePath(url, language)), { signal: controller.signal, cache: 'no-store' })
      .then((response) => readResponse<T>(response, language))
      .then((data) => {
        if (!controller.signal.aborted) setState({ key, url, language, data, error: null, loading: false })
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        console.error('Paddock data request failed', url, error)
        setState({
          key, url, language, data: null, loading: false,
          error: error instanceof ResponseFailure ? error.message : t('The data service could not be reached.'),
        })
      })
    return () => controller.abort()
  }, [url, key, language])

  return {
    ...(state.key === key ? state : { key,
      data: state.url === url && state.language !== language ? state.data : null,
      error: null, loading: Boolean(url) }),
    retry,
  }
}
