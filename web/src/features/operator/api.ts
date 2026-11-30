import { useQuery } from '@tanstack/react-query'

import { ApiError, getJson } from '../../shared/api/http-client'
import {
  attemptDetailSchema,
  attemptPageSchema,
  type AttemptDetail,
  type AttemptPage,
  type VerificationStatus,
} from '../../shared/verification/schema'

const PATH = '/api/v1/verifications'

export interface AttemptFilters {
  status: VerificationStatus | null
  /** A whole DNI or email, or empty. */
  search: string
}

interface AttemptQuery extends AttemptFilters {
  page: number
}

function parsePage(body: unknown): AttemptPage {
  const result = attemptPageSchema.safeParse(body)
  if (!result.success) throw new ApiError('Unexpected attempt page payload')
  return result.data
}

function parseDetail(body: unknown): AttemptDetail {
  const result = attemptDetailSchema.safeParse(body)
  if (!result.success) throw new ApiError('Unexpected attempt payload')
  return result.data
}

export function fetchAttempts(
  { status, search, page }: AttemptQuery,
  signal?: AbortSignal,
): Promise<AttemptPage> {
  // The API rejects an empty `status` or `q`.
  const query = new URLSearchParams({ page: String(page) })
  if (status) query.set('status', status)
  if (search) query.set('q', search)
  return getJson(`${PATH}?${query.toString()}`, parsePage, { signal })
}

export function fetchAttempt(id: string, signal?: AbortSignal): Promise<AttemptDetail> {
  return getJson(`${PATH}/${encodeURIComponent(id)}`, parseDetail, { signal })
}

/** Once, and only when the same request could work: not after a `4xx`. */
export function shouldRetry(failureCount: number, error: Error): boolean {
  return (
    failureCount < 1 && error instanceof ApiError && (error.status === null || error.status >= 500)
  )
}

const queryOptions = {
  // Personal data: it leaves the cache when it is not on screen, so it is always asked for again.
  gcTime: 0,
  retry: shouldRetry,
  // By default, TanStack Query would wait for the connection instead of showing an error.
  networkMode: 'always',
} as const

export function useAttempts({ status, search }: AttemptFilters, page: number) {
  return useQuery({
    ...queryOptions,
    queryKey: ['attempts', status, search, page] as const,
    queryFn: ({ signal }) => fetchAttempts({ status, search, page }, signal),
    // Keeps the rows while another page loads, but never the ones of other filters.
    placeholderData: (previous, previousQuery) => {
      const [, previousStatus, previousSearch] = previousQuery?.queryKey ?? []
      return previousStatus === status && previousSearch === search ? previous : undefined
    },
  })
}

export function useAttempt(id: string) {
  return useQuery({
    ...queryOptions,
    queryKey: ['attempt', id] as const,
    queryFn: ({ signal }) => fetchAttempt(id, signal),
  })
}
