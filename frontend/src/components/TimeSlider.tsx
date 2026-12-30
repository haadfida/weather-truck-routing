import './TimeSlider.css'

import { type CSSProperties, memo } from 'react'

import type { Plan } from '../api'
import { formatTime, hourToTime } from '../format'
import { LEVELS } from '../levels'

type Props = { plan: Plan; hour: number; onChange: (hour: number) => void }

export default function TimeSlider({ plan, hour, onChange }: Props) {
  const last = plan.heatmap.hours - 1
  const time = formatTime(hourToTime(plan.heatmap.start_utc, hour), plan.origin_timezone)
  return (
    <div className="time-slider">
      <div className="time-slider-heading">
        <strong>{time}</strong>
        <span className="muted">{hour ? `${hour} h after departure` : 'Departure'}</span>
      </div>
      <input
        type="range"
        min={0}
        max={last}
        value={hour}
        onChange={(event) => onChange(Number(event.target.value))}
        aria-label="Forecast hour"
        aria-valuetext={time}
        style={{ '--done': `${(hour / last) * 100}%` } as CSSProperties}
      />
      <Legend />
    </div>
  )
}

/** Everything that stays the same while the slider moves. */
const Legend = memo(function Legend() {
  return (
    <>
      <div className="time-slider-marks" aria-hidden="true">
        {[0, 12, 24, 36, 48].map((hour) => (
          <span key={hour}>{hour} h</span>
        ))}
      </div>
      <div className="legend">
        {LEVELS.map((level) => (
          <span key={level.name}>
            <i style={{ background: level.color }} />
            {level.label}
          </span>
        ))}
      </div>
      <p className="muted" style={{ fontSize: '0.875rem' }}>
        Shading shows weather at the slider time. Checkpoints show weather when you arrive.
      </p>
    </>
  )
})
