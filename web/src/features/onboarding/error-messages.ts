import { ApiError } from '../../shared/api/http-client'

interface ErrorMessage {
  title: string
  detail: string
  /** Text next to the document, only when another photo solves the problem. */
  documentHint?: string
}

const NOT_RECORDED = 'No se registró ningún dato.'
const MAYBE_RECORDED =
  'El intento podría haberse registrado: espera unos minutos antes de volver a intentarlo.'

const unknownError: ErrorMessage = {
  title: 'No pudimos confirmar el resultado',
  detail: `No recibimos una respuesta válida del servicio. Revisa tu conexión. ${MAYBE_RECORDED}`,
}

/**
 * Spanish message for each `code` of the API (RNF-08). A `4xx` or a `503` means that nothing was
 * recorded. After a `500` it is not known, so the message does not promise it.
 */
export const errorMessages: Record<string, ErrorMessage> = {
  validation_error: {
    title: 'Revisa los datos ingresados',
    detail: `El correo o el documento no son válidos. Corrígelos y vuelve a intentarlo. ${NOT_RECORDED}`,
  },
  file_too_large: {
    title: 'El archivo es demasiado grande',
    detail: `Elige una imagen de 5 MB como máximo. ${NOT_RECORDED}`,
    documentHint: 'El archivo supera los 5 MB. Elige otra foto.',
  },
  unsupported_format: {
    title: 'No pudimos abrir la imagen',
    detail: `Usa una foto JPG o PNG que no esté dañada, de hasta 25 megapíxeles y sin recortes muy alargados. ${NOT_RECORDED}`,
    documentHint: 'No pudimos abrir la imagen. Elige otra foto.',
  },
  blurry_image: {
    title: 'La imagen está borrosa',
    detail: `Toma otra foto con el DNI enfocado y vuelve a intentarlo. ${NOT_RECORDED}`,
    documentHint: 'La imagen está borrosa. Elige otra foto.',
  },
  document_not_recognized: {
    title: 'No reconocimos un DNI peruano',
    detail: `Toma una foto de la parte frontal del DNI y vuelve a intentarlo. ${NOT_RECORDED}`,
    documentHint: 'No reconocimos un DNI. Elige otra foto.',
  },
  unreadable_document_number: {
    title: 'No pudimos leer el número de DNI',
    detail: `Toma otra foto sin reflejos, con el número visible, y vuelve a intentarlo. ${NOT_RECORDED}`,
    documentHint: 'No pudimos leer el número de DNI. Elige otra foto.',
  },
  rate_limited: {
    title: 'Hiciste demasiados intentos seguidos',
    detail: NOT_RECORDED,
  },
  ai_unavailable: {
    title: 'El servicio de lectura no está disponible',
    detail: NOT_RECORDED,
  },
  request_error: {
    title: 'No pudimos procesar la solicitud',
    detail: `Recarga la página y vuelve a intentarlo. ${NOT_RECORDED}`,
  },
  not_found: {
    title: 'El servicio de verificación no está disponible',
    detail: `Recarga la página y vuelve a intentarlo más tarde. ${NOT_RECORDED}`,
  },
  method_not_allowed: {
    title: 'El servicio de verificación no está disponible',
    detail: `Recarga la página y vuelve a intentarlo más tarde. ${NOT_RECORDED}`,
  },
  internal_error: {
    title: 'Ocurrió un error inesperado',
    detail: `No pudimos confirmar el resultado. ${MAYBE_RECORDED}`,
  },
}

/** Errors that go away by waiting. Only these say when to try again. */
const temporaryCodes = new Set(['rate_limited', 'ai_unavailable'])

export function describeError(error: unknown): ErrorMessage {
  const code = error instanceof ApiError ? error.code : null
  if (!(error instanceof ApiError) || code === null || !Object.hasOwn(errorMessages, code)) {
    return unknownError
  }
  const message = errorMessages[code] ?? unknownError
  if (!temporaryCodes.has(code)) return message
  return { ...message, detail: `${retryText(error.retryAfterSeconds)} ${message.detail}` }
}

function retryText(seconds: number | null): string {
  if (seconds === null) return 'Vuelve a intentarlo en unos minutos.'
  return `Vuelve a intentarlo en ${String(seconds)} ${seconds === 1 ? 'segundo' : 'segundos'}.`
}
