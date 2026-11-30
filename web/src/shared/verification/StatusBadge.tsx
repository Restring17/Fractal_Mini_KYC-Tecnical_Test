import { CircleCheck, CircleX, Clock, type LucideIcon } from 'lucide-react'

import { statusLabels } from './labels'
import type { VerificationStatus } from './schema'

const styles: Record<VerificationStatus, { Icon: LucideIcon; className: string }> = {
  VERIFIED: { Icon: CircleCheck, className: 'bg-green-100 text-green-800' },
  IN_REVIEW: { Icon: Clock, className: 'bg-amber-100 text-amber-800' },
  REJECTED: { Icon: CircleX, className: 'bg-red-100 text-red-800' },
}

export function StatusBadge({ status }: { status: VerificationStatus }) {
  const { Icon, className } = styles[status]
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full py-1 pr-3 pl-2 text-xs font-medium ${className}`}
    >
      <Icon size={16} nonScalingStroke />
      {statusLabels[status]}
    </span>
  )
}
