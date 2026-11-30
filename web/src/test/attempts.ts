import { http, HttpResponse } from 'msw'

import type {
  AttemptDetail,
  AttemptPage,
  AttemptSummary,
} from '../shared/verification/schema'
import { buildVerification, VERIFICATIONS_URL } from './verification'

export const ATTEMPT_URL = `${VERIFICATIONS_URL}/:id`

/** The 65-point attempt of the mockup. Tests override only what they check. */
export function buildSummary(overrides: Partial<AttemptSummary> = {}): AttemptSummary {
  return {
    id: '7c9e6679-7425-40de-944b-e07fc1f90ae7',
    createdAt: '2026-11-29T15:42:10.250000Z',
    email: 'maria.fernandez@correo.com',
    fullName: 'María Fernández Torres',
    dni: '70154892',
    score: 65,
    status: 'IN_REVIEW',
    flagCount: 1,
    ...overrides,
  }
}

/** `count` attempts with different IDs, names and DNIs. */
export function buildSummaries(count: number, first = 1): AttemptSummary[] {
  return Array.from({ length: count }, (_, index) => {
    const number = String(first + index)
    return buildSummary({
      id: `00000000-0000-4000-8000-${number.padStart(12, '0')}`,
      fullName: `Cliente ${number}`,
      dni: number.padStart(8, '7'),
    })
  })
}

export function buildPage(
  items: AttemptSummary[],
  { page = 1, total = items.length }: { page?: number; total?: number } = {},
): AttemptPage {
  return { items, page, pageSize: 20, total }
}

export function buildDetail(overrides: Partial<AttemptDetail> = {}): AttemptDetail {
  const { id, createdAt, score, status } = buildSummary()
  return {
    ...buildVerification({ id, createdAt, score, status, reason: 'FLAGGED' }),
    flags: ['CHECK_DIGIT_MISMATCH'],
    otherAttempts: [],
    ...overrides,
  }
}

/** Answers the list with `answer`, and returns the query of each request. */
export function listHandler(answer: (query: URLSearchParams) => Response | Promise<Response>) {
  const queries: Record<string, string>[] = []
  const handler = http.get(VERIFICATIONS_URL, ({ request }) => {
    const query = new URL(request.url).searchParams
    queries.push(Object.fromEntries(query))
    return answer(query)
  })
  return { handler, queries }
}

export function problem(status: number, code: string, fields: string[] = []) {
  return HttpResponse.json(
    {
      type: 'about:blank',
      title: 'Title',
      status,
      detail: 'English detail.',
      code,
      errors: fields.map((field) => ({ field, message: 'English message.' })),
    },
    { status, headers: { 'Content-Type': 'application/problem+json' } },
  )
}
