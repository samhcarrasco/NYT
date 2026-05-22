import React from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
import './index.css'
import Layout from './Layout'
import { AppProvider } from './AppContext'
import Chat from './screens/Chat'
import MyDocuments from './screens/MyDocuments'
import BuildingLookup from './screens/BuildingLookup'
import SourceLibrary from './screens/SourceLibrary'
import Settings from './screens/Settings'

createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <AppProvider>
    <MemoryRouter>
      <Routes>
        <Route path="/" element={<Layout />}>
          <Route index element={<Chat />} />
          <Route path="documents" element={<MyDocuments />} />
          <Route path="building" element={<BuildingLookup />} />
          <Route path="sources" element={<SourceLibrary />} />
          <Route path="settings" element={<Settings />} />
        </Route>
      </Routes>
    </MemoryRouter>
    </AppProvider>
  </React.StrictMode>
)
