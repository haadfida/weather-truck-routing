import Button from '@mui/material/Button'
import MenuItem from '@mui/material/MenuItem'
import Stack from '@mui/material/Stack'
import TextField from '@mui/material/TextField'
import { type FormEvent, useEffect, useState } from 'react'

import { lookUpTimezone, type Place, type TripRequest } from '../api'
import PlaceSearch from './PlaceSearch'

const MAX_LOAD_LB = 45_000

const EXAMPLE = {
  origin: { label: 'Chicago, IL', lat: 41.883229, lon: -87.632398 },
  destination: { label: 'Denver, CO', lat: 39.738453, lon: -104.984853 },
}

type Props = {
  trip: TripRequest | null
  busy: boolean
  onPlan: (trip: TripRequest) => void
}

export default function TripForm({ trip, busy, onPlan }: Props) {
  const [origin, setOrigin] = useState<Place | null>(trip?.origin ?? null)
  const [destination, setDestination] = useState<Place | null>(trip?.destination ?? null)
  const [departure, setDeparture] = useState(trip?.departure_local ?? tomorrowMorning())
  const [load, setLoad] = useState(String(trip?.load_lb ?? ''))
  const [spacing, setSpacing] = useState(trip?.spacing_miles ?? 25)
  const [submitted, setSubmitted] = useState(false)
  // Changing the key rebuilds the search boxes, so they show the example's names.
  const [exampleKey, setExampleKey] = useState(0)

  // A head start. If it fails, planning asks again and shows the problem.
  useEffect(() => {
    if (origin) lookUpTimezone(origin).catch(() => {})
  }, [origin])

  const loadLb = Number(load)
  const loadIsValid = load.trim() !== '' && loadLb >= 0 && loadLb <= MAX_LOAD_LB

  function submit(event: FormEvent) {
    event.preventDefault()
    setSubmitted(true)
    if (!origin || !destination || !departure || !loadIsValid) return
    onPlan({
      origin,
      destination,
      departure_local: departure,
      load_lb: loadLb,
      spacing_miles: spacing,
    })
  }

  function fillExample() {
    setOrigin(EXAMPLE.origin)
    setDestination(EXAMPLE.destination)
    setLoad('42000')
    setExampleKey((key) => key + 1)
  }

  const unchosen = submitted ? 'Search, then choose a place' : undefined
  return (
    <Stack component="form" noValidate onSubmit={submit} sx={{ gap: 2 }}>
      <PlaceSearch
        key={`origin-${exampleKey}`}
        label="Origin"
        place={origin}
        error={unchosen}
        onChange={setOrigin}
      />
      <PlaceSearch
        key={`destination-${exampleKey}`}
        label="Destination"
        place={destination}
        error={unchosen}
        onChange={setDestination}
      />
      <TextField
        label="Departure"
        type="datetime-local"
        size="small"
        value={departure}
        onChange={(event) => setDeparture(event.target.value)}
        error={submitted && !departure}
        helperText="Local time at the origin, up to 10 days ahead"
        slotProps={{ inputLabel: { shrink: true } }}
      />
      <Stack direction="row" sx={{ gap: 1.5 }}>
        <TextField
          label="Load (lb)"
          size="small"
          fullWidth
          value={load}
          onChange={(event) => setLoad(event.target.value.replace(/[^\d]/g, ''))}
          error={submitted && !loadIsValid}
          helperText="Cargo only, 0 to 45,000"
          slotProps={{ htmlInput: { inputMode: 'numeric' } }}
        />
        <TextField
          label="Checkpoint every"
          select
          size="small"
          fullWidth
          value={spacing}
          onChange={(event) => setSpacing(Number(event.target.value))}
          helperText="10 is most detailed"
        >
          {[10, 25, 50].map((miles) => (
            <MenuItem key={miles} value={miles}>
              {miles} miles
            </MenuItem>
          ))}
        </TextField>
      </Stack>
      <Button type="submit" variant="contained" size="large" disabled={busy} disableElevation>
        {busy ? 'Planning…' : 'Plan trip'}
      </Button>
      {!trip && (
        <Button onClick={fillExample} disabled={busy}>
          Fill in an example: Chicago to Denver
        </Button>
      )}
    </Stack>
  )
}

function tomorrowMorning() {
  const day = new Date()
  day.setDate(day.getDate() + 1)
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${day.getFullYear()}-${pad(day.getMonth() + 1)}-${pad(day.getDate())}T06:00`
}
