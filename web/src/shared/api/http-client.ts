const baseUrl: string = import.meta.env.VITE_API_BASE_URL ?? ''

/** Error raised when the API cannot be reached or answers with an unexpected payload. */
export class ApiError extends Error {
  readonly status: number | null

  constructor(message: string, status: number | null = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

/** Absolute URL for an API path, relative to `VITE_API_BASE_URL` or to the current origin. */
export function apiUrl(path: string): string {
  return new URL(path, baseUrl || window.location.origin).toString()
}

/**
 * Typed `fetch`: returns the parsed JSON body, validated by `parse`.
 * `acceptedStatuses` lets a caller treat a non-2xx answer as data (for example, `/health` → 503).
 */
export async function getJson<T>(
  path: string,
  parse: (body: unknown) => T,
  { signal, acceptedStatuses = [] }: { signal?: AbortSignal; acceptedStatuses?: number[] } = {},
): Promise<T> {
  let response: Response
  try {
    response = await fetch(apiUrl(path), { headers: { Accept: 'application/json' }, signal })
  } catch (error) {
    // A cancelled query (TanStack Query aborts on unmount) is not a network failure.
    if (signal?.aborted) throw error
    throw new ApiError('Network error')
  }
  if (!response.ok && !acceptedStatuses.includes(response.status)) {
    throw new ApiError(`Unexpected status ${String(response.status)}`, response.status)
  }
  let body: unknown
  try {
    body = await response.json()
  } catch {
    throw new ApiError('Invalid JSON', response.status)
  }
  return parse(body)
}
