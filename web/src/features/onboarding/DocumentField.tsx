import { Image, Upload } from 'lucide-react'
import { useState, type DragEvent, type Ref } from 'react'

import { FieldError } from '../../shared/ui/FieldError'
import { ACCEPTED_TYPES } from './submission-schema'

const KB = 1024
const MB = KB * 1024
const decimalFormat = new Intl.NumberFormat('es', { maximumFractionDigits: 1 })

function formatSize(bytes: number): string {
  return bytes < MB
    ? `${String(Math.ceil(bytes / KB))} KB`
    : `${decimalFormat.format(bytes / MB)} MB`
}

interface DocumentFieldProps {
  ref: Ref<HTMLInputElement>
  file: File | null
  error: string | undefined
  disabled: boolean
  onSelect: (file: File) => void
}

/**
 * The native input covers the whole area, invisible. Clicks, the keyboard and screen readers work
 * as usual, and only dropping a file needs code.
 */
export function DocumentField({ ref, file, error, disabled, onSelect }: DocumentFieldProps) {
  const [isDragging, setIsDragging] = useState(false)

  function select(files: FileList | null) {
    const selected = files?.[0]
    if (selected) onSelect(selected)
  }

  function handleDragOver(event: DragEvent) {
    event.preventDefault()
    setIsDragging(!disabled)
  }

  function handleDrop(event: DragEvent) {
    // Without this, the browser opens the file and the form is lost.
    event.preventDefault()
    setIsDragging(false)
    if (!disabled) select(event.dataTransfer.files)
  }

  let areaStyle = 'border-slate-500 bg-slate-50'
  if (error) areaStyle = 'border-red-700 bg-red-50'
  if (isDragging) areaStyle = 'border-brand bg-brand-soft'

  return (
    <div className="space-y-2">
      <label htmlFor="document" className="block text-sm font-medium">
        Documento de identidad
      </label>
      <div className="relative">
        <input
          ref={ref}
          id="document"
          type="file"
          accept={ACCEPTED_TYPES.join(',')}
          disabled={disabled}
          aria-required="true"
          aria-invalid={error !== undefined}
          aria-describedby={error ? 'document-info document-error' : 'document-info'}
          onChange={(event) => {
            select(event.target.files)
            // Otherwise, choosing the same file again would not fire this event.
            event.target.value = ''
          }}
          onDragOver={handleDragOver}
          onDragLeave={() => {
            setIsDragging(false)
          }}
          onDrop={handleDrop}
          className="peer absolute inset-0 z-10 size-full cursor-pointer opacity-0 disabled:cursor-not-allowed"
        />
        <div
          id="document-info"
          className={`rounded-lg border peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-brand ${areaStyle} ${
            file
              ? 'flex items-center gap-3 p-3'
              : 'flex flex-col items-center gap-2 border-dashed px-4 py-6 text-center'
          }`}
        >
          {file ? (
            <>
              <Image className={`shrink-0 ${error ? 'text-red-800' : 'text-brand'}`} />
              <div className="min-w-0 flex-1 space-y-1 font-medium">
                <p className="truncate text-sm">{file.name}</p>
                <p className="text-xs text-slate-600">{formatSize(file.size)}</p>
              </div>
              <span className="px-2 py-3 text-sm font-semibold text-brand">Cambiar</span>
            </>
          ) : (
            <>
              <span className="rounded-lg bg-brand-soft p-3 text-brand">
                <Upload />
              </span>
              <p className="text-sm font-medium">Arrastra tu documento o haz clic</p>
              <p className="text-xs font-medium text-slate-600">JPG o PNG · máx. 5 MB</p>
            </>
          )}
        </div>
      </div>
      {error && <FieldError id="document-error" message={error} />}
    </div>
  )
}
