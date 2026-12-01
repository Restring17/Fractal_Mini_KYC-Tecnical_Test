import { Image, LoaderCircle, Scan } from 'lucide-react'
import type { RefObject, SubmitEventHandler } from 'react'
import { useController, type Control } from 'react-hook-form'

import { Button } from '../../shared/ui/Button'
import { FieldError } from '../../shared/ui/FieldError'
import type { Submission } from './api'
import { DocumentField } from './DocumentField'

export interface SubmissionValues {
  email: string
  document: File | null
}

interface SubmissionFormProps {
  control: Control<SubmissionValues, unknown, Submission>
  isPending: boolean
  documentInputRef: RefObject<HTMLInputElement | null>
  onDocumentChange: (file: File) => void
  onSubmit: SubmitEventHandler<HTMLFormElement>
}

export function SubmissionForm({
  control,
  isPending,
  documentInputRef,
  onDocumentChange,
  onSubmit,
}: SubmissionFormProps) {
  const email = useController({ control, name: 'email' })
  const document = useController({ control, name: 'document' })
  const emailError = email.fieldState.error?.message

  return (
    <form
      noValidate
      onSubmit={onSubmit}
      className="space-y-4 rounded-xl border border-slate-200 bg-white p-6"
    >
      <div className="space-y-1">
        <h1 id="onboarding-title" className="text-lg/7 font-semibold">
          Verifica tu identidad
        </h1>
        <p className="text-sm text-slate-600">
          Ingresa tu correo y sube una foto de tu DNI para validar tus datos.
        </p>
      </div>

      <div className="space-y-2">
        <label htmlFor="email" className="block text-sm font-medium">
          Correo electrónico
        </label>
        <input
          {...email.field}
          id="email"
          type="email"
          autoComplete="email"
          placeholder="nombre@correo.com"
          readOnly={isPending}
          aria-required="true"
          aria-invalid={emailError !== undefined}
          aria-describedby={emailError ? 'email-error' : undefined}
          className="h-12 w-full rounded-lg border border-slate-500 bg-white p-3 text-sm placeholder:text-slate-500 focus-visible:outline-2 focus-visible:outline-brand read-only:bg-slate-50 aria-invalid:border-red-700 aria-invalid:bg-red-50 aria-invalid:placeholder:text-slate-600"
        />
        {emailError && <FieldError id="email-error" message={emailError} />}
      </div>

      <DocumentField
        ref={(input) => {
          documentInputRef.current = input
          document.field.ref(input)
        }}
        file={document.field.value}
        error={document.fieldState.error?.message}
        disabled={isPending}
        onSelect={onDocumentChange}
      />

      <div className="space-y-2 rounded-lg bg-brand-soft p-3 text-sm">
        <h2 className="font-semibold">Para una buena foto</h2>
        <ul className="space-y-2">
          <li className="flex items-center gap-2">
            <Scan size={16} nonScalingStroke className="shrink-0 text-brand" />
            El DNI debe ocupar la foto
          </li>
          <li className="flex items-center gap-2">
            <Image size={16} nonScalingStroke className="shrink-0 text-brand" />
            Colócalo sobre un fondo liso
          </li>
        </ul>
      </div>

      {/* Not `disabled`: the button would lose the focus when it is pressed. */}
      <Button type="submit" aria-disabled={isPending} className="w-full">
        {isPending && <LoaderCircle size={16} className="motion-safe:animate-spin" />}
        {isPending ? 'Procesando…' : 'Procesar documento'}
      </Button>
    </form>
  )
}
