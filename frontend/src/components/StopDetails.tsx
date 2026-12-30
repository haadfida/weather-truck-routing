import Box from '@mui/material/Box'
import Typography from '@mui/material/Typography'

import type { Checkpoint } from '../api'
import { formatTime } from '../format'
import { levelInfo } from '../levels'

export default function StopDetails({ stop }: { stop: Checkpoint }) {
  const level = levelInfo(stop.level)
  const show = (value: number | null, digits: number, unit: string) =>
    value === null ? 'No data' : `${value.toFixed(digits)} ${unit}`
  const rows = [
    ['Gusts', show(stop.gust_mph, 0, 'mph')],
    ['Steady wind', show(stop.wind_mph, 0, 'mph')],
    ['Rain', show(stop.rain_in_hr, 2, 'in/hr')],
    ['Snow', show(stop.snow_in_hr, 2, 'in/hr')],
  ]
  return (
    <Box sx={{ minWidth: 200, color: 'text.primary' }}>
      <Box sx={{ display: 'flex', alignItems: 'center', gap: 1, mb: 0.5, pr: 2 }}>
        <Box
          sx={{
            px: 1,
            borderRadius: 1,
            fontWeight: 600,
            fontSize: '0.9rem',
            bgcolor: level.color,
            color: level.textColor,
          }}
        >
          {level.label}
        </Box>
        <Typography sx={{ fontWeight: 600 }}>
          Mile {Math.round(stop.mile).toLocaleString('en-US')}
        </Typography>
      </Box>
      <Typography variant="body2">Arrive {formatTime(stop.eta_utc, stop.timezone)}</Typography>
      <Typography variant="body2" sx={{ mb: 0.5 }}>
        {stop.reason}
      </Typography>
      <Box component="dl" sx={{ m: 0, display: 'grid', gridTemplateColumns: '1fr auto' }}>
        {rows.map(([name, value]) => (
          <Box key={name} sx={{ display: 'contents' }}>
            <Typography component="dt" variant="body2" color="text.secondary">
              {name}
            </Typography>
            <Typography component="dd" variant="body2" sx={{ m: 0, textAlign: 'right' }}>
              {value}
            </Typography>
          </Box>
        ))}
      </Box>
    </Box>
  )
}
