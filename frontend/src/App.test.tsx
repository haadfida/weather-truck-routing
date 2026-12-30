import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'

import App from './App'
import { makePlan } from './testPlan'

// The map needs a real graphics card. This stand-in shows what it was given.
vi.mock('./components/RouteMap', () => ({
  default: ({ hour, selectedId }: { hour: number; selectedId: string }) => (
    <div data-testid="map">{`hour ${hour}, route ${selectedId}`}</div>
  ),
}))

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

function serve(data: unknown, status = 200) {
  const fetch = vi.fn(async () => new Response(JSON.stringify(data), { status }))
  vi.stubGlobal('fetch', fetch)
  return fetch
}

const DRAFT = {
  draft: { made_by: 'django' },
  weather: { places: [[41.9, -87.6]], start_hour: '2027-01-02T02:00', end_hour: '2027-01-04T15:00' },
}
const WEATHER = {
  timezone: 'America/Chicago',
  hourly: { time: [1], wind_speed_10m: [5], wind_gusts_10m: [9], rain: [0], showers: [0], snowfall: [0] },
}

/** Stand-ins for all three calls of a plan: routes, weather, then scoring. */
function servePlan(plan: unknown) {
  const fetch = vi.fn(async (url: string, _options?: RequestInit) => {
    const data = url === '/api/routes' ? DRAFT : url === '/api/plan' ? plan : WEATHER
    return new Response(JSON.stringify(data))
  })
  vi.stubGlobal('fetch', fetch)
  return fetch
}

async function planExample() {
  render(<App />)
  await userEvent.click(screen.getByRole('button', { name: /fill in an example/i }))
  await userEvent.click(screen.getByRole('button', { name: 'Plan trip' }))
}

test('plans a trip and shows the recommendation', async () => {
  const fetch = servePlan(makePlan())
  await planExample()
  expect(await screen.findByText('Take I-80')).toBeTruthy()
  const sent = (url: string) =>
    JSON.parse(fetch.mock.calls.find((call) => call[0] === url)![1]!.body as string)
  expect(sent('/api/routes')).toMatchObject({
    load_lb: 42000, spacing_miles: 25, origin_timezone: 'America/Chicago',
  })
  expect(sent('/api/plan')).toEqual({
    draft: DRAFT.draft,
    forecasts: [{ timezone: 'America/Chicago', start: 1, values: [[5], [9], [0], [0], [0]] }],
  })
})

test('the slider changes the hour without a request', async () => {
  const fetch = servePlan(makePlan())
  await planExample()
  const slider = await screen.findByRole('slider', { name: 'Forecast hour' })
  fetch.mockClear()
  fireEvent.change(slider, { target: { value: 7 } })
  expect((await screen.findByTestId('map')).textContent).toBe('hour 7, route a')
  expect(screen.getByText(/1:00 PM CST/)).toBeTruthy() // 6 AM plus 7 hours
  expect(fetch).not.toHaveBeenCalled()
})

test('says so when no route is safe', async () => {
  servePlan(
    makePlan({
      recommended_route_id: null,
      recommendation: 'No safe route at this time. Delay your trip',
    }),
  )
  await planExample()
  expect(await screen.findByText('No route recommended')).toBeTruthy()
  expect(screen.getByText(/Delay your trip/)).toBeTruthy()
  expect(screen.queryByText('Recommended')).toBeNull()
})

test('unknown weather is not shown as Low', async () => {
  servePlan(makePlan())
  await planExample()
  const card = within(await screen.findByRole('button', { name: /via I-70/ }))
  expect(card.getByText(/Unknown 110 mi/)).toBeTruthy()
  expect(card.queryByText(/Low/)).toBeNull()
  expect(card.getByText(/Average risk unknown/)).toBeTruthy()
})

test('choosing another route highlights it on the map', async () => {
  servePlan(makePlan())
  await planExample()
  await userEvent.click(await screen.findByRole('button', { name: /via I-70/ }))
  expect(screen.getByTestId('map').textContent).toBe('hour 0, route b')
})

test("shows the server's error and keeps the form", async () => {
  const problem = { code: 'no_route', message: 'No truck route joins these places' }
  vi.stubGlobal('fetch', async (url: string) =>
    url.startsWith('/api')
      ? new Response(JSON.stringify(problem), { status: 422 })
      : new Response(JSON.stringify(WEATHER)),
  )
  await planExample()
  expect(await screen.findByText('No truck route joins these places')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Plan trip' })).toBeTruthy()
})

test('asks for the missing details instead of sending them', async () => {
  const fetch = serve(makePlan())
  render(<App />)
  await userEvent.click(screen.getByRole('button', { name: 'Plan trip' }))
  expect(screen.getAllByText('Search, then choose a place')).toHaveLength(2)
  expect(fetch).not.toHaveBeenCalled()
})

test('address search offers the matches', async () => {
  serve([
    { label: 'Chicago, IL', lat: 41.9, lon: -87.6 },
    { label: 'Chicago, ND', lat: 46.9, lon: -99.2 },
  ])
  render(<App />)
  await userEvent.type(screen.getByLabelText('Origin'), 'chicago{Enter}')
  await userEvent.click(await screen.findByText('Chicago, IL'))
  expect((screen.getByLabelText('Origin') as HTMLInputElement).value).toBe('Chicago, IL')
  expect(screen.queryByText('Chicago, ND')).toBeNull()
})
