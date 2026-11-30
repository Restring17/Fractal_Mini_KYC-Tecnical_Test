import { z } from '../../shared/zod'

/** Same limit as the API. */
export const MAX_QUESTION_LENGTH = 500

/**
 * Length of the trimmed text in code points, like the API. `length` and the `maxLength` of a
 * field count UTF-16 units, so most emojis would count twice.
 */
export function countCharacters(text: string): number {
  return Array.from(text.trim()).length
}

export const questionSchema = z.object({
  question: z
    .string()
    .trim()
    .min(1, 'Escribe tu pregunta.')
    .refine((question) => countCharacters(question) <= MAX_QUESTION_LENGTH, {
      error: `La pregunta supera los ${String(MAX_QUESTION_LENGTH)} caracteres. Acórtala.`,
    }),
})

export type QuestionValues = z.infer<typeof questionSchema>
