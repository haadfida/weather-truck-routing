import { afterEach, beforeEach, expect, test, vi } from 'vitest'

type Weather = typeof import('./weather')
let fetchForecasts: Weather['fetchForecasts']

const hours = { start_hour: '2027-01-02T02:00', end_hour: '2027-01-02T04:00' }
const places = (count: number) =>
  Array.from({ length: count }, (_, i): [number, number] => [30 + i / 100, -90])

function answer(lat: string) {
  const values = [Number(lat), null]
  return {
    timezone: 'America/Chicago',
    hourly: {
      time: [1000, 4600],
      wind_speed_10m: values, wind_gusts_10m: values, rain: values, showers: values, snowfall: values,
    },
  }
}

const latitudes = (url: string) => new URL(url).searchParams.get('latitude')!.split(',')
const good = (url: string) => {
  const answers = latitudes(url).map(answer)
  return new Response(JSON.stringify(answers.length === 1 ? answers[0] : answers))
}
const refused = (reason: string) => new Response(JSON.stringify({ reason }), { status: 429 })

function serve(reply: (url: string, call: number) => Response) {
  let calls = 0
  const fetch = vi.fn(async (url: string) => reply(url, calls++))
  vi.stubGlobal('fetch', fetch)
  return fetch
}

beforeEach(async () => {
  vi.resetModules() // a new copy, so the cache starts empty
  ;({ fetchForecasts } = await import('./weather'))
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

test('splits places into batches and keeps their order', async () => {
  const fetch = serve(good)
  const asked = places(400)
  const forecasts = await fetchForecasts({ places: asked, ...hours })
  expect(fetch).toHaveBeenCalledTimes(3)
  expect(forecasts.map((f) => f!.values[0][0])).toEqual(asked.map(([lat]) => lat))
  expect(forecasts[0]).toMatchObject({ timezone: 'America/Chicago', start: 1000 })
})

test('asks for the same weather only once an hour', async () => {
  const fetch = serve(good)
  await fetchForecasts({ places: places(2), ...hours })
  await fetchForecasts({ places: places(2), ...hours })
  expect(fetch).toHaveBeenCalledTimes(1)
  vi.useFakeTimers({ now: Date.now() + 61 * 60 * 1000 })
  await fetchForecasts({ places: places(2), ...hours })
  expect(fetch).toHaveBeenCalledTimes(2)
})

test('other hours are not answered from the cache', async () => {
  const fetch = serve(good)
  await fetchForecasts({ places: places(1), ...hours })
  await fetchForecasts({ places: places(1), ...hours, end_hour: '2027-01-02T09:00' })
  expect(fetch).toHaveBeenCalledTimes(2)
})

test('a batch that fails twice leaves its places without weather', async () => {
  serve((url) => (latitudes(url)[0] === '30' ? new Response('', { status: 500 }) : good(url)))
  const forecasts = await fetchForecasts({ places: places(151), ...hours })
  expect(forecasts.map((f) => f === null)).toEqual([...Array(150).fill(true), false])
})

test('retries once', async () => {
  serve((url, call) => (call === 0 ? new Response('', { status: 500 }) : good(url)))
  expect(await fetchForecasts({ places: places(1), ...hours })).toHaveLength(1)
})

test('waits and retries when too many requests arrive at once', async () => {
  serve((url, call) => (call === 0 ? refused('Too many concurrent requests') : good(url)))
  expect((await fetchForecasts({ places: places(1), ...hours }))[0]).not.toBeNull()
})

test.each([
  ['Daily API request limit exceeded.', /tomorrow/],
  ['Hourly API request limit exceeded.', /in an hour/],
  ['Minutely API request limit exceeded.', /in a minute/],
])('a limit is explained and not retried: %s', async (reason, message) => {
  const fetch = serve(() => refused(reason))
  await expect(fetchForecasts({ places: places(1), ...hours })).rejects.toThrow(message)
  expect(fetch).toHaveBeenCalledTimes(1)
})

test('keeps the weather that arrived before a limit', async () => {
  const fetch = serve((url) => (latitudes(url).length === 1 ? refused('Minutely') : good(url)))
  await expect(fetchForecasts({ places: places(151), ...hours })).rejects.toThrow()
  fetch.mockClear()
  await fetchForecasts({ places: places(150), ...hours })
  expect(fetch).not.toHaveBeenCalled()
})

test('no weather at all is an error', async () => {
  serve(() => new Response('', { status: 500 }))
  await expect(fetchForecasts({ places: places(1), ...hours })).rejects.toThrow(/isn't responding/)
})
