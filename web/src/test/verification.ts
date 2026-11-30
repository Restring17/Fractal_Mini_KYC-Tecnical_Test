import { http, HttpResponse } from 'msw'

import type { Verification } from '../shared/verification/schema'

export const VERIFICATIONS_URL = '*/api/v1/verifications'

/** The 100-point attempt of the mockup. Tests override only what they check. */
export function buildVerification(overrides: Partial<Verification> = {}): Verification {
  return {
    id: '0f8fad5b-d9cb-469f-a165-70867728950e',
    email: 'maria.fernandez@correo.com',
    status: 'VERIFIED',
    reason: 'MEETS_VERIFICATION',
    score: 100,
    checks: [
      { type: 'CHECK_DIGIT', passed: true, points: 35, maxPoints: 35 },
      { type: 'NAME', passed: true, points: 30, maxPoints: 30 },
      { type: 'FACE', passed: true, points: 20, maxPoints: 20 },
      { type: 'SHARPNESS', passed: true, points: 15, maxPoints: 15 },
    ],
    flags: [],
    document: {
      fullName: 'María Fernández Torres',
      dni: '70154892',
      checkDigit: '8',
      birthDate: '1994-05-14',
      expiryDate: '2031-08-20',
    },
    createdAt: '2026-11-29T15:42:10.250000Z',
    ...overrides,
  }
}

export function respondWith(verification: Verification) {
  return http.post(VERIFICATIONS_URL, () => HttpResponse.json(verification, { status: 201 }))
}

/** A Problem Details answer, with the same shape as the API's. */
export function respondWithProblem(
  status: number,
  code: string,
  { errors, headers }: { errors?: { field: string; message: string }[]; headers?: Record<string, string> } = {},
) {
  return http.post(VERIFICATIONS_URL, () =>
    HttpResponse.json(
      { type: 'about:blank', title: 'Title', status, detail: 'English detail.', code, errors },
      { status, headers: { ...headers, 'Content-Type': 'application/problem+json' } },
    ),
  )
}
