import { useId, type Ref } from 'react'

import type { Answer } from './api'

export interface Turn extends Answer {
  question: string
}

interface ChatTurnProps {
  turn: Turn
  ref?: Ref<HTMLElement>
}

/** A question with its answer, as plain text, and the FAQ entries it comes from. */
export function ChatTurn({ turn, ref }: ChatTurnProps) {
  const sourcesId = useId()
  return (
    <article ref={ref} className="space-y-3 text-sm wrap-anywhere">
      <p className="ml-auto w-fit max-w-[calc(100%-2rem)] rounded-lg bg-brand p-3 whitespace-pre-wrap text-white">
        <span className="sr-only">Tu pregunta: </span>
        {turn.question}
      </p>
      <div className="mr-8 space-y-3 rounded-lg bg-slate-100 p-3">
        <p className="whitespace-pre-wrap">{turn.answer}</p>
        {turn.sources.length > 0 && (
          <div className="space-y-1 border-t border-slate-300 pt-3">
            <h3 id={sourcesId} className="font-semibold">
              Fuentes
            </h3>
            <ul aria-labelledby={sourcesId} className="list-disc space-y-1 pl-5 text-slate-600">
              {turn.sources.map((source) => (
                <li key={source.id}>{source.question}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </article>
  )
}
