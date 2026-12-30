import type { LevelName, Plan, Route } from './api'

const NO_MILES: Record<LevelName, number> = {
  low: 0, moderate: 0, high: 0, severe: 0, no_travel: 0, unknown: 0,
}

export function makeRoute(changes: Partial<Route> = {}): Route {
  const stop = (mile: number, lon: number, eta: string) => ({
    mile, lat: 40, lon, eta_utc: eta, timezone: 'America/Chicago', level: 'low' as const,
    reason: 'No significant wind, rain or snow',
    wind_mph: 5, gust_mph: 10, rain_in_hr: 0, snow_in_hr: 0,
  })
  return {
    id: 'a', rank: 1, label: 'via I-80', summary: '', distance_miles: 100,
    duration_minutes: 120, minutes_vs_fastest: 0, average_risk: 0,
    miles_by_level: { ...NO_MILES, low: 100 },
    segments: [
      { level: 'low', line: [[-90, 40], [-91, 40]] },
      { level: 'high', line: [[-91, 40], [-92, 40]] },
    ],
    // Slow for the first half, then fast.
    checkpoints: [
      stop(0, -90, '2027-01-02T12:00:00Z'),
      stop(50, -91, '2027-01-02T13:30:00Z'),
      stop(100, -92, '2027-01-02T14:00:00Z'),
    ],
    ...changes,
  }
}

export function makePlan(changes: Partial<Plan> = {}): Plan {
  return {
    departure_utc: '2027-01-02T12:00:00Z',
    origin_timezone: 'America/Chicago',
    recommended_route_id: 'a',
    recommendation: 'The fastest route, and no other route has less weather risk.',
    warnings: [],
    routes: [
      makeRoute(),
      makeRoute({
        id: 'b', rank: 2, label: 'via I-70', minutes_vs_fastest: 30, duration_minutes: 150,
        average_risk: null, miles_by_level: { ...NO_MILES, unknown: 110 },
      }),
    ],
    heatmap: {
      start_utc: '2027-01-02T12:00:00Z', hours: 49, cell_degrees: 0.5,
      cells: [{ lat: 40, lon: -91, levels: Array(49).fill(0) }],
    },
    ...changes,
  }
}
