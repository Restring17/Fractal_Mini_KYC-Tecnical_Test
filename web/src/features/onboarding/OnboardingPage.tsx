import { zodResolver } from '@hookform/resolvers/zod'
import { useRef } from 'react'
import { useForm, useWatch } from 'react-hook-form'

import { ApiError } from '../../shared/api/http-client'
import { useCreateVerification, type Submission } from './api'
import { describeError } from './error-messages'
import { EmptyPanel, ErrorPanel, PendingPanel, VerificationPanel } from './ResultPanel'
import { isAcceptedDocument, submissionSchema } from './submission-schema'
import { SubmissionForm, type SubmissionValues } from './SubmissionForm'

/** Customer view (UC-01). */
export function OnboardingPage() {
  const { control, handleSubmit, setError, setValue } = useForm<
    SubmissionValues,
    unknown,
    Submission
  >({
    resolver: zodResolver(submissionSchema),
    defaultValues: { email: '', document: null },
  })
  const verification = useCreateVerification()
  const isSubmitting = useRef(false)
  const documentInputRef = useRef<HTMLInputElement>(null)

  const document = useWatch({ control, name: 'document' })
  const preview = isAcceptedDocument(document) ? document : null

  function selectDocument(file: File) {
    // The previous result or error belongs to another photo.
    verification.reset()
    setValue('document', file, { shouldValidate: true })
  }

  function showFieldErrors(error: Error) {
    const { documentHint } = describeError(error)
    if (documentHint) setError('document', { message: documentHint })
    if (!(error instanceof ApiError)) return
    if (error.invalidFields.includes('email')) {
      setError('email', { message: 'El correo no es válido. Revísalo.' })
    }
    if (error.invalidFields.includes('document')) {
      setError('document', { message: 'El documento no es válido. Elige otra foto.' })
    }
  }

  function submit(submission: Submission) {
    // The button stays enabled while it is processed, to keep the focus.
    if (isSubmitting.current) return
    isSubmitting.current = true
    verification.mutate(submission, {
      onError: showFieldErrors,
      onSettled: () => {
        isSubmitting.current = false
      },
    })
  }

  let panel = <EmptyPanel preview={preview} />
  if (verification.isPending) {
    panel = <PendingPanel preview={preview} />
  } else if (verification.isError) {
    panel = (
      <ErrorPanel
        error={verification.error}
        preview={preview}
        onChooseAnother={() => documentInputRef.current?.click()}
      />
    )
  } else if (verification.isSuccess) {
    panel = <VerificationPanel verification={verification.data} preview={preview} />
  }

  return (
    <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:gap-6">
      <title>Verifica tu identidad · KYC</title>
      <div className="lg:w-100 lg:shrink-0">
        <SubmissionForm
          control={control}
          isPending={verification.isPending}
          documentInputRef={documentInputRef}
          onDocumentChange={selectDocument}
          onSubmit={(event) => void handleSubmit(submit)(event)}
        />
      </div>
      {panel}
    </div>
  )
}
