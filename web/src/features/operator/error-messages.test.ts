import { describe, expect, it } from 'vitest'

import { ApiError } from '../../shared/api/http-client'
import { describeLoadError } from './error-messages'

describe('describeLoadError', () => {
  it.each([
    ['validation_error', /consulta no es válida/],
    ['not_found', /no existe/],
    ['internal_error', /problema en el servicio/],
  ])('has a message for %s', (code, message) => {
    expect(describeLoadError(new ApiError('Error', { status: 400, code }))).toMatch(message)
  })

  it.each([
    new ApiError('Network error'),
    new ApiError('Error', { status: 502, code: 'toString' }),
    new Error('Bug'),
  ])('describes any other error with the generic message: %s', (error) => {
    expect(describeLoadError(error)).toMatch(/Revisa tu conexión/)
  })
})
