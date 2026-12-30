import SearchIcon from '@mui/icons-material/Search'
import CircularProgress from '@mui/material/CircularProgress'
import IconButton from '@mui/material/IconButton'
import InputAdornment from '@mui/material/InputAdornment'
import List from '@mui/material/List'
import ListItemButton from '@mui/material/ListItemButton'
import Paper from '@mui/material/Paper'
import TextField from '@mui/material/TextField'
import { useState } from 'react'

import { type Place, searchPlaces } from '../api'

type Props = {
  label: string
  place: Place | null
  error?: string
  onChange: (place: Place | null) => void
}

export default function PlaceSearch({ label, place, error, onChange }: Props) {
  const [text, setText] = useState(place?.label ?? '')
  const [results, setResults] = useState<Place[]>([])
  const [searching, setSearching] = useState(false)
  const [problem, setProblem] = useState('')

  function choose(chosen: Place) {
    setText(chosen.label)
    setResults([])
    onChange(chosen)
  }

  async function search() {
    if (searching || place || !text.trim()) return
    setSearching(true)
    setProblem('')
    try {
      const found = await searchPlaces(text)
      if (found.length === 1) choose(found[0])
      else setResults(found)
      if (!found.length) setProblem('No US place found. Try a city and state.')
    } catch (error) {
      setProblem((error as Error).message)
    } finally {
      setSearching(false)
    }
  }

  const message = problem || (!place && error)
  return (
    <div>
      <TextField
        label={label}
        value={text}
        fullWidth
        size="small"
        autoComplete="off"
        placeholder="City or address"
        disabled={searching}
        error={Boolean(message)}
        helperText={message || (results.length ? 'Choose one:' : undefined)}
        onChange={(event) => {
          setText(event.target.value)
          setResults([])
          setProblem('')
          onChange(null)
        }}
        onKeyDown={(event) => {
          if (event.key === 'Enter' && !place) {
            event.preventDefault()
            search()
          }
        }}
        slotProps={{
          input: {
            endAdornment: (
              <InputAdornment position="end">
                {searching ? (
                  <CircularProgress size={20} />
                ) : (
                  <IconButton
                    edge="end"
                    aria-label={`Search ${label.toLowerCase()}`}
                    onClick={search}
                  >
                    <SearchIcon />
                  </IconButton>
                )}
              </InputAdornment>
            ),
          },
        }}
      />
      {results.length > 0 && (
        <Paper variant="outlined" sx={{ mt: 0.5 }}>
          <List dense disablePadding aria-label={`${label} results`}>
            {results.map((result) => (
              <ListItemButton key={result.label} onClick={() => choose(result)}>
                {result.label}
              </ListItemButton>
            ))}
          </List>
        </Paper>
      )}
    </div>
  )
}
