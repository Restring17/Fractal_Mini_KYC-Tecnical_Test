import { ApiError } from '../../shared/api/http-client'
import { retryText } from '../../shared/api/retry-text'

interface ChatErrorMessage {
  title: string
  detail: string
}

const unknownError: ChatErrorMessage = {
  title: 'No pudimos obtener una respuesta',
  detail: 'Revisa tu conexión y vuelve a intentarlo.',
}

/** Spanish message for an error of the assistant (RNF-08). A question records nothing. */
export function describeChatError(error: Error): ChatErrorMessage {
  if (!(error instanceof ApiError)) return unknownError
  switch (error.code) {
    case 'validation_error':
      return {
        title: 'La pregunta no es válida',
        detail: 'Escribe entre 1 y 500 caracteres y vuelve a intentarlo.',
      }
    case 'request_error':
      return {
        title: 'No pudimos procesar la pregunta',
        detail: 'Escríbela de otra forma y vuelve a intentarlo.',
      }
    case 'rate_limited':
      return {
        title: 'Hiciste demasiadas preguntas seguidas',
        detail: retryText(error.retryAfterSeconds),
      }
    case 'ai_unavailable':
      return {
        title: 'El asistente no está disponible',
        detail: retryText(error.retryAfterSeconds),
      }
    case 'internal_error':
      return {
        title: 'Ocurrió un error inesperado',
        detail: 'Vuelve a intentarlo en unos minutos.',
      }
    default:
      return unknownError
  }
}
