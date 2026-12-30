/** Fetch hourly forecasts straight from Open-Meteo, which allows calls from any site. */

const URL = 'https://api.open-meteo.com/v1/forecast'
// Django reads each place's values in this order (see open_meteo.py).
const FIELDS = ['wind_speed_10m', 'wind_gusts_10m', 'rain', 'showers', 'snowfall'] as const
// Open-Meteo refuses many requests at once, so send a few large ones.
const BATCH_SIZE = 150
const CROWDED_WAIT_MS = 1000
const TIMEOUT_MS = 10_000
const CACHE_MS = 60 * 60 * 1000

export type WeatherNeeded = {
  places: [number, number][]
  /** Like 2027-01-02T02:00. Without hours, only the time zone is worth reading. */
  start_hour?: string
  end_hour?: string
}

/** One value per hour from `start` (a UTC timestamp), for each of FIELDS. */
export type Forecast = { timezone: string; start: number; values: (number | null)[][] }

type Answer = {
  timezone: string
  hourly: { time: number[] } & Record<(typeof FIELDS)[number], (number | null)[]>
}

class LimitReached extends Error {}

// Changing only the load asks for the same weather again, so keep it for an hour.
const cache = new Map<string, { fetched: number; forecast: Forecast }>()

/** One forecast per place, or null where the weather didn't arrive. */
export async function fetchForecasts(needed: WeatherNeeded): Promise<(Forecast | null)[]> {
  const keyOf = (place: [number, number]) =>
    [...place, needed.start_hour, needed.end_hour].join()
  const isFresh = (place: [number, number]) =>
    Date.now() - (cache.get(keyOf(place))?.fetched ?? 0) < CACHE_MS

  const missing = needed.places.filter((place) => !isFresh(place))
  const batches: [number, number][][] = []
  for (let i = 0; i < missing.length; i += BATCH_SIZE) {
    batches.push(missing.slice(i, i + BATCH_SIZE))
  }

  const results = await Promise.allSettled(
    batches.map(async (batch) => {
      const forecasts = await fetchBatch(batch, needed)
      // Kept even if another batch fails, so trying again costs less.
      batch.forEach((place, i) =>
        cache.set(keyOf(place), { fetched: Date.now(), forecast: forecasts[i] }),
      )
    }),
  )
  const problems = results.flatMap((r) => (r.status === 'rejected' ? [r.reason as Error] : []))
  const limit = problems.find((problem) => problem instanceof LimitReached)
  if (limit) throw limit

  const forecasts = needed.places.map((place) =>
    isFresh(place) ? cache.get(keyOf(place))!.forecast : null,
  )
  if (!forecasts.some(Boolean)) throw new Error("The weather service isn't responding.")
  return forecasts
}

async function fetchBatch(places: [number, number][], needed: WeatherNeeded) {
  const params = new URLSearchParams({
    latitude: places.map(([lat]) => lat).join(),
    longitude: places.map(([, lon]) => lon).join(),
    hourly: FIELDS.join(),
    wind_speed_unit: 'mph',
    precipitation_unit: 'inch',
    timeformat: 'unixtime',
    timezone: 'auto',
    ...(needed.start_hour && needed.end_hour
      ? { start_hour: needed.start_hour, end_hour: needed.end_hour }
      : { forecast_days: '1' }),
  })
  const data = await get(`${URL}?${params}`)
  const answers = (Array.isArray(data) ? data : [data]) as Answer[]
  if (answers.length !== places.length) throw new Error('The weather service skipped some places.')
  return answers.map(({ timezone, hourly }) => ({
    timezone,
    start: hourly.time[0],
    values: FIELDS.map((field) => hourly[field]),
  }))
}

/** Try twice, unless a limit needs a longer wait. */
async function get(url: string, triesLeft = 1): Promise<unknown> {
  try {
    const response = await fetch(url, { signal: AbortSignal.timeout(TIMEOUT_MS) })
    if (response.ok) return await response.json()
    if (response.status === 429) {
      const { reason = '' } = await response.json().catch(() => ({}))
      if (!reason.includes('concurrent')) throw new LimitReached(limitMessage(reason))
      await new Promise((resolve) => setTimeout(resolve, CROWDED_WAIT_MS))
    }
    throw new Error(`The weather service answered ${response.status}.`)
  } catch (problem) {
    if (problem instanceof LimitReached || triesLeft === 0) throw problem
    return get(url, triesLeft - 1)
  }
}

function limitMessage(reason: string) {
  const wait = /daily/i.test(reason) ? 'tomorrow' : /hourly/i.test(reason) ? 'in an hour' : 'in a minute'
  return `You've reached the free weather limit. Try again ${wait}.`
}
