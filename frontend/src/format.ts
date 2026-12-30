const HOUR_MS = 3_600_000

export function formatDuration(minutes: number) {
  const hours = Math.floor(minutes / 60)
  const rest = minutes % 60
  if (!hours) return `${rest} min`
  return rest ? `${hours} h ${rest} min` : `${hours} h`
}

/** Such as "Sat, Jan 2, 6:00 AM CST", on the clock of the given time zone. */
export function formatTime(when: string | number, timeZone: string | null) {
  return new Intl.DateTimeFormat('en-US', {
    weekday: 'short',
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
    timeZone: timeZone ?? 'UTC',
    timeZoneName: 'short',
  }).format(new Date(when))
}

export function hourToTime(startUtc: string, hour: number) {
  return Date.parse(startUtc) + hour * HOUR_MS
}
