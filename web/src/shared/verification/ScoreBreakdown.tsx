import { CircleCheck, CircleX } from 'lucide-react'

import { checkLabels } from './labels'
import type { VerificationCheck } from './schema'

interface ScoreBreakdownProps {
  score: number
  checks: VerificationCheck[]
}

/** Reading score with the points of each check (ADR-08). */
export function ScoreBreakdown({ score, checks }: ScoreBreakdownProps) {
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-4">
        <h3 className="text-base font-semibold">Puntaje de lectura</h3>
        <p className="flex items-baseline gap-1">
          <span className="text-4xl font-bold">{score}</span>
          <span className="text-sm font-medium text-slate-600">/100</span>
        </p>
      </div>
      <ul aria-label="Comprobaciones" className="space-y-2">
        {checks.map(({ type, passed, points, maxPoints }) => (
          <li
            key={type}
            className="flex items-center gap-2 border-b border-slate-200 py-3 text-sm"
          >
            {passed ? (
              <CircleCheck size={20} nonScalingStroke className="shrink-0 text-green-800" />
            ) : (
              <CircleX size={20} nonScalingStroke className="shrink-0 text-red-800" />
            )}
            <span className="flex-1">{checkLabels[type]}</span>
            <span className={`text-xs font-medium ${passed ? 'text-green-800' : 'text-red-800'}`}>
              {passed ? 'Cumple' : 'No cumple'}
            </span>
            <span className="w-14 text-right font-semibold">{`${String(points)}/${String(maxPoints)}`}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
