import { LoaderCircle, TriangleAlert } from 'lucide-react'

import { Button } from '../../shared/ui/Button'
import { describeLoadError } from './error-messages'

export function Loading({ children }: { children: string }) {
  return (
    <p
      role="status"
      className="flex flex-col items-center justify-center gap-2 rounded-lg bg-slate-50 px-4 py-8 text-center text-sm font-semibold"
    >
      <LoaderCircle className="text-brand motion-safe:animate-spin" />
      {children}
    </p>
  )
}

interface LoadErrorProps {
  title: string
  error: Error
  onRetry: () => void
}

export function LoadError({ title, error, onRetry }: LoadErrorProps) {
  return (
    <div className="flex flex-col items-start gap-4">
      <div
        role="alert"
        className="flex w-full gap-3 rounded-lg border border-red-700 bg-red-50 p-4 text-sm"
      >
        <TriangleAlert className="shrink-0 text-red-800" />
        <div className="space-y-1">
          <p className="font-semibold text-red-800">{title}</p>
          <p>{describeLoadError(error)}</p>
        </div>
      </div>
      <Button variant="secondary" onClick={onRetry}>
        Reintentar
      </Button>
    </div>
  )
}
