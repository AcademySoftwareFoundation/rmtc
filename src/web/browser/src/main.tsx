// SPDX-License-Identifier: Apache-2.0
// Copyright Contributors to the RMTC Project

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.tsx'
import {
  QueryClient,
  QueryClientProvider,
} from '@tanstack/react-query'
import {ThemeProvider, createTheme } from '@mui/material/styles'
import CssBaseline from '@mui/material/CssBaseline'

import '@fontsource/ibm-plex-sans/400.css'
import '@fontsource/ibm-plex-sans/500.css'
import '@fontsource/ibm-plex-sans/600.css'

const queryClient = new QueryClient()

const theme = createTheme({ 
  palette: { 
    mode: 'light',
    primary:    { main: '#1F5C46' },
    background: { default: '#F7F7F5', paper: '#FFFFFF' },
    text:       { primary: '#16181A', secondary: '#5F6368' },
    divider:    '#E3E3DF',
  },
  typography: {
    fontFamily: '"IBM Plex Sans", system-ui, sans-serif',
    button: { textTransform: 'none', fontWeight: 600 },
  },
  shape: { borderRadius: 6 },
})

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ThemeProvider theme={theme}>
      <CssBaseline />
      <QueryClientProvider client={queryClient}>
        <App />
      </QueryClientProvider>
    </ThemeProvider>
  </StrictMode>
)
