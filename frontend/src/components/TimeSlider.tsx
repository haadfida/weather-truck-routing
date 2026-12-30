import Box from '@mui/material/Box'
import Slider from '@mui/material/Slider'
import Typography from '@mui/material/Typography'

import type { Plan } from '../api'
import { formatTime, hourToTime } from '../format'
import { LEVELS } from '../levels'

const MARKS = [0, 12, 24, 36, 48].map((hour) => ({ value: hour, label: `${hour} h` }))

type Props = { plan: Plan; hour: number; onChange: (hour: number) => void }

export default function TimeSlider({ plan, hour, onChange }: Props) {
  const timeAt = (value: number) =>
    formatTime(hourToTime(plan.heatmap.start_utc, value), plan.origin_timezone)
  return (
    <Box sx={{ px: 2.5, pt: 1.25, pb: 1 }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap' }}>
        <Typography sx={{ fontWeight: 600 }}>{timeAt(hour)}</Typography>
        <Typography color="text.secondary">
          {hour ? `${hour} h after departure` : 'Departure'}
        </Typography>
      </Box>
      <Slider
        value={hour}
        min={0}
        max={plan.heatmap.hours - 1}
        step={1}
        marks={MARKS}
        onChange={(_, value) => onChange(value as number)}
        aria-label="Forecast hour"
        getAriaValueText={timeAt}
        sx={{ mb: 1.5, '& .MuiSlider-thumb, & .MuiSlider-track': { transition: 'none' } }}
      />
      <Box sx={{ display: 'flex', flexWrap: 'wrap', columnGap: 1.5 }}>
        {LEVELS.map((level) => (
          <Typography key={level.name} variant="body2" component="span">
            <Box
              component="span"
              sx={{
                display: 'inline-block',
                width: 12,
                height: 12,
                borderRadius: '3px',
                bgcolor: level.color,
                mr: 0.5,
                verticalAlign: '-1px',
              }}
            />
            {level.label}
          </Typography>
        ))}
      </Box>
      <Typography variant="body2" color="text.secondary">
        Shading shows weather at the slider time. Checkpoints show weather when you arrive.
      </Typography>
    </Box>
  )
}
