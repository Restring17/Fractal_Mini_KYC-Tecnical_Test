import { useQuery } from '@tanstack/react-query'

import { ApiError, getJson } from './http-client'

export interface Health {
  status: 'ok' | 'degraded'
  database: 'up' | 'down'
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

export function parseHealth(body: unknown): Health {
  if (
    isRecord(body) &&
    (body.status === 'ok' || body.status === 'degraded') &&
    (body.database === 'up' || body.database === 'down')
  ) {
    return { status: body.status, database: body.database }
  }
  throw new ApiError('Unexpected health payload')
}

export function fetchHealth(signal?: AbortSignal): Promise<Health> {
  return getJson('/health', parseHealth, { signal, acceptedStatuses: [503] })
}

export const healthQueryKey = ['health'] as const

export function useApiHealth() {
  return useQuery({
    queryKey: healthQueryKey,
    queryFn: ({ signal }) => fetchHealth(signal),
    refetchInterval: 30_000,
  })
}
