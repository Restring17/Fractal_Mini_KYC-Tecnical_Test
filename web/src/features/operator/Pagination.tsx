import { ChevronLeft, ChevronRight, type LucideIcon } from 'lucide-react'

import type { AttemptPage } from '../../shared/verification/schema'

interface PaginationProps {
  /** The page on screen, which can be the previous one while `page` loads. */
  shown: AttemptPage
  /** The page that was asked for. */
  page: number
  onPageChange: (page: number) => void
}

export function Pagination({ shown, page, onPageChange }: PaginationProps) {
  const { pageSize, total } = shown
  const pageCount = Math.ceil(total / pageSize)
  const first = (shown.page - 1) * pageSize + 1
  const last = first + shown.items.length - 1
  return (
    <nav
      aria-label="Paginación"
      className="flex flex-wrap items-center justify-between gap-3 text-sm"
    >
      <p role="status" className="text-slate-600">
        {`${String(first)}–${String(last)} de ${String(total)} ${total === 1 ? 'intento' : 'intentos'}`}
      </p>
      <div className="flex items-center gap-4">
        <p className="font-medium">{`Página ${String(page)} de ${String(pageCount)}`}</p>
        <PageButton
          label="Página anterior"
          Icon={ChevronLeft}
          disabled={page === 1}
          onClick={() => {
            onPageChange(page - 1)
          }}
        />
        <PageButton
          label="Página siguiente"
          Icon={ChevronRight}
          disabled={page >= pageCount}
          onClick={() => {
            onPageChange(page + 1)
          }}
        />
      </div>
    </nav>
  )
}

interface PageButtonProps {
  label: string
  Icon: LucideIcon
  disabled: boolean
  onClick: () => void
}

function PageButton({ label, Icon, disabled, onClick }: PageButtonProps) {
  return (
    <button
      type="button"
      aria-label={label}
      disabled={disabled}
      className="flex size-11 items-center justify-center rounded-lg border border-slate-500 not-disabled:hover:bg-slate-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-brand disabled:cursor-not-allowed disabled:border-slate-200 disabled:bg-slate-100 disabled:text-slate-500"
      onClick={onClick}
    >
      <Icon size={20} nonScalingStroke />
    </button>
  )
}
