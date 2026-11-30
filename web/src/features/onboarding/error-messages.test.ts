import { describe, expect, it } from 'vitest'

import { ApiError } from '../../shared/api/http-client'
import { describeError, errorMessages } from './error-messages'

/** Every `Problem(status, "code", ...)` declared by the API, read from its source. */
const apiSources = import.meta.glob<string>('../../../../api/app/**/*.py', {
  query: '?raw',
  import: 'default',
  eager: true,
})
const apiCodes = Object.values(apiSources).flatMap((source) =>
  [...source.matchAll(/Problem\(\s*\d{3},\s*"([a-z_]+)"/g)].map((match) => match[1] ?? ''),
)

describe('errorMessages', () => {
  it('finds the codes in the API source', () => {
    expect(apiCodes).toEqual(expect.arrayContaining(['blurry_image', 'ai_unavailable']))
    expect(new Set(apiCodes).size).toBeGreaterThanOrEqual(11)
  })

  // `rate_limited` is in the contract (technical design, section 6) and arrives with T-20.
  it.each([...new Set([...apiCodes, 'rate_limited'])])('has a message for %s', (code) => {
    expect(Object.keys(errorMessages)).toContain(code)
    const { title, detail } = describeError(new ApiError('Error', { status: 400, code }))

    expect(title).not.toBe('')
    expect(detail).not.toBe('')
    expect(`${title} ${detail}`).not.toContain('_')
  })
})

describe('describeError', () => {
  it.each(['internal_error', 'unknown_code', 'toString', null])(
    'does not claim that nothing was recorded when it is not known: %s',
    (code) => {
      const { detail } = describeError(new ApiError('Error', { code }))

      expect(detail).toContain('podría haberse registrado')
      expect(detail).not.toContain('No se registró')
    },
  )

  it('describes any other error with the generic message', () => {
    expect(describeError(new TypeError('boom'))).toEqual(describeError(new ApiError('Error')))
  })

  it('tells how long to wait when the API says so', () => {
    const error = new ApiError('Error', {
      status: 503,
      code: 'ai_unavailable',
      retryAfterSeconds: 30,
    })

    expect(describeError(error).detail).toContain('Vuelve a intentarlo en 30 segundos.')
  })

  it('uses the singular for one second', () => {
    const error = new ApiError('Error', { code: 'rate_limited', retryAfterSeconds: 1 })

    expect(describeError(error).detail).toContain('Vuelve a intentarlo en 1 segundo.')
  })

  it('does not name a time when the API gives none', () => {
    const { detail } = describeError(new ApiError('Error', { code: 'ai_unavailable' }))

    expect(detail).toContain('Vuelve a intentarlo en unos minutos.')
  })

  it('points to the document when another photo solves the problem', () => {
    expect(describeError(new ApiError('Error', { code: 'blurry_image' })).documentHint).toBe(
      'La imagen está borrosa. Elige otra foto.',
    )
    expect(
      describeError(new ApiError('Error', { code: 'ai_unavailable' })).documentHint,
    ).toBeUndefined()
  })
})
