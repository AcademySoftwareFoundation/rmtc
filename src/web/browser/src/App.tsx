// SPDX-License-Identifier: Apache-2.0
// Copyright Contributors to the RMTC Project

import { useState } from 'react'
import SearchIcon from '@mui/icons-material/Search'
import { AppBar, Toolbar, Box, Container, TextField, Button, MenuItem } from '@mui/material'

import rmtcLogo from './assets/rmtc_letters.svg'
import DataTable, { toLabel } from './components/DataTable.tsx'
import type { Resource } from './api/client.ts'
import { RESOURCES } from './api/client.ts'


function App() {
  const [name, setName] = useState('')
  const [draft, setDraft] = useState('')
  const [resource, setResource] = useState<Resource>('entities')


  const onSearch = (e: React.FormEvent) => {
    e.preventDefault()
    setName(draft.trim())
  }

  return (
    <Box sx={{ height: '100dvh', display: 'flex', flexDirection: 'column' }}>
      <AppBar
        position="static"
        elevation={0}
        sx={{ bgcolor: 'background.paper', color: 'text.primary', 
              borderBottom: 1, borderColor: 'divider' }}
      >
        <Container maxWidth="lg" sx={{ p: 2 }}>
          <Toolbar 
            component="form" 
            onSubmit={onSearch}
            sx={{ gap: 1 }}
          >
            <Box component="img" src={rmtcLogo} alt="RMTC" sx={{ height : 48 }} />
            <TextField 
              id="search" 
              label="Search RMTC" 
              variant="outlined" 
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              sx={{ flex: 1 }}
            />
            <TextField
              select
              label="Type"
              value={resource}
              onChange={(e) => setResource(e.target.value as Resource)}
              sx={{ minWidth: 140 }}
            >
              {RESOURCES.map((resource) => (
                  <MenuItem key={resource} value={resource}>{toLabel(resource)}</MenuItem>
              ))}
            </TextField>
            <Button 
              type="submit" 
              variant="contained" 
              startIcon={<SearchIcon />}
              sx={{ height: 56, px: 3 }}
            >
              Search
            </Button>
          </Toolbar>
        </Container>
      </AppBar>
      <Container maxWidth="lg" sx={{ flex: 1, minHeight: 0, py: 2 }}>
        <DataTable name={name} resource={resource} />
      </Container>
    </Box>
  )
}

export default App
