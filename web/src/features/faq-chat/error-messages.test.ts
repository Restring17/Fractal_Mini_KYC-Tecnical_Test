import { describe, expect, it } from 'vitest'

import { ApiError } from '../../shared/api/http-client'
import { describeChatError } from './error-messages'

const generic = describeChatError(new ApiError('Network error'))

describe('describeChatError', () => {
  // The codes that `POST /faq/questions` declares.
  it.each(['validation_error', 'request_error', 'rate_limited', 'ai_unavailable', 'internal_error'])(
    'has its own message for %s',
    (code) => {
      const { title, detail } = describeChatError(new ApiError('Error', { code }))

      expect(title).not.toBe(generic.title)
      expect(detail).not.toBe('')
      // The messages of the form talk about what was recorded, and a question records nothing.
      expect(`${title} ${detail}`).not.toMatch(/_|registr/)
    },
  )

  it.each([
    ['an unknown code', new ApiError('Error', { code: 'unknown_code' })],
    ['an inherited property', new ApiError('Error', { code: 'toString' })],
    ['another error', new TypeError('boom')],
  ])('uses the generic message for %s', (_, error) => {
    expect(describeChatError(error)).toEqual(generic)
  })

  it('says that the assistant is unavailable and when to try again', () => {
    const error = new ApiError('Error', { code: 'ai_unavailable', retryAfterSeconds: 30 })

    expect(describeChatError(error)).toEqual({
      title: 'El asistente no está disponible',
      detail: 'Vuelve a intentarlo en 30 segundos.',
    })
  })

  it('says when to try again after too many questions', () => {
    const error = new ApiError('Error', { code: 'rate_limited', retryAfterSeconds: 1 })

    expect(describeChatError(error).detail).toBe('Vuelve a intentarlo en 1 segundo.')
  })

  it('names no time when the API gives none', () => {
    const { detail } = describeChatError(new ApiError('Error', { code: 'ai_unavailable' }))

    expect(detail).toBe('Vuelve a intentarlo en unos minutos.')
  })
})
