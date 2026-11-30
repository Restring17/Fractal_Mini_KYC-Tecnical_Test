import { z } from '../../shared/zod'

/** The API only searches by a whole DNI or email, so a partial one would be a 422. */
const searchSchema = z
  .string()
  .trim()
  .pipe(z.union([z.literal(''), z.string().regex(/^\d{8}$/), z.email()]))

/** The text to search, empty for none, or `null` if it is not valid. */
export function parseSearch(term: string): string | null {
  return searchSchema.safeParse(term).data ?? null
}
