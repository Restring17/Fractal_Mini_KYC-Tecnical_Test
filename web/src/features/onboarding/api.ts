import { useMutation } from '@tanstack/react-query'

import { ApiError, postForm } from '../../shared/api/http-client'
import { verificationSchema, type Verification } from '../../shared/verification/schema'

export interface Submission {
  email: string
  document: File
}

function parseVerification(body: unknown): Verification {
  const result = verificationSchema.safeParse(body)
  if (!result.success) throw new ApiError('Unexpected verification payload')
  return result.data
}

export function createVerification({ email, document }: Submission): Promise<Verification> {
  const body = new FormData()
  body.append('email', email)
  body.append('document', document)
  return postForm('/api/v1/verifications', body, parseVerification)
}

export function useCreateVerification() {
  return useMutation({
    mutationFn: createVerification,
    // By default, TanStack Query pauses a mutation while offline and sends it later on its own.
    networkMode: 'always',
    // The cache would keep the email and the photo for five minutes after leaving the view.
    gcTime: 0,
  })
}
