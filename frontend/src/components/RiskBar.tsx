import Box from '@mui/material/Box'

import type { LevelName } from '../api'
import { LEVELS } from '../levels'

/** Shows how a route's miles split between the risk levels. */
export default function RiskBar({ miles }: { miles: Record<LevelName, number> }) {
  const used = LEVELS.filter((level) => miles[level.name] > 0)
  const text = used.map((level) => `${miles[level.name]} ${level.label}`).join(', ')
  return (
    <Box
      role="img"
      aria-label={`Miles by risk: ${text}`}
      sx={{ display: 'flex', gap: '2px', height: 8, borderRadius: 1, overflow: 'hidden' }}
    >
      {used.map((level) => (
        <Box
          key={level.name}
          sx={{ flexGrow: miles[level.name], minWidth: 3, bgcolor: level.color }}
        />
      ))}
    </Box>
  )
}
