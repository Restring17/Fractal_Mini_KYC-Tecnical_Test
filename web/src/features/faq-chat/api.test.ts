import { http, HttpResponse } from 'msw'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { answerWith, buildAnswer, QUESTIONS_URL } from '../../test/faq'
import { server } from '../../test/server'
import { askQuestion } from './api'

afterEach(() => {
  vi.useRealTimers()
})

/** Like the real `fetch`: pending until the signal is aborted. */
function rejectOnAbort(signal: AbortSignal | null | undefined) {
  return new Promise<never>((_, reject) => {
    signal?.addEventListener('abort', () => {
      reject(new DOMException('Aborted', 'AbortError'))
    })
  })
}

describe('askQuestion', () => {
  it('sends only the question, as JSON, and returns the answer', async () => {
    let headers = new Headers()
    const bodies: unknown[] = []
    server.use(
      http.post(QUESTIONS_URL, async ({ request }) => {
        headers = request.headers
        bodies.push(await request.json())
        return HttpResponse.json(buildAnswer())
      }),
    )

    await expect(askQuestion('¿Qué "foto" subo?')).resolves.toEqual(buildAnswer())

    expect(headers.get('Content-Type')).toBe('application/json')
    expect(headers.get('Accept')).toBe('application/json')
    expect(bodies).toEqual([{ question: '¿Qué "foto" subo?' }])
  })

  it('accepts an answer without information or sources', async () => {
    const answer = buildAnswer({ answered: false, answer: 'No tengo esa información.', sources: [] })
    server.use(answerWith(answer).handler)

    await expect(askQuestion('¿Puedo votar?')).resolves.toEqual(answer)
  })

  it.each([
    ['no sources', { answered: true, answer: 'Sí.' }],
    ['a source without its question', { ...buildAnswer(), sources: [{ id: 'photo-size' }] }],
    ['no answer', { answered: false, sources: [] }],
  ])('rejects a payload with %s', async (_, body) => {
    server.use(http.post(QUESTIONS_URL, () => HttpResponse.json(body)))

    await expect(askQuestion('Hola')).rejects.toMatchObject({ name: 'ApiError', code: null })
  })

  it('keeps the code and the wait of an API error', async () => {
    server.use(
      http.post(QUESTIONS_URL, () =>
        HttpResponse.json({ code: 'rate_limited' }, { status: 429, headers: { 'Retry-After': '12' } }),
      ),
    )

    await expect(askQuestion('Hola')).rejects.toMatchObject({
      status: 429,
      code: 'rate_limited',
      retryAfterSeconds: 12,
    })
  })

  it.each([
    ['the API does not answer', (signal?: AbortSignal | null) => rejectOnAbort(signal)],
    [
      'the body does not arrive',
      (signal?: AbortSignal | null) => {
        const response = new Response()
        response.json = () => rejectOnAbort(signal)
        return Promise.resolve(response)
      },
    ],
  ])('stops after 20 seconds as unavailable when %s', async (_, respond) => {
    vi.useFakeTimers()
    vi.spyOn(globalThis, 'fetch').mockImplementation((_input, init) => respond(init?.signal))
    const onError = vi.fn()
    const request = askQuestion('Hola').catch(onError)

    await vi.advanceTimersByTimeAsync(19_999)
    expect(onError).not.toHaveBeenCalled()

    await vi.advanceTimersByTimeAsync(1)
    await request
    expect(onError).toHaveBeenCalledWith(
      expect.objectContaining({ name: 'ApiError', code: 'ai_unavailable' }),
    )
  })

  it.each([
    ['an answer', () => Promise.resolve(Response.json(buildAnswer()))],
    ['a network error', () => Promise.reject(new TypeError('Failed to fetch'))],
  ])('leaves no timer running after %s', async (_, respond) => {
    vi.useFakeTimers()
    vi.spyOn(globalThis, 'fetch').mockImplementation(respond)

    await askQuestion('Hola').catch(() => undefined)

    expect(vi.getTimerCount()).toBe(0)
  })
})
