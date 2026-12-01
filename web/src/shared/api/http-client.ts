import { z } from '../zod'

const baseUrl: string = import.meta.env.VITE_API_BASE_URL ?? ''

/** What the client needs from a Problem Details body. The texts are in English, so they are unused. */
const problemSchema = z.object({
  code: z.string(),
  errors: z.array(z.object({ field: z.string() })).nullish(),
})

interface ApiErrorDetails {
  status?: number | null
  code?: string | null
  invalidFields?: string[]
  retryAfterSeconds?: number | null
}

/** Error raised when the API cannot be reached, rejects the request or answers unexpectedly. */
export class ApiError extends Error {
  readonly status: number | null
  /** Stable code of the Problem Details answer, or `null` if there was none. */
  readonly code: string | null
  readonly invalidFields: string[]
  readonly retryAfterSeconds: number | null

  constructor(
    message: string,
    { status = null, code = null, invalidFields = [], retryAfterSeconds = null }: ApiErrorDetails = {},
  ) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.invalidFields = invalidFields
    this.retryAfterSeconds = retryAfterSeconds
  }
}

/** Absolute URL for an API path, relative to `VITE_API_BASE_URL` or to the current origin. */
export function apiUrl(path: string): string {
  return new URL(path, baseUrl || window.location.origin).toString()
}

type Parse<T> = (body: unknown) => T

/** Plain headers only, so that `Accept` can be added to them. */
interface JsonRequestInit extends RequestInit {
  headers?: Record<string, string>
}

/**
 * Typed `fetch`: returns the parsed JSON body, validated by `parse`.
 * `acceptedStatuses` lets a caller treat a non-2xx answer as data (for example, `/health` → 503).
 */
export function getJson<T>(
  path: string,
  parse: Parse<T>,
  { signal, acceptedStatuses }: { signal?: AbortSignal; acceptedStatuses?: number[] } = {},
): Promise<T> {
  return requestJson(path, parse, { signal }, acceptedStatuses)
}

/** Sends a multipart form. The browser sets its `Content-Type`, with the boundary. */
export function postForm<T>(path: string, body: FormData, parse: Parse<T>): Promise<T> {
  return requestJson(path, parse, { method: 'POST', body })
}

/** Sends `body` as JSON. From another origin, the browser asks with a CORS preflight first. */
export function postJson<T>(
  path: string,
  body: unknown,
  parse: Parse<T>,
  { signal }: { signal?: AbortSignal } = {},
): Promise<T> {
  return requestJson(path, parse, {
    method: 'POST',
    body: JSON.stringify(body),
    headers: { 'Content-Type': 'application/json' },
    signal,
  })
}

async function requestJson<T>(
  path: string,
  parse: Parse<T>,
  init: JsonRequestInit,
  acceptedStatuses: number[] = [],
): Promise<T> {
  let response: Response
  try {
    response = await fetch(apiUrl(path), {
      ...init,
      headers: { ...init.headers, Accept: 'application/json' },
    })
  } catch (error) {
    // A cancelled query (TanStack Query aborts on unmount) is not a network failure.
    if (init.signal?.aborted) throw error
    throw new ApiError('Network error')
  }
  if (!response.ok && !acceptedStatuses.includes(response.status)) {
    throw await problemError(response)
  }
  let body: unknown
  try {
    body = await response.json()
  } catch {
    throw new ApiError('Invalid JSON', { status: response.status })
  }
  return parse(body)
}

async function problemError(response: Response): Promise<ApiError> {
  // A proxy can answer with HTML, so the body may not be a Problem Details.
  const body: unknown = await response.json().catch(() => null)
  const problem = problemSchema.safeParse(body).data
  return new ApiError(`Unexpected status ${String(response.status)}`, {
    status: response.status,
    code: problem?.code,
    invalidFields: problem?.errors?.map((error) => error.field),
    retryAfterSeconds: parseRetryAfter(response.headers.get('Retry-After')),
  })
}

/** Only the seconds form: the API never sends a date. */
function parseRetryAfter(value: string | null): number | null {
  const seconds = Number(value)
  return Number.isInteger(seconds) && seconds > 0 ? seconds : null
}
