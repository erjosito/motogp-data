import { describe, expect, it, vi } from 'vitest'
import { apiLanguagePath, readResponse } from './api'

describe('localized API requests', () => {
  it('retains canonical scope and English compatibility while selecting the request language', () => {
    const path = '/api/sessions/exact-original/analysis?category=lightweight&riders=&exclude_pit=0'
    expect(apiLanguagePath(path, 'en')).toBe(path)
    for (const language of ['es', 'it'] as const) {
      const request = new URL(apiLanguagePath(path, language), 'https://paddock.invalid')
      expect(request.pathname).toBe('/api/sessions/exact-original/analysis')
      expect([...request.searchParams]).toEqual([
        ['category', 'lightweight'], ['riders', ''], ['exclude_pit', '0'], ['lang', language],
      ])
    }
    expect(apiLanguagePath(`${path}&lang=es`, 'it')).toBe(`${path}&lang=it`)
  })

  it('preserves authored server errors and localizes structured validation failures', async () => {
    await expect(readResponse(new Response(JSON.stringify({ detail: 'Piloto no encontrado.' }), { status: 404 }), 'es'))
      .rejects.toThrow('Piloto no encontrado.')
    await expect(readResponse(new Response(JSON.stringify({ detail: [{ msg: 'Field required' }] }), { status: 422 }), 'it'))
      .rejects.toThrow('La richiesta non è riuscita (422). Riprova.')
    await expect(readResponse(new Response('', { status: 503 }), 'es')).rejects.toThrow('Vuelve a intentarlo')
  })

  it('keeps HTTP status and logs a malformed error body instead of reporting a network failure', async () => {
    const diagnostic = vi.spyOn(console, 'error').mockImplementation(() => {})
    try {
      await expect(readResponse(new Response('<html>Unavailable</html>', { status: 503 }), 'it'))
        .rejects.toThrow('503')
      expect(diagnostic).toHaveBeenCalledWith('Invalid Paddock error response', 503, expect.any(Error))
    } finally {
      diagnostic.mockRestore()
    }
  })
})
