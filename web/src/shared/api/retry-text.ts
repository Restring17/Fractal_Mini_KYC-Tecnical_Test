/** When to try again, in Spanish, from the seconds of `Retry-After`. */
export function retryText(seconds: number | null): string {
  if (seconds === null) return 'Vuelve a intentarlo en unos minutos.'
  return `Vuelve a intentarlo en ${String(seconds)} ${seconds === 1 ? 'segundo' : 'segundos'}.`
}
