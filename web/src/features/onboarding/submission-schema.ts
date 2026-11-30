import { z } from '../../shared/zod'

export const ACCEPTED_TYPES: z.core.util.MimeTypes[] = ['image/jpeg', 'image/png']
/** Same limit as the API (`MAX_DOCUMENT_BYTES`). */
const MAX_DOCUMENT_BYTES = 5 * 1024 * 1024

const documentSchema = z
  .file('Adjunta una foto de tu DNI.')
  .mime(ACCEPTED_TYPES, 'El archivo no es JPG ni PNG. Elige otra foto.')
  .max(MAX_DOCUMENT_BYTES, 'El archivo supera los 5 MB. Elige otra foto.')

/** Early warnings only: the API validates again, with the content of the file. */
export const submissionSchema = z.object({
  // An email input already removes the spaces around its value.
  email: z
    .string()
    .min(1, { error: 'Ingresa tu correo electrónico.', abort: true })
    .pipe(z.email('Ingresa un correo válido, como nombre@correo.com.')),
  // The form starts without a document.
  document: z.preprocess((file: File | null) => file, documentSchema),
})

export function isAcceptedDocument(file: File | null): file is File {
  return documentSchema.safeParse(file).success
}
