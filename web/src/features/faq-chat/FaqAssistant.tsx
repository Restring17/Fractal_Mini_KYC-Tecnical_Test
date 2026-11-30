import { MessageCircleQuestionMark, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

import { Button } from '../../shared/ui/Button'
import { ChatTurn, type Turn } from './ChatTurn'
import { QuestionForm } from './QuestionForm'

const TITLE_ID = 'assistant-title'

/**
 * FAQ assistant (UC-03): a floating button and a side panel, or the whole screen on a phone.
 * The closed `<dialog>` stays mounted, so it keeps the history, the draft and a question in
 * progress. They are only in memory, and leaving the view discards them. Being modal, the browser
 * keeps the focus inside, closes it with Escape and then returns the focus to the button.
 */
export function FaqAssistant() {
  const [turns, setTurns] = useState<Turn[]>([])
  const dialogRef = useRef<HTMLDialogElement>(null)
  const titleRef = useRef<HTMLHeadingElement>(null)
  const lastTurnRef = useRef<HTMLElement>(null)

  function showLastTurn() {
    lastTurnRef.current?.scrollIntoView({ block: 'start' })
  }

  useEffect(showLastTurn, [turns])

  function open() {
    dialogRef.current?.showModal()
    // Not the field, which would open the keyboard of a phone.
    titleRef.current?.focus()
    // The browser forgets the scroll position of a closed dialog.
    showLastTurn()
  }

  return (
    <>
      {/* Room to scroll the end of the view above the button. */}
      <div className="h-8" />
      <Button
        aria-haspopup="dialog"
        className="fixed right-4 bottom-4 z-10 shadow-lg md:right-8"
        onClick={open}
      >
        <MessageCircleQuestionMark size={20} />
        Asistente
      </Button>
      <dialog
        ref={dialogRef}
        aria-labelledby={TITLE_ID}
        className="ml-auto h-dvh max-h-none w-full max-w-none flex-col bg-white text-slate-900 backdrop:bg-slate-900/40 open:flex sm:max-w-130"
      >
        <header className="flex items-center gap-3 px-4 py-4 sm:px-6">
          <h2
            id={TITLE_ID}
            ref={titleRef}
            tabIndex={-1}
            className="flex-1 text-lg/7 font-semibold outline-none"
          >
            Asistente
          </h2>
          <button
            type="button"
            aria-label="Cerrar"
            className="flex size-11 items-center justify-center rounded-lg hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-brand"
            onClick={() => dialogRef.current?.close()}
          >
            <X />
          </button>
        </header>
        {/* `relative` keeps the `sr-only` texts, which are absolute, inside this scroll area.
            Otherwise, they make the whole dialog scroll and the header can disappear. */}
        <div className="relative min-h-0 flex-1 space-y-6 overflow-y-auto overscroll-contain px-4 pb-6 sm:px-6">
          <p className="rounded-lg bg-brand-soft p-3 text-sm">
            Pregúntame sobre el proceso de verificación. Cada pregunta se responde por separado: no
            tengo en cuenta las anteriores.
          </p>
          <div role="log" aria-label="Conversación" className="space-y-6">
            {turns.map((turn, index) => (
              // Turns are only added at the end, and a question can be repeated.
              <ChatTurn
                key={index}
                ref={index === turns.length - 1 ? lastTurnRef : undefined}
                turn={turn}
              />
            ))}
          </div>
        </div>
        <QuestionForm
          onAnswer={(turn) => {
            setTurns((previous) => [...previous, turn])
          }}
        />
      </dialog>
    </>
  )
}
