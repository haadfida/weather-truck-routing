import Box from '@mui/material/Box'
import ButtonBase from '@mui/material/ButtonBase'
import Typography from '@mui/material/Typography'
import { memo } from 'react'

import type { Route } from '../api'
import { formatDuration } from '../format'
import { LEVELS } from '../levels'
import RiskBar from './RiskBar'

type Props = {
  route: Route
  selected: boolean
  recommended: boolean
  onSelect: (id: string) => void
}

function RouteCard({ route, selected, recommended, onSelect }: Props) {
  const extra = route.minutes_vs_fastest
  return (
    <ButtonBase
      onClick={() => onSelect(route.id)}
      aria-pressed={selected}
      sx={{
        display: 'block',
        width: '100%',
        textAlign: 'left',
        p: 1.75,
        borderRadius: 1,
        bgcolor: 'background.paper',
        border: '2px solid',
        borderColor: selected ? 'primary.main' : 'divider',
        '&:focus-visible': { outline: '3px solid #f2b82e' },
      }}
    >
      <Box sx={{ display: 'flex', justifyContent: 'space-between', gap: 1 }}>
        <Typography sx={{ fontWeight: 600 }}>{route.label}</Typography>
        {recommended && (
          <Typography variant="body2" sx={{ fontWeight: 600, color: 'primary.main' }}>
            Recommended
          </Typography>
        )}
      </Box>
      <Typography sx={{ fontSize: '1.5rem', fontWeight: 600, lineHeight: 1.3 }}>
        {formatDuration(route.duration_minutes)}
      </Typography>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
        {route.distance_miles.toLocaleString('en-US')} miles,{' '}
        {extra ? `${formatDuration(extra)} slower than the fastest` : 'fastest'}
      </Typography>
      <RiskBar miles={route.miles_by_level} />
      <Box sx={{ display: 'flex', flexWrap: 'wrap', columnGap: 1.5, mt: 0.75 }}>
        {LEVELS.filter((level) => route.miles_by_level[level.name] > 0).map((level) => (
          <Typography key={level.name} variant="body2">
            <Box
              component="span"
              sx={{
                display: 'inline-block',
                width: 9,
                height: 9,
                borderRadius: '50%',
                bgcolor: level.color,
                mr: 0.5,
              }}
            />
            {level.label} {route.miles_by_level[level.name].toLocaleString('en-US')} mi
          </Typography>
        ))}
      </Box>
      <Typography variant="body2" color="text.secondary">
        Average risk{' '}
        {route.average_risk === null ? 'unknown' : `${route.average_risk.toFixed(2)} out of 4`}
      </Typography>
    </ButtonBase>
  )
}

export default memo(RouteCard)
