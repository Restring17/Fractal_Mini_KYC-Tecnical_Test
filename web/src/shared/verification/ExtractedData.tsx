import { formatDate, formatDateTime } from './format'
import type { Verification } from './schema'

interface ExtractedDataProps {
  verification: Verification
  /** The customer has just typed it. */
  showEmail?: boolean
}

/** What was read from the document, and when the attempt was recorded. */
export function ExtractedData({ verification, showEmail = false }: ExtractedDataProps) {
  const { document, email, createdAt } = verification
  const fields: [label: string, value: string | null][] = [
    ['Nombre completo', document.fullName === '' ? null : document.fullName],
    ['N.º de DNI', document.dni],
    ['Dígito verificador', document.checkDigit],
    ['Fecha de nacimiento', document.birthDate && formatDate(document.birthDate)],
    ['Fecha de vencimiento', document.expiryDate && formatDate(document.expiryDate)],
    ...(showEmail ? [['Correo', email] satisfies [string, string]] : []),
    ['Registrado', formatDateTime(createdAt)],
  ]
  return (
    <dl className="min-w-0 flex-1 text-sm">
      {fields.map(([label, value]) => (
        <div
          key={label}
          className="flex items-center justify-between gap-4 border-b border-slate-200 py-2"
        >
          <dt className="text-slate-600">{label}</dt>
          <dd className="min-w-0 text-right font-semibold wrap-break-word">
            {value ?? 'No se pudo leer'}
          </dd>
        </div>
      ))}
    </dl>
  )
}
