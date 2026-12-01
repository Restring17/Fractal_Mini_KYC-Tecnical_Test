import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { ApiError } from '../../shared/api/http-client'
import {
  ATTEMPT_URL,
  buildDetail,
  buildPage,
  buildSummary,
  listHandler,
  problem,
} from '../../test/attempts'
import { server } from '../../test/server'
import { fetchAttempt, fetchAttempts, shouldRetry } from './api'

describe('fetchAttempts', () => {
  it('sends only the page when there are no filters', async () => {
    const page = buildPage([buildSummary()])
    const { handler, queries } = listHandler(() => HttpResponse.json(page))
    server.use(handler)

    await expect(fetchAttempts({ status: null, search: '', page: 1 })).resolves.toEqual(page)

    // An empty `status` or `q` would be a 422.
    expect(queries).toEqual([{ page: '1' }])
  })

  it('sends the filters, with special characters escaped', async () => {
    const { handler, queries } = listHandler(() => HttpResponse.json(buildPage([])))
    server.use(handler)

    await fetchAttempts({ status: 'REJECTED', search: 'ana+kyc@correo.com', page: 3 })

    expect(queries).toEqual([{ status: 'REJECTED', q: 'ana+kyc@correo.com', page: '3' }])
  })

  it.each([
    ['an unknown status', { ...buildPage([]), items: [{ ...buildSummary(), status: 'APPROVED' }] }],
    ['no total', { items: [], page: 1, pageSize: 20 }],
  ])('rejects an answer with %s', async (_, body) => {
    server.use(listHandler(() => HttpResponse.json(body)).handler)

    await expect(
      fetchAttempts({ status: null, search: '', page: 1 }),
    ).rejects.toBeInstanceOf(ApiError)
  })
})

describe('fetchAttempt', () => {
  it('returns the attempt with the other ones of the customer', async () => {
    const detail = buildDetail({ otherAttempts: [buildSummary({ id: 'other' })] })
    const ids: unknown[] = []
    server.use(
      http.get(ATTEMPT_URL, ({ params }) => {
        ids.push(params.id)
        return HttpResponse.json(detail)
      }),
    )

    await expect(fetchAttempt(detail.id)).resolves.toEqual(detail)
    expect(ids).toEqual([detail.id])
  })

  it('rejects an answer without the other attempts', async () => {
    server.use(
      http.get(ATTEMPT_URL, () => HttpResponse.json({ ...buildDetail(), otherAttempts: undefined })),
    )

    await expect(fetchAttempt('id')).rejects.toBeInstanceOf(ApiError)
  })

  it('keeps the code of the error', async () => {
    server.use(http.get(ATTEMPT_URL, () => problem(404, 'not_found')))

    await expect(fetchAttempt('id')).rejects.toMatchObject({ status: 404, code: 'not_found' })
  })
})

describe('shouldRetry', () => {
  it.each([
    ['a network failure', new ApiError('Network error'), true],
    ['a server error', new ApiError('Error', { status: 500 }), true],
    ['an invalid search', new ApiError('Error', { status: 422 }), false],
    ['an unknown attempt', new ApiError('Error', { status: 404 }), false],
    ['any other error', new Error('Bug'), false],
  ])('after %s', (_, error, expected) => {
    expect(shouldRetry(0, error)).toBe(expected)
    expect(shouldRetry(1, error)).toBe(false)
  })
})
