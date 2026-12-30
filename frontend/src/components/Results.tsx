import Alert from '@mui/material/Alert'
import Stack from '@mui/material/Stack'
import Typography from '@mui/material/Typography'
import { memo } from 'react'

import type { Plan } from '../api'
import RouteCard from './RouteCard'

type Props = { plan: Plan; selectedId: string; onSelect: (id: string) => void }

function Results({ plan, selectedId, onSelect }: Props) {
  const best = plan.routes.find((route) => route.id === plan.recommended_route_id)
  const ranked = [...plan.routes].sort((a, b) => a.rank - b.rank)
  return (
    <Stack sx={{ gap: 1.5 }}>
      <Alert severity={best ? 'success' : 'error'} variant="filled" icon={false}
        sx={best ? { bgcolor: 'primary.main' } : undefined}>
        <Typography component="h2" sx={{ fontSize: '1.2rem', fontWeight: 600 }}>
          {best ? `Take ${best.label.replace(/^via /, '')}` : 'No route recommended'}
        </Typography>
        {plan.recommendation}
      </Alert>
      {plan.warnings.map((warning) => (
        <Alert key={warning} severity="warning" sx={{ py: 0 }}>
          {warning}
        </Alert>
      ))}
      {ranked.map((route) => (
        <RouteCard
          key={route.id}
          route={route}
          selected={route.id === selectedId}
          recommended={route === best}
          onSelect={onSelect}
        />
      ))}
    </Stack>
  )
}

export default memo(Results)
