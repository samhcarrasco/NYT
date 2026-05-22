# Step 15 — React Router and Screen Stubs

## Goal
Set up React Router with navigation to all 5 screens. Each screen is a stub with a title and placeholder content. Navigation between screens works.

## Prerequisites
- Step 14 complete (IPC skeleton registered)

## Instructions

### 1. Install Tailwind CSS

```bash
cd app
npm install --save-dev tailwindcss postcss autoprefixer
npx tailwindcss init -p
```

Update `tailwind.config.js`:
```js
export default {
  content: ['./src/renderer/**/*.{ts,tsx,html}'],
  theme: { extend: {} },
  plugins: [],
}
```

Create `app/src/renderer/index.css`:
```css
@tailwind base;
@tailwind components;
@tailwind utilities;
```

Import in `index.tsx`:
```tsx
import './index.css'
```

### 2. Create screen stub components

Create `app/src/renderer/screens/Chat.tsx`:
```tsx
export default function Chat() {
  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold mb-4">Ask a Question</h1>
      <div className="bg-gray-100 rounded p-4 h-64 mb-4 flex items-center justify-center text-gray-400">
        Chat messages will appear here
      </div>
      <input
        className="w-full border rounded p-2"
        placeholder="Type your question..."
        disabled
      />
    </div>
  )
}
```

Create `app/src/renderer/screens/MyDocuments.tsx`:
```tsx
export default function MyDocuments() {
  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold mb-4">My Documents</h1>
      <div className="border-2 border-dashed border-gray-300 rounded p-12 text-center text-gray-400">
        Drop files here or click to upload
      </div>
    </div>
  )
}
```

Create `app/src/renderer/screens/BuildingLookup.tsx`:
```tsx
export default function BuildingLookup() {
  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold mb-4">Building Lookup</h1>
      <input
        className="w-full border rounded p-2 mb-4"
        placeholder="Enter address (e.g. 123 Main Street Brooklyn)"
        disabled
      />
    </div>
  )
}
```

Create `app/src/renderer/screens/SourceLibrary.tsx`:
```tsx
export default function SourceLibrary() {
  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold mb-4">Source Library</h1>
      <p className="text-gray-500">All tenant rights sources will be listed here.</p>
    </div>
  )
}
```

Create `app/src/renderer/screens/Settings.tsx`:
```tsx
export default function Settings() {
  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold mb-4">Settings</h1>
      <p className="text-gray-500">App settings will appear here.</p>
    </div>
  )
}
```

### 3. Create `app/src/renderer/Layout.tsx`

```tsx
import { NavLink, Outlet } from 'react-router-dom'

const NAV_ITEMS = [
  { to: '/', label: 'Ask', icon: '💬' },
  { to: '/documents', label: 'My Documents', icon: '📄' },
  { to: '/building', label: 'Building Lookup', icon: '🏢' },
  { to: '/sources', label: 'Source Library', icon: '📚' },
  { to: '/settings', label: 'Settings', icon: '⚙️' },
]

export default function Layout() {
  return (
    <div className="flex h-screen bg-white">
      {/* Sidebar */}
      <nav className="w-48 bg-gray-900 text-white flex flex-col py-4 shrink-0">
        <div className="px-4 mb-6">
          <h2 className="text-lg font-bold text-blue-400">Right</h2>
          <p className="text-xs text-gray-400">NYC Tenant Rights</p>
        </div>
        {NAV_ITEMS.map(item => (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === '/'}
            className={({ isActive }) =>
              `flex items-center gap-3 px-4 py-2 text-sm transition-colors ${
                isActive
                  ? 'bg-blue-600 text-white'
                  : 'text-gray-300 hover:bg-gray-800'
              }`
            }
          >
            <span>{item.icon}</span>
            <span>{item.label}</span>
          </NavLink>
        ))}
      </nav>

      {/* Main content */}
      <main className="flex-1 overflow-auto">
        <Outlet />
      </main>
    </div>
  )
}
```

### 4. Update `app/src/renderer/index.tsx` with router

```tsx
import React from 'react'
import { createRoot } from 'react-dom/client'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
import './index.css'
import Layout from './Layout'
import Chat from './screens/Chat'
import MyDocuments from './screens/MyDocuments'
import BuildingLookup from './screens/BuildingLookup'
import SourceLibrary from './screens/SourceLibrary'
import Settings from './screens/Settings'

createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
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
  </React.StrictMode>
)
```

Note: Use `MemoryRouter` (not `BrowserRouter` or `HashRouter`) for Electron — there's no real URL bar.

## Verify Before Moving On

- [ ] App compiles and renders the sidebar navigation
- [ ] Clicking each nav item changes the main content area to the correct stub screen
- [ ] Active nav item has a blue highlight
- [ ] No React Router console errors
- [ ] App renders without white flash (CSS loads with the component)
- [ ] Sidebar and content area fill the full window height
- [ ] Navigation works in both dev mode (Vite) and compiled Electron

## Next Step
→ `16-fastapi-sidecar-skeleton.md`
