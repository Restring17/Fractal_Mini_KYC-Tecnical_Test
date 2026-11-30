import { zodResolver } from '@hookform/resolvers/zod'
import { LoaderCircle, TriangleAlert } from 'lucide-react'
import { useRef, type KeyboardEvent } from 'react'
import { useForm, useWatch } from 'react-hook-form'

import { Button } from '../../shared/ui/Button'
import { FieldError } from '../../shared/ui/FieldError'
import { useAskQuestion } from './api'
import type { Turn } from './ChatTurn'
import { describeChatError } from './error-messages'
import {
  countCharacters,
  MAX_QUESTION_LENGTH,
  questionSchema,
  type QuestionValues,
} from './question-schema'

/** Enter sends and Shift+Enter adds a line. The Enter that confirms an IME text does neither. */
function sendOnEnter(event: KeyboardEvent<HTMLTextAreaElement>) {
  if (event.key !== 'Enter' || event.shiftKey || event.nativeEvent.isComposing) return
  event.preventDefault()
  event.currentTarget.form?.requestSubmit()
}

export function QuestionForm({ onAnswer }: { onAnswer: (turn: Turn) => void }) {
  const { control, formState, handleSubmit, register, reset } = useForm<QuestionValues>({
    resolver: zodResolver(questionSchema),
    defaultValues: { question: '' },
  })
  const question = useAskQuestion()
  const isSending = useRef(false)
  const length = countCharacters(useWatch({ control, name: 'question' }))
  const fieldError = formState.errors.question?.message

  function send(values: QuestionValues) {
    // The next render is too late for a fast double click.
    if (isSending.current) return
    isSending.current = true
    question.mutate(values.question, {
      onSuccess: (answer) => {
        onAnswer({ ...answer, question: values.question })
        reset()
      },
      onSettled: () => {
        isSending.current = false
      },
    })
  }

  return (
    <form
      noValidate
      className="space-y-3 border-t border-slate-200 px-4 py-4 sm:px-6"
      onSubmit={(event) => void handleSubmit(send)(event)}
    >
      {question.isPending && (
        <p role="status" className="flex items-center gap-2 text-sm font-semibold">
          <LoaderCircle size={16} className="text-brand motion-safe:animate-spin" />
          Buscando una respuesta…
        </p>
      )}
      {question.isError && <ChatError error={question.error} />}
      <div className="space-y-2">
        <div className="flex items-center justify-between gap-4 text-sm">
          <label htmlFor="question" className="font-medium">
            Tu pregunta
          </label>
          <span
            id="question-length"
            className={length > MAX_QUESTION_LENGTH ? 'font-medium text-red-800' : 'text-slate-600'}
          >
            {`${String(length)}/${String(MAX_QUESTION_LENGTH)}`}
          </span>
        </div>
        <textarea
          {...register('question')}
          id="question"
          rows={2}
          readOnly={question.isPending}
          aria-required="true"
          aria-invalid={fieldError !== undefined}
          aria-describedby={`${fieldError ? 'question-error ' : ''}question-length question-privacy`}
          className="block w-full resize-none rounded-lg border border-slate-500 bg-white p-3 text-sm focus-visible:outline-2 focus-visible:outline-brand read-only:bg-slate-50 aria-invalid:border-red-700 aria-invalid:bg-red-50"
          onKeyDown={sendOnEnter}
        />
        {fieldError && <FieldError id="question-error" message={fieldError} />}
        <p id="question-privacy" className="text-xs text-slate-600">
          No escribas datos personales, como tu número de DNI: tus preguntas se procesan con Gemini,
          un servicio externo de Google.
        </p>
      </div>
      {/* Not `disabled`: the button would lose the focus when it is pressed. */}
      <Button
        type="submit"
        aria-disabled={question.isPending}
        className="w-full aria-disabled:cursor-not-allowed"
      >
        Enviar
      </Button>
    </form>
  )
}

function ChatError({ error }: { error: Error }) {
  const { title, detail } = describeChatError(error)
  return (
    <div
      role="alert"
      className="flex gap-3 rounded-lg border border-red-700 bg-red-50 p-3 text-sm"
    >
      <TriangleAlert className="shrink-0 text-red-800" />
      <div className="space-y-1">
        <p className="font-semibold text-red-800">{title}</p>
        <p>{detail}</p>
      </div>
    </div>
  )
}
