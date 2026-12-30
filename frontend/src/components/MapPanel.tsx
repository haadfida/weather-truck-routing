import { lazy, memo, Suspense, useState } from 'react'

import type { Plan } from '../api'
import TimeSlider from './TimeSlider'

// The map library is large, so the form shows without waiting for it.
const RouteMap = lazy(() => import('./RouteMap'))

type Props = { plan: Plan | null; selectedId: string | null; onSelect: (id: string) => void }

/** The hour lives here, not in App, so moving the slider redraws only the map and slider. */
function MapPanel({ plan, selectedId, onSelect }: Props) {
  const [chosen, setChosen] = useState({ plan, hour: 0 })
  const hour = chosen.plan === plan ? chosen.hour : 0 // a new plan starts at departure
  return (
    <>
      <div className="map-area">
        <Suspense fallback={null}>
          <RouteMap plan={plan} selectedId={selectedId} hour={hour} onSelect={onSelect} />
        </Suspense>
      </div>
      {plan && (
        <div className="slider-area">
          <TimeSlider plan={plan} hour={hour} onChange={(hour) => setChosen({ plan, hour })} />
        </div>
      )}
    </>
  )
}

export default memo(MapPanel)
