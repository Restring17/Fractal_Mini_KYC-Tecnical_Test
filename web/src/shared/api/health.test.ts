import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { server } from '../../test/server'
import { fetchHealth, parseHealth } from './health'
import { ApiError, apiUrl } from './http-client'

describe('parseHealth', () => {
  it.each([null, 'ok', {}, { status: 'ok' }, { status: 'up', database: 'up' }])(
    'rejects an unexpected payload: %j',
    (body) => {
      expect(() => parseHealth(body)).toThrow(ApiError)
    },
  )
})

describe('fetchHealth', () => {
  it('returns the health of a healthy API', async () => {
    await expect(fetchHealth()).resolves.toEqual({ status: 'ok', database: 'up' })
  })

  it('treats 503 as data, not as an error', async () => {
    server.use(
      http.get('*/health', () =>
        HttpResponse.json({ status: 'degraded', database: 'down' }, { status: 503 }),
      ),
    )

    await expect(fetchHealth()).resolves.toEqual({ status: 'degraded', database: 'down' })
  })

  it('fails with the status on any other error answer', async () => {
    server.use(http.get('*/health', () => new HttpResponse(null, { status: 500 })))

    await expect(fetchHealth()).rejects.toMatchObject({ name: 'ApiError', status: 500 })
  })

  it('fails when the body is not JSON', async () => {
    server.use(http.get('*/health', () => HttpResponse.text('<html>')))

    await expect(fetchHealth()).rejects.toThrow('Invalid JSON')
  })

  it('fails with a network error when the API cannot be reached', async () => {
    server.use(http.get('*/health', () => HttpResponse.error()))

    await expect(fetchHealth()).rejects.toThrow('Network error')
  })

  it('propagates an abort instead of reporting a network error', async () => {
    const controller = new AbortController()
    controller.abort()

    await expect(fetchHealth(controller.signal)).rejects.toMatchObject({ name: 'AbortError' })
  })
})

describe('apiUrl', () => {
  it('resolves paths against the current origin when no base URL is set', () => {
    expect(apiUrl('/health')).toBe(`${window.location.origin}/health`)
  })
})
