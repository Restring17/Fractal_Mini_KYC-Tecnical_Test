import { ChevronDown, Search } from 'lucide-react'
import type { RefObject } from 'react'

import { Button } from '../../shared/ui/Button'
import { FieldError } from '../../shared/ui/FieldError'
import { statusLabels } from '../../shared/verification/labels'
import type { VerificationStatus } from '../../shared/verification/schema'

const SEARCH_ID = 'attempt-search'
const SEARCH_ERROR_ID = 'attempt-search-error'
const STATUS_ID = 'attempt-status'
const statuses = Object.keys(statusLabels) as VerificationStatus[]

const field =
  'h-12 w-full rounded-lg border border-slate-500 bg-white text-sm focus-visible:outline-2 focus-visible:outline-brand'

interface AttemptFiltersProps {
  term: string
  isTermInvalid: boolean
  status: VerificationStatus | null
  searchRef: RefObject<HTMLInputElement | null>
  onTermChange: (term: string) => void
  onSearch: () => void
  onStatusChange: (status: VerificationStatus | null) => void
}

export function AttemptFilters({
  term,
  isTermInvalid,
  status,
  searchRef,
  onTermChange,
  onSearch,
  onStatusChange,
}: AttemptFiltersProps) {
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-start">
      <form
        role="search"
        noValidate
        className="min-w-0 flex-1 space-y-2"
        onSubmit={(event) => {
          event.preventDefault()
          onSearch()
        }}
      >
        <label htmlFor={SEARCH_ID} className="block text-sm font-medium">
          Buscar
        </label>
        <div className="flex gap-2">
          <div className="relative min-w-0 flex-1">
            <Search
              size={20}
              nonScalingStroke
              className="pointer-events-none absolute top-3.5 left-3 text-slate-600"
            />
            {/* Without autocomplete, so the browser does not remember DNIs or emails. */}
            <input
              id={SEARCH_ID}
              ref={searchRef}
              type="search"
              autoComplete="off"
              placeholder="DNI o correo"
              value={term}
              aria-invalid={isTermInvalid}
              aria-describedby={isTermInvalid ? SEARCH_ERROR_ID : undefined}
              className={`${field} pr-3 pl-10 placeholder:text-slate-500 aria-invalid:border-red-700 aria-invalid:bg-red-50 aria-invalid:placeholder:text-slate-600`}
              onChange={(event) => {
                onTermChange(event.target.value)
              }}
            />
          </div>
          <Button type="submit" variant="secondary">
            Buscar
          </Button>
        </div>
        {isTermInvalid && (
          <FieldError
            id={SEARCH_ERROR_ID}
            message="Ingresa un DNI de 8 dígitos o un correo completo."
          />
        )}
      </form>
      <div className="space-y-2 sm:w-44 lg:w-55">
        <label htmlFor={STATUS_ID} className="block text-sm font-medium">
          Estado
        </label>
        <div className="relative">
          <select
            id={STATUS_ID}
            value={status ?? ''}
            className={`${field} appearance-none pr-10 pl-3`}
            onChange={(event) => {
              onStatusChange(statuses.find((value) => value === event.target.value) ?? null)
            }}
          >
            <option value="">Todos</option>
            {statuses.map((value) => (
              <option key={value} value={value}>
                {statusLabels[value]}
              </option>
            ))}
          </select>
          <ChevronDown
            size={20}
            nonScalingStroke
            className="pointer-events-none absolute top-3.5 right-3"
          />
        </div>
      </div>
    </div>
  )
}
