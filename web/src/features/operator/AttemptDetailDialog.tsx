import { X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { ExtractedData } from '../../shared/verification/ExtractedData'
import { FlagList } from '../../shared/verification/FlagList'
import { reasonLabels } from '../../shared/verification/labels'
import type { AttemptDetail } from '../../shared/verification/schema'
import { ScoreBreakdown } from '../../shared/verification/ScoreBreakdown'
import { StatusBadge } from '../../shared/verification/StatusBadge'
import { useAttempt } from './api'
import { AttemptCards } from './AttemptList'
import { Loading, LoadError } from './LoadState'

const TITLE_ID = 'attempt-detail-title'

interface AttemptDetailDialogProps {
  attemptId: string
  onClose: () => void
}

/**
 * Side panel, or the whole screen on a phone. Being a modal `<dialog>`, the browser keeps the
 * focus inside, closes it with Escape and then returns the focus to the attempt.
 */
export function AttemptDetailDialog({ attemptId, onClose }: AttemptDetailDialogProps) {
  // Another attempt of the customer opens in the same dialog.
  const [currentId, setCurrentId] = useState(attemptId)
  const attempt = useAttempt(currentId)
  const dialogRef = useRef<HTMLDialogElement>(null)
  const titleRef = useRef<HTMLHeadingElement>(null)

  useEffect(() => {
    const dialog = dialogRef.current
    // Strict mode runs the effects twice, and opening it again can be an error.
    if (dialog && !dialog.open) dialog.showModal()
  }, [])

  // After opening, which focuses the close button, and when the attempt that was pressed is gone.
  useEffect(() => {
    titleRef.current?.focus()
  }, [currentId])

  function retry() {
    void attempt.refetch()
    // The button that was pressed disappears.
    titleRef.current?.focus()
  }

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={TITLE_ID}
      className="ml-auto h-dvh max-h-none w-full max-w-none flex-col bg-white text-slate-900 backdrop:bg-slate-900/40 open:flex sm:max-w-130"
      onClose={onClose}
    >
      <header className="flex items-center gap-3 px-4 py-6 sm:px-6">
        <h2
          id={TITLE_ID}
          ref={titleRef}
          tabIndex={-1}
          className="flex-1 text-lg/7 font-semibold outline-none"
        >
          Detalle del intento
        </h2>
        {attempt.isSuccess && <StatusBadge status={attempt.data.status} />}
        <button
          type="button"
          aria-label="Cerrar"
          className="flex size-11 items-center justify-center rounded-lg hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-brand"
          onClick={() => dialogRef.current?.close()}
        >
          <X />
        </button>
      </header>
      {/* The key scrolls back to the top when another attempt opens. */}
      <div
        key={currentId}
        className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 pb-6 sm:px-6"
      >
        {attempt.isPending && <Loading>Cargando el intento…</Loading>}
        {attempt.isError && (
          <LoadError
            title="No pudimos cargar el intento"
            error={attempt.error}
            onRetry={retry}
          />
        )}
        {attempt.isSuccess && <Detail attempt={attempt.data} onSelect={setCurrentId} />}
      </div>
    </dialog>
  )
}

interface DetailProps {
  attempt: AttemptDetail
  onSelect: (id: string) => void
}

function Detail({ attempt, onSelect }: DetailProps) {
  const { reason, flags, score, checks, otherAttempts } = attempt
  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h3 className="text-base font-semibold">Motivo</h3>
        <p className="text-sm">{reasonLabels[reason]}</p>
      </div>
      <FlagList flags={flags} />
      <div className="space-y-1">
        <h3 className="text-base font-semibold">Datos extraídos</h3>
        <ExtractedData verification={attempt} showEmail />
      </div>
      <ScoreBreakdown score={score} checks={checks} />
      <div className="space-y-2">
        <h3 className="text-base font-semibold">Otros intentos del cliente</h3>
        {otherAttempts.length === 0 ? (
          <p className="text-sm text-slate-600">No hay otros intentos.</p>
        ) : (
          <AttemptCards
            label="Otros intentos del cliente"
            attempts={otherAttempts}
            onSelect={onSelect}
          />
        )}
      </div>
    </div>
  )
}
