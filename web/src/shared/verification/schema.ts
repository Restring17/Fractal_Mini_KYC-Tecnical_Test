import { z } from '../zod'

const statusSchema = z.enum(['VERIFIED', 'IN_REVIEW', 'REJECTED'])
const dateTimeSchema = z.iso.datetime({ offset: true })

/** Same values as the API enums. An unknown value is a contract error, not something to guess. */
export const verificationSchema = z.object({
  id: z.string(),
  email: z.string(),
  status: statusSchema,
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
  createdAt: dateTimeSchema,
})

/** An attempt in the operator's list. */
const attemptSummarySchema = z.object({
  id: z.string(),
  createdAt: dateTimeSchema,
  email: z.string(),
  fullName: z.string(),
  dni: z.string(),
  score: z.number(),
  status: statusSchema,
  flagCount: z.number(),
})

export const attemptPageSchema = z.object({
  items: z.array(attemptSummarySchema),
  page: z.number(),
  pageSize: z.number(),
  total: z.number(),
})

export const attemptDetailSchema = verificationSchema.extend({
  otherAttempts: z.array(attemptSummarySchema),
})

export type AttemptSummary = z.infer<typeof attemptSummarySchema>
export type AttemptPage = z.infer<typeof attemptPageSchema>
export type AttemptDetail = z.infer<typeof attemptDetailSchema>
export type Verification = z.infer<typeof verificationSchema>
export type VerificationStatus = z.infer<typeof statusSchema>
export type VerificationReason = Verification['reason']
export type VerificationCheck = Verification['checks'][number]
export type VerificationFlag = Verification['flags'][number]
