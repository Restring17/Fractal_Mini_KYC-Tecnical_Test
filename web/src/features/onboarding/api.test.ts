import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { server } from '../../test/server'
import {
  buildVerification,
  respondWith,
  respondWithProblem,
  VERIFICATIONS_URL,
} from '../../test/verification'
import { createVerification } from './api'

const submission = {
  email: 'maria.fernandez@correo.com',
  document: new File(['image'], 'dni.jpg', { type: 'image/jpeg' }),
}

describe('createVerification', () => {
  // MSW cannot read this body: jsdom's `File` reaches Node's `Request` empty and without a name.
  it('sends the email and the document as a form and returns the attempt', async () => {
    const fetchSpy = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValue(Response.json(buildVerification(), { status: 201 }))

    await expect(createVerification(submission)).resolves.toEqual(buildVerification())

    const [url, init] = fetchSpy.mock.calls[0] ?? []
    expect(url).toBe(`${window.location.origin}/api/v1/verifications`)
    expect(init?.method).toBe('POST')
    // A `Content-Type` set by hand would have no boundary, and the API could not read the form.
    expect(new Headers(init?.headers).has('Content-Type')).toBe(false)
    expect([...(init?.body as FormData).entries()]).toEqual([
      ['email', submission.email],
      ['document', submission.document],
    ])
  })

  it('accepts null in the fields that could not be read', async () => {
    const verification = buildVerification({
      document: {
        fullName: '',
        dni: '70154892',
        checkDigit: null,
        birthDate: null,
        expiryDate: null,
      },
    })
    server.use(respondWith(verification))

    await expect(createVerification(submission)).resolves.toEqual(verification)
  })

  it('rejects an answer that does not follow the contract', async () => {
    server.use(
      http.post(VERIFICATIONS_URL, () =>
        HttpResponse.json({ ...buildVerification(), status: 'APPROVED' }, { status: 201 }),
      ),
    )

    await expect(createVerification(submission)).rejects.toMatchObject({
      name: 'ApiError',
      code: null,
    })
  })

  it('exposes the code and the invalid fields of a Problem Details answer', async () => {
    server.use(
      respondWithProblem(422, 'validation_error', {
        errors: [{ field: 'email', message: 'The email address is not valid' }],
      }),
    )

    await expect(createVerification(submission)).rejects.toMatchObject({
      status: 422,
      code: 'validation_error',
      invalidFields: ['email'],
      retryAfterSeconds: null,
    })
  })

  it('exposes Retry-After in seconds', async () => {
    server.use(respondWithProblem(503, 'ai_unavailable', { headers: { 'Retry-After': '30' } }))

    await expect(createVerification(submission)).rejects.toMatchObject({
      code: 'ai_unavailable',
      retryAfterSeconds: 30,
    })
  })

  it.each(['Wed, 02 Dec 2026 10:00:00 GMT', '', '-5', '0'])(
    'ignores a Retry-After that is not a positive number of seconds: "%s"',
    async (value) => {
      server.use(respondWithProblem(503, 'ai_unavailable', { headers: { 'Retry-After': value } }))

      await expect(createVerification(submission)).rejects.toMatchObject({
        code: 'ai_unavailable',
        retryAfterSeconds: null,
      })
    },
  )

  it.each([
    ['a proxy error page', () => HttpResponse.html('<h1>Bad gateway</h1>', { status: 502 })],
    ['JSON without a code', () => HttpResponse.json({ message: 'no' }, { status: 502 })],
  ])('has no code when the error is %s', async (_, resolver) => {
    server.use(http.post(VERIFICATIONS_URL, resolver))

    await expect(createVerification(submission)).rejects.toMatchObject({
      name: 'ApiError',
      status: 502,
      code: null,
    })
  })

  it('fails without status or code when the API cannot be reached', async () => {
    server.use(http.post(VERIFICATIONS_URL, () => HttpResponse.error()))

    await expect(createVerification(submission)).rejects.toMatchObject({
      name: 'ApiError',
      status: null,
      code: null,
    })
  })
})
