import Alert from '@mui/material/Alert'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import LinearProgress from '@mui/material/LinearProgress'
import Typography from '@mui/material/Typography'
import { lazy, Suspense, useState } from 'react'

import { type Plan, planTrip, type TripRequest } from './api'
import Results from './components/Results'
import TimeSlider from './components/TimeSlider'
import TripForm from './components/TripForm'

// The map library is large, so the form shows without waiting for it.
const RouteMap = lazy(() => import('./components/RouteMap'))

export default function App() {
  const [trip, setTrip] = useState<TripRequest | null>(null)
  const [plan, setPlan] = useState<Plan | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [hour, setHour] = useState(0)
  const [editing, setEditing] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function submit(request: TripRequest) {
    setBusy(true)
    setError('')
    try {
      const result = await planTrip(request)
      const fastest = result.routes.find((route) => route.minutes_vs_fastest === 0)
      setTrip(request)
      setPlan(result)
      setSelectedId(result.recommended_route_id ?? fastest?.id ?? result.routes[0].id)
      setHour(0)
      setEditing(false)
    } catch (problem) {
      setError((problem as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Box
      sx={{
        display: 'grid',
        height: { md: '100dvh' },
        gridTemplateColumns: { xs: 'minmax(0, 1fr)', md: '380px minmax(0, 1fr)' },
        gridTemplateRows: { md: 'minmax(0, 1fr) auto' },
        gridTemplateAreas: {
          xs: '"map" "slider" "panel"',
          md: plan ? '"panel map" "panel slider"' : '"panel map" "panel map"',
        },
      }}
    >
      <Box
        component="main"
        sx={{
          gridArea: 'panel',
          overflowY: { md: 'auto' },
          p: 2,
          display: 'flex',
          flexDirection: 'column',
          gap: 2,
          borderRight: { md: 1 },
          borderColor: { md: 'divider' },
        }}
      >
        <div>
          <Typography component="h1" sx={{ fontSize: '1.6rem', fontWeight: 600, lineHeight: 1.2 }}>
            Safe Haul
          </Typography>
          <Typography color="text.secondary">
            Compare truck routes by the weather you’ll meet on the way.
          </Typography>
        </div>

        {trip && !editing ? (
          <Box sx={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <Typography>
              <strong>
                {trip.origin.label} to {trip.destination.label}
              </strong>
              <br />
              {trip.load_lb.toLocaleString('en-US')} lb, checkpoint every {trip.spacing_miles} miles
            </Typography>
            <Button onClick={() => setEditing(true)}>Edit</Button>
          </Box>
        ) : (
          <TripForm trip={trip} busy={busy} onPlan={submit} />
        )}

        {busy && (
          <Box role="status">
            <LinearProgress sx={{ mb: 1 }} />
            Finding routes and checking the weather along them. Long trips take about 10 seconds.
          </Box>
        )}
        {error && <Alert severity="error">{error}</Alert>}
        {plan && selectedId && !busy && (
          <Results plan={plan} selectedId={selectedId} onSelect={setSelectedId} />
        )}
      </Box>

      <Box sx={{ gridArea: 'map', position: 'relative', height: { xs: '46dvh', md: 'auto' } }}>
        <Suspense fallback={null}>
          <RouteMap plan={plan} selectedId={selectedId} hour={hour} onSelect={setSelectedId} />
        </Suspense>
      </Box>

      {plan && (
        <Box sx={{ gridArea: 'slider', bgcolor: 'background.paper' }}>
          <TimeSlider plan={plan} hour={hour} onChange={setHour} />
        </Box>
      )}
    </Box>
  )
}
