import { Info } from 'lucide-react'
import { useRef, useState, type ReactNode } from 'react'

import { ApiError } from '../../shared/api/http-client'
import { Button } from '../../shared/ui/Button'
import { useAttempts, type AttemptFilters as Filters } from './api'
import { AttemptDetailDialog } from './AttemptDetailDialog'
import { AttemptFilters } from './AttemptFilters'
import { AttemptCards, AttemptTable } from './AttemptList'
import { Loading, LoadError } from './LoadState'
import { Pagination } from './Pagination'
import { parseSearch } from './search'

const noFilters: Filters = { status: null, search: '' }

/**
 * Operator view (UC-02). The filters are not in the page's URL, so that DNIs and emails do not end
 * up in the browser history or in the web server's log.
 */
export function OperatorPage() {
  const [filters, setFilters] = useState(noFilters)
  const [page, setPage] = useState(1)
  const [term, setTerm] = useState('')
  const [isTermInvalid, setIsTermInvalid] = useState(false)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const searchRef = useRef<HTMLInputElement>(null)
  const resultsRef = useRef<HTMLElement>(null)
  const attempts = useAttempts(filters, page)

  const isSearchRejected =
    attempts.error instanceof ApiError && attempts.error.invalidFields.includes('q')

  function applyFilters(changes: Partial<Filters>) {
    setFilters({ ...filters, ...changes })
    setPage(1)
  }

  function changeTerm(value: string) {
    setTerm(value)
    setIsTermInvalid(false)
  }

  function search() {
    const value = parseSearch(term)
    setIsTermInvalid(value === null)
    if (value === null) {
      searchRef.current?.focus()
    } else if (value === filters.search && page === 1) {
      // The query is the same, so it would not be sent again on its own.
      void attempts.refetch()
    } else {
      applyFilters({ search: value })
    }
  }

  function clearFilters() {
    changeTerm('')
    applyFilters(noFilters)
    // The button that was pressed disappears.
    searchRef.current?.focus()
  }

  function retry() {
    void attempts.refetch()
    // The button that was pressed disappears.
    resultsRef.current?.focus()
  }

  let results: ReactNode
  if (attempts.isPending) {
    results = <Loading>Cargando intentos…</Loading>
  } else if (attempts.isError) {
    results = (
      <LoadError
        title="No pudimos cargar los intentos"
        error={attempts.error}
        onRetry={retry}
      />
    )
  } else if (attempts.data.items.length === 0) {
    const hasFilters = filters.status !== null || filters.search !== ''
    results = <EmptyList onClearFilters={hasFilters ? clearFilters : null} />
  } else {
    const list = { attempts: attempts.data.items, selectedId, onSelect: setSelectedId }
    results = (
      <div className="space-y-4">
        <div className={attempts.isPlaceholderData ? 'opacity-60' : ''}>
          {/* The CSS shows only one of them, so that each one keeps its own roles. */}
          <div className="hidden sm:block">
            <AttemptTable {...list} />
          </div>
          <div className="sm:hidden">
            <AttemptCards label="Intentos" {...list} />
          </div>
        </div>
        <Pagination shown={attempts.data} page={page} onPageChange={setPage} />
      </div>
    )
  }

  return (
    <div className="space-y-4 md:space-y-6">
      <title>Historial de verificaciones · KYC</title>
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold">Historial de verificaciones</h1>
        <p className="text-slate-600">Revisa los intentos de verificación y su estado.</p>
      </div>
      <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-4 md:p-6">
        <AttemptFilters
          term={term}
          isTermInvalid={isTermInvalid || isSearchRejected}
          status={filters.status}
          searchRef={searchRef}
          onTermChange={changeTerm}
          onSearch={search}
          onStatusChange={(status) => {
            applyFilters({ status })
          }}
        />
        <section
          ref={resultsRef}
          tabIndex={-1}
          aria-label="Resultados"
          aria-busy={attempts.isFetching}
          className="rounded-lg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand"
        >
          {results}
        </section>
      </div>
      {selectedId !== null && (
        <AttemptDetailDialog
          attemptId={selectedId}
          onClose={() => {
            setSelectedId(null)
          }}
        />
      )}
    </div>
  )
}

function EmptyList({ onClearFilters }: { onClearFilters: (() => void) | null }) {
  return (
    <div className="flex flex-col items-center gap-4 rounded-lg bg-slate-50 px-4 py-8 text-center text-sm">
      <div role="status" className="flex flex-col items-center gap-2">
        <Info className="text-slate-600" />
        <p className="font-semibold">
          {onClearFilters ? 'Ningún intento coincide' : 'Aún no hay intentos'}
        </p>
        <p className="text-slate-600">
          {onClearFilters
            ? 'Prueba con otra búsqueda u otro estado.'
            : 'Los intentos aparecerán aquí cuando un cliente envíe su documento.'}
        </p>
      </div>
      {onClearFilters && (
        <Button variant="secondary" onClick={onClearFilters}>
          Quitar filtros
        </Button>
      )}
    </div>
  )
}
