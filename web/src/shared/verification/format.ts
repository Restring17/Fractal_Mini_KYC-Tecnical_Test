const dateTimeFormat = new Intl.DateTimeFormat('es-PE', {
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
  timeZone: 'America/Lima',
})

/** A UTC date and time from the API, as Lima time. */
export function formatDateTime(value: string): string {
  return dateTimeFormat.format(new Date(value))
}

/** `YYYY-MM-DD` as `DD/MM/YYYY`. Without `Date`, which can move the day with the time zone. */
export function formatDate(value: string): string {
  return value.split('-').reverse().join('/')
}
