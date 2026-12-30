const HOUR_MS = 3_600_000

export function formatDuration(minutes: number) {
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  if (!hours) return `${rest} min`
  return rest ? `${hours} h ${rest} min` : `${hours} h`
}

/** Such as "Sat, Jan 2, 6:00 AM CST", on the clock of the given time zone. */
export function formatTime(when: string | number, timeZone: string | null) {
  return formatterFor(timeZone ?? 'UTC').format(new Date(when))
}

// Building a formatter is slow, and the slider needs one on every step.
const formatters = new Map<string, Intl.DateTimeFormat>()

function formatterFor(timeZone: string) {
  let formatter = formatters.get(timeZone)
  if (!formatter) {
    formatter = new Intl.DateTimeFormat('en-US', {
      weekday: 'short',
      month: 'short',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
      timeZone,
      timeZoneName: 'short',
    })
    formatters.set(timeZone, formatter)
  }
  return formatter
}

export function hourToTime(startUtc: string, hour: number) {
  return Date.parse(startUtc) + hour * HOUR_MS
}
