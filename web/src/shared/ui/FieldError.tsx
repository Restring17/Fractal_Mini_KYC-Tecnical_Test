import { TriangleAlert } from 'lucide-react'

/** Error of a form field. Link it to the field with `aria-describedby`. */
export function FieldError({ id, message }: { id: string; message: string }) {
  return (
    <p id={id} className="flex gap-2 text-sm font-medium text-red-800">
      <TriangleAlert size={16} nonScalingStroke className="mt-0.5 shrink-0" />
      {message}
    </p>
  )
}
