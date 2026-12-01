import { Flag } from 'lucide-react'

import { flagLabels } from './labels'
import type { VerificationFlag } from './schema'

export function FlagList({ flags }: { flags: VerificationFlag[] }) {
  return (
    <div className="space-y-2">
      <h3 className="text-base font-semibold">Marcas</h3>
      {flags.length === 0 ? (
        <p className="text-sm text-slate-600">Sin marcas</p>
      ) : (
        <ul aria-label="Marcas" className="flex flex-wrap gap-2">
          {flags.map((flag) => (
            <li
              key={flag}
              className="flex items-center gap-2 rounded-lg bg-amber-100 px-3 py-2 text-sm font-medium text-amber-800"
            >
              <Flag size={16} nonScalingStroke className="shrink-0" />
              {flagLabels[flag]}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
