import { useApiHealth } from '../api/health'

type Tone = 'neutral' | 'ok' | 'warning' | 'error'

const toneClasses: Record<Tone, string> = {
  neutral: 'bg-slate-400',
  ok: 'bg-emerald-600',
  warning: 'bg-amber-500',
  error: 'bg-red-600',
}

/** Small indicator of the API and database state, announced politely to screen readers. */
export function ApiStatus() {
  const { data, isPending, isError } = useApiHealth()

  let tone: Tone
  let label: string
  if (isPending) {
    tone = 'neutral'
    label = 'Comprobando el servicio…'
  } else if (isError) {
    tone = 'error'
    label = 'Servicio no disponible'
  } else if (data.status === 'ok') {
    tone = 'ok'
    label = 'Servicio disponible'
  } else {
    tone = 'warning'
    label = 'Servicio con problemas en la base de datos'
  }

  return (
    <p role="status" className="flex items-center gap-2 text-sm text-slate-700">
      <span aria-hidden="true" className={`inline-block size-2.5 rounded-full ${toneClasses[tone]}`} />
      {label}
    </p>
  )
}
