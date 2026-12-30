import { fetchForecasts, type Forecast, type WeatherNeeded } from './weather'

const COMPRESS_FROM_LENGTH = 10_000

export type LevelName = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel' | 'unknown'

export type Place = { label: string; lat: number; lon: number }

export type TripRequest = {
  origin: Place
  destination: Place
  departure_local: string
  load_lb: number
  spacing_miles: number
}

export type Checkpoint = {
  mile: number
  lat: number
  lon: number
  eta_utc: string
  timezone: string | null
  level: LevelName
  reason: string
  wind_mph: number | null
  gust_mph: number | null
  rain_in_hr: number | null
  snow_in_hr: number | null
}

export type Route = {
  id: string
  rank: number
  label: string
  summary: string
  distance_miles: number
  duration_minutes: number
  minutes_vs_fastest: number
  average_risk: number | null
  miles_by_level: Record<LevelName, number>
  segments: { level: LevelName; line: [number, number][] }[]
  checkpoints: Checkpoint[]
}

export type Heatmap = {
  start_utc: string
  hours: number
  cell_degrees: number
  /** One level per hour: 0 (Low) to 4 (No Travel), or null for Unknown. */
  cells: { lat: number; lon: number; levels: (number | null)[] }[]
}

export type Plan = {
  departure_utc: string
  origin_timezone: string
  recommended_route_id: string | null
  recommendation: string
  warnings: string[]
  routes: Route[]
  heatmap: Heatmap
}

export function searchPlaces(query: string) {
  return request<Place[]>(`/api/geocode?q=${encodeURIComponent(query)}`)
}

/** The server's unfinished plan. We only carry it from the first call to the second. */
type Draft = { draft: unknown; weather: WeatherNeeded }

/**
 * Django finds the routes, this browser fetches the weather, then Django scores them.
 * The weather comes from here because Open-Meteo limits requests by address, and
 * hosted servers share theirs with strangers.
 */
export async function planTrip(trip: TripRequest) {
  const origin_timezone = await lookUpTimezone(trip.origin)
  const { draft, weather } = await post<Draft>('/api/routes', {
    ...trip,
    origin_timezone,
  })
  const forecasts: (Forecast | null)[] = await fetchForecasts(weather)
  return post<Plan>('/api/plan', { draft, forecasts })
}

/** The answer is kept, so asking as soon as an origin is chosen makes planning quicker. */
export async function lookUpTimezone({ lat, lon }: Place) {
  const [forecast] = await fetchForecasts({ places: [[lat, lon]] })
  return forecast?.timezone
}

async function post<T>(url: string, body: unknown) {
  const json = JSON.stringify(body)
  const headers = { 'Content-Type': 'application/json' }
  // Half a megabyte of weather is slow to upload, and shrinks to a fraction of that.
  if (json.length < COMPRESS_FROM_LENGTH || !('CompressionStream' in window)) {
    return request<T>(url, { method: 'POST', headers, body: json })
  }
  const zipped = new Blob([json]).stream().pipeThrough(new CompressionStream('gzip'))
  return request<T>(url, {
    method: 'POST',
    headers: { ...headers, 'Content-Encoding': 'gzip' },
    body: await new Response(zipped).blob(),
  })
}

/** Every failure becomes an Error whose message can be shown to the driver. */
async function request<T>(url: string, options?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(url, options)
  } catch {
    throw new Error("Can't reach the server. Check your connection and try again.")
  }
  const data = await response.json().catch(() => null)
  if (!response.ok || data === null) {
    throw new Error(data?.message ?? 'Something went wrong. Try again in a minute.')
  }
  return data
}
