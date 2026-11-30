import { Flag } from 'lucide-react'

import { formatDateTime } from '../../shared/verification/format'
import type { AttemptSummary } from '../../shared/verification/schema'
import { StatusBadge } from '../../shared/verification/StatusBadge'

const columns = ['Fecha y hora', 'Correo', 'Nombre', 'DNI', 'Puntaje', 'Estado', 'Marcas']
/** Below `xl` there is no room for seven columns: the email goes under the name. */
const EMAIL_COLUMN = 'hidden xl:table-cell'

interface AttemptsProps {
  attempts: AttemptSummary[]
  /** The attempt whose detail is open. */
  selectedId?: string | null
  onSelect: (id: string) => void
}

export function AttemptTable({ attempts, selectedId = null, onSelect }: AttemptsProps) {
  return (
    <div className="overflow-hidden rounded-lg border border-slate-200">
      <table aria-label="Intentos" className="w-full text-left text-sm">
        <thead className="bg-slate-100 text-slate-700">
          <tr>
            {columns.map((column) => (
              <th
                key={column}
                scope="col"
                className={`px-2 py-3 font-semibold lg:px-4 lg:whitespace-nowrap ${column === 'Correo' ? EMAIL_COLUMN : ''}`}
              >
                {column}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {attempts.map((attempt) => (
            <tr
              key={attempt.id}
              className={`relative border-t border-slate-200 *:px-2 *:py-3 lg:*:px-4 ${
                attempt.id === selectedId ? 'bg-brand-soft' : 'hover:bg-slate-50'
              }`}
            >
              <td className="lg:whitespace-nowrap">
                <AttemptButton attempt={attempt} onSelect={onSelect} />
              </td>
              <td className={`${EMAIL_COLUMN} wrap-anywhere`}>{attempt.email}</td>
              <td className="wrap-anywhere">
                <AttemptName attempt={attempt} />
                <span className="block text-xs text-slate-600 xl:hidden">{attempt.email}</span>
              </td>
              <td>{attempt.dni}</td>
              <td className="font-semibold">{attempt.score}</td>
              <td className="whitespace-nowrap">
                <StatusBadge status={attempt.status} />
              </td>
              <td className="lg:whitespace-nowrap">
                <FlagCount count={attempt.flagCount} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

interface AttemptCardsProps extends AttemptsProps {
  label: string
}

export function AttemptCards({ attempts, label, selectedId = null, onSelect }: AttemptCardsProps) {
  return (
    <ul aria-label={label} className="space-y-3">
      {attempts.map((attempt) => (
        <li
          key={attempt.id}
          className={`relative space-y-2 rounded-lg border border-slate-200 p-4 text-sm ${
            attempt.id === selectedId ? 'bg-brand-soft' : 'bg-white hover:bg-slate-50'
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <AttemptButton attempt={attempt} onSelect={onSelect} />
            <StatusBadge status={attempt.status} />
          </div>
          <div className="wrap-anywhere">
            <p className="font-semibold">
              <AttemptName attempt={attempt} />
            </p>
            <p className="text-slate-600">{attempt.email}</p>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p>{`DNI ${attempt.dni}`}</p>
            <p className="font-semibold">{`${String(attempt.score)}/100`}</p>
            <FlagCount count={attempt.flagCount} />
          </div>
        </li>
      ))}
    </ul>
  )
}

/** Its `::after` covers the whole row or card, which must be `relative`. */
function AttemptButton({
  attempt,
  onSelect,
}: {
  attempt: AttemptSummary
  onSelect: (id: string) => void
}) {
  const date = formatDateTime(attempt.createdAt)
  return (
    <button
      type="button"
      aria-label={`Ver el intento del ${date}, DNI ${attempt.dni}`}
      className="cursor-pointer text-left outline-none after:absolute after:inset-0 focus-visible:after:outline-2 focus-visible:after:-outline-offset-2 focus-visible:after:outline-brand"
      onClick={() => {
        onSelect(attempt.id)
      }}
    >
      {date}
    </button>
  )
}

function AttemptName({ attempt }: { attempt: AttemptSummary }) {
  return <span>{attempt.fullName === '' ? 'No se pudo leer' : attempt.fullName}</span>
}

function FlagCount({ count }: { count: number }) {
  if (count === 0) return <span>Sin marcas</span>
  return (
    <span className="inline-flex items-center gap-1">
      <Flag size={16} nonScalingStroke className="shrink-0 text-amber-800" />
      {`${String(count)} ${count === 1 ? 'marca' : 'marcas'}`}
    </span>
  )
}
