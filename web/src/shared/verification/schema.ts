import { z } from '../zod'

/** Same values as the API enums. An unknown value is a contract error, not something to guess. */
export const verificationSchema = z.object({
  id: z.string(),
  email: z.string(),
  status: z.enum(['VERIFIED', 'IN_REVIEW', 'REJECTED']),
  reason: z.enum([
    'UNDER_AGE',
    'LOW_SCORE',
    'FLAGGED',
    'SCORE_BELOW_VERIFICATION',
    'MEETS_VERIFICATION',
  ]),
  score: z.number(),
  checks: z.array(
    z.object({
      type: z.enum(['CHECK_DIGIT', 'NAME', 'FACE', 'SHARPNESS']),
      passed: z.boolean(),
      points: z.number(),
      maxPoints: z.number(),
    }),
  ),
  flags: z.array(
    z.enum([
      'EMAIL_MISMATCH',
      'CHECK_DIGIT_MISMATCH',
      'DOCUMENT_EXPIRED',
      'AGE_UNVERIFIABLE',
      'VALIDITY_UNVERIFIABLE',
    ]),
  ),
  // `null` means that the field could not be read.
  document: z.object({
    fullName: z.string(),
    dni: z.string(),
    checkDigit: z.string().nullable(),
    birthDate: z.iso.date().nullable(),
    expiryDate: z.iso.date().nullable(),
  }),
  createdAt: z.iso.datetime({ offset: true }),
})

export type Verification = z.infer<typeof verificationSchema>
export type VerificationStatus = Verification['status']
export type VerificationReason = Verification['reason']
export type VerificationCheck = Verification['checks'][number]
export type VerificationFlag = Verification['flags'][number]
