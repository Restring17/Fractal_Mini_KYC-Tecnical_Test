import type {
  VerificationCheck,
  VerificationFlag,
  VerificationReason,
  VerificationStatus,
} from './schema'

export const statusLabels: Record<VerificationStatus, string> = {
  VERIFIED: 'Verificado',
  IN_REVIEW: 'En revisión',
  REJECTED: 'Rechazado',
}

export const reasonLabels: Record<VerificationReason, string> = {
  MEETS_VERIFICATION: 'El documento alcanza el puntaje de verificación y no tiene marcas.',
  SCORE_BELOW_VERIFICATION: 'El puntaje de lectura no alcanza para verificar el documento.',
  FLAGGED: 'El intento tiene al menos una marca.',
  LOW_SCORE: 'El puntaje de lectura es menor que el mínimo requerido.',
  UNDER_AGE: 'El titular del documento es menor de edad.',
}

export const checkLabels: Record<VerificationCheck['type'], string> = {
  CHECK_DIGIT: 'Dígito verificador',
  NAME: 'Formato del nombre',
  FACE: 'Rostro en la imagen',
  SHARPNESS: 'Nitidez de la imagen',
}

export const flagLabels: Record<VerificationFlag, string> = {
  EMAIL_MISMATCH: 'Correo distinto',
  CHECK_DIGIT_MISMATCH: 'Dígito verificador inconsistente',
  DOCUMENT_EXPIRED: 'Documento vencido',
  AGE_UNVERIFIABLE: 'Edad no verificable',
  VALIDITY_UNVERIFIABLE: 'Vigencia no verificable',
}
