import { ApiError } from '../../shared/api/http-client'

/** The customer's messages talk about what was recorded, and a query records nothing. */
const messages = new Map([
  ['validation_error', 'La consulta no es válida. Revisa la búsqueda y los filtros.'],
  ['not_found', 'El intento no existe o ya no está disponible.'],
  ['internal_error', 'Hubo un problema en el servicio. Vuelve a intentarlo en unos minutos.'],
])

/** Spanish message for an error of the operator's queries (RNF-08). */
export function describeLoadError(error: Error): string {
  const code = error instanceof ApiError ? error.code : null
  return (
    messages.get(code ?? '') ??
    'No recibimos una respuesta válida del servicio. Revisa tu conexión y vuelve a intentarlo.'
  )
}
