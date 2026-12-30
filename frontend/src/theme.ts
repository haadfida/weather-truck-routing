import { createTheme } from '@mui/material/styles'

export const theme = createTheme({
  palette: {
    primary: { main: '#0b3d4a' },
    text: { primary: '#16272d', secondary: '#53656c' },
    background: { default: '#eef2f2', paper: '#ffffff' },
    divider: '#d9e0e1',
  },
  shape: { borderRadius: 8 },
  // Barlow is drawn after US highway signs.
  typography: {
    fontFamily: 'Barlow, system-ui, sans-serif',
    button: { textTransform: 'none', fontWeight: 600, fontSize: '1rem' },
  },
})
