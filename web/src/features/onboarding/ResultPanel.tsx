import { Check, Info, LoaderCircle, TriangleAlert } from 'lucide-react'
import type { ReactNode } from 'react'

import { Button } from '../../shared/ui/Button'
import { FlagList } from '../../shared/verification/FlagList'
import { formatDate, formatDateTime } from '../../shared/verification/format'
import { reasonLabels } from '../../shared/verification/labels'
import type { Verification } from '../../shared/verification/schema'
import { ScoreBreakdown } from '../../shared/verification/ScoreBreakdown'
import { StatusBadge } from '../../shared/verification/StatusBadge'
import { DocumentPreview } from './DocumentPreview'
import { describeError } from './error-messages'

const TITLE_ID = 'result-title'
const retryTips = [
  'El DNI debe ocupar la foto',
  'Colócalo sobre un fondo liso',
  'Comprueba que el texto se lea con claridad',
]

/** `fill` gives a panel without results the height of the form. */
function Panel({ children, fill = false }: { children: ReactNode; fill?: boolean }) {
  return (
    <section
      aria-labelledby={TITLE_ID}
      className={`@container flex min-w-0 flex-1 flex-col rounded-xl border border-slate-200 bg-white p-6 ${
        fill ? 'gap-4 lg:self-stretch' : 'gap-6'
      }`}
    >
      {children}
    </section>
  )
}

/** `takesFocus` is for the outcome of a submission, which can be off screen on a phone. */
function PanelTitle({ children, takesFocus = false }: { children: string; takesFocus?: boolean }) {
  return (
    <h2
      id={TITLE_ID}
      tabIndex={-1}
      ref={takesFocus ? focusElement : undefined}
      className="text-lg/7 font-semibold outline-none"
    >
      {children}
    </h2>
  )
}

function focusElement(element: HTMLElement | null) {
  element?.focus()
}

/** Before the first result. `preview` is the attached image, when it can be sent. */
export function EmptyPanel({ preview }: { preview: File | null }) {
  return (
    <Panel fill>
      <PanelTitle>Datos extraídos</PanelTitle>
      {preview && <DocumentPreview file={preview} />}
      <div className="flex flex-1 flex-col items-center justify-center gap-2 rounded-lg bg-slate-50 px-4 py-8 text-center text-sm">
        <Info className="text-slate-600" />
        <p className="font-semibold">Aún no hay resultados</p>
        <p className="text-slate-600">
          {preview
            ? 'Pulsa Procesar documento para validar tus datos.'
            : 'Sube la foto de tu DNI y pulsa Procesar documento.'}
        </p>
      </div>
    </Panel>
  )
}

export function PendingPanel({ preview }: { preview: File | null }) {
  return (
    <Panel fill>
      <PanelTitle>Datos extraídos</PanelTitle>
      {preview && <DocumentPreview file={preview} />}
      <div
        role="status"
        className="flex flex-1 flex-col items-center justify-center gap-2 rounded-lg bg-slate-50 px-4 py-8 text-center text-sm"
      >
        <LoaderCircle className="text-brand motion-safe:animate-spin" />
        <p className="font-semibold">Procesando tu documento…</p>
        <p className="text-slate-600">Suele tardar unos segundos. No cierres esta página.</p>
      </div>
    </Panel>
  )
}

interface VerificationPanelProps {
  verification: Verification
  preview: File | null
}

export function VerificationPanel({ verification, preview }: VerificationPanelProps) {
  const { status, reason, score, checks, flags, document, createdAt } = verification
  const fields: [label: string, value: string | null][] = [
    ['Nombre completo', document.fullName === '' ? null : document.fullName],
    ['N.º de DNI', document.dni],
    ['Dígito verificador', document.checkDigit],
    ['Fecha de nacimiento', document.birthDate && formatDate(document.birthDate)],
    ['Fecha de vencimiento', document.expiryDate && formatDate(document.expiryDate)],
    ['Registrado', formatDateTime(createdAt)],
  ]
  return (
    <Panel>
      <div className="space-y-2">
        <div className="flex flex-wrap items-center gap-3">
          <PanelTitle takesFocus>Datos extraídos</PanelTitle>
          <StatusBadge status={status} />
        </div>
        <p className="text-sm text-slate-600">{reasonLabels[reason]}</p>
      </div>
      <div className="flex flex-col gap-6 @xl:flex-row">
        {preview && <DocumentPreview file={preview} />}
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
      </div>
      <ScoreBreakdown score={score} checks={checks} />
      <FlagList flags={flags} />
    </Panel>
  )
}

interface ErrorPanelProps {
  error: Error
  preview: File | null
  onChooseAnother: () => void
}

export function ErrorPanel({ error, preview, onChooseAnother }: ErrorPanelProps) {
  const { title, detail, documentHint } = describeError(error)
  return (
    <Panel>
      <PanelTitle takesFocus>
        {documentHint ? 'No pudimos procesar la imagen' : 'No pudimos procesar la solicitud'}
      </PanelTitle>
      <div
        role="alert"
        className="flex gap-3 rounded-lg border border-red-700 bg-red-50 p-4 text-sm"
      >
        <TriangleAlert className="shrink-0 text-red-800" />
        <div className="space-y-1">
          <p className="font-semibold text-red-800">{title}</p>
          <p>{detail}</p>
        </div>
      </div>
      {documentHint && (
        <div className="flex flex-col gap-6 @xl:flex-row @xl:items-center">
          {preview && <DocumentPreview file={preview} />}
          <div className="flex flex-col items-start gap-3 text-sm">
            <h3 className="font-semibold">Antes de volver a intentarlo</h3>
            <ul className="space-y-3">
              {retryTips.map((tip) => (
                <li key={tip} className="flex items-center gap-2">
                  <Check size={16} nonScalingStroke className="shrink-0 text-brand" />
                  {tip}
                </li>
              ))}
            </ul>
            <Button variant="secondary" onClick={onChooseAnother}>
              Elegir otra foto
            </Button>
          </div>
        </div>
      )}
    </Panel>
  )
}
