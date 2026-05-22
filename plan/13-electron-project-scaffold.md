# Step 13 — Electron Project Scaffold

## Goal
Create the Electron + React + TypeScript project structure. Configure security settings (contextIsolation, no nodeIntegration). Confirm a blank window opens.

## Prerequisites
- Steps 01–12 complete (data pipeline fully working)
- Node.js 20+ installed
- npm available

## Instructions

### 1. Initialize the project

From the repo root (`c:\Users\shcar\Documents\Projects\Right\`):

```bash
mkdir app
cd app
npm init -y
```

### 2. Install dependencies

```bash
npm install --save-dev electron electron-builder typescript ts-node @types/node
npm install --save-dev @electron-forge/cli
npm install react react-dom react-router-dom
npm install --save-dev @types/react @types/react-dom @types/react-router-dom
npm install --save-dev vite @vitejs/plugin-react
npm install better-sqlite3
npm install --save-dev @types/better-sqlite3
```

### 3. Create project structure

```
app/
  src/
    main/
      main.ts          # Electron main process
      preload.ts       # contextBridge
    renderer/
      index.html
      index.tsx        # React entry point
      App.tsx
  electron-builder.yml
  tsconfig.json
  tsconfig.main.json
  vite.config.ts
  package.json
```

### 4. Create `app/tsconfig.json`

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "ESNext",
    "moduleResolution": "bundler",
    "jsx": "react-jsx",
    "strict": true,
    "esModuleInterop": true,
    "skipLibCheck": true,
    "outDir": "dist/renderer"
  },
  "include": ["src/renderer/**/*"]
}
```

### 5. Create `app/tsconfig.main.json`

```json
{
  "compilerOptions": {
    "target": "ES2022",
    "module": "CommonJS",
    "moduleResolution": "node",
    "strict": true,
    "esModuleInterop": true,
    "skipLibCheck": true,
    "outDir": "dist/main"
  },
  "include": ["src/main/**/*"]
}
```

### 6. Create `app/vite.config.ts`

```typescript
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  root: 'src/renderer',
  build: {
    outDir: '../../dist/renderer',
    emptyOutDir: true,
  },
  base: './',
})
```

### 7. Create `app/src/main/main.ts`

```typescript
import { app, BrowserWindow } from 'electron'
import path from 'path'

const isDev = process.env.NODE_ENV === 'development'

function createWindow() {
  const win = new BrowserWindow({
    width: 1280,
    height: 800,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,   // needed for preload to use Node APIs
    },
  })

  if (isDev) {
    win.loadURL('http://localhost:5173')
    win.webContents.openDevTools()
  } else {
    win.loadFile(path.join(__dirname, '../renderer/index.html'))
  }
}

app.whenReady().then(createWindow)

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit()
})

app.on('activate', () => {
  if (BrowserWindow.getAllWindows().length === 0) createWindow()
})
```

### 8. Create `app/src/main/preload.ts`

```typescript
import { contextBridge, ipcRenderer } from 'electron'

contextBridge.exposeInMainWorld('api', {
  invoke: (channel: string, payload?: unknown) =>
    ipcRenderer.invoke(channel, payload),
  on: (channel: string, callback: (...args: unknown[]) => void) => {
    ipcRenderer.on(channel, (_event, ...args) => callback(...args))
  },
  off: (channel: string, callback: (...args: unknown[]) => void) => {
    ipcRenderer.removeListener(channel, callback)
  },
})
```

### 9. Create `app/src/renderer/index.html`

```html
<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Right — NYC Tenant Rights</title>
  </head>
  <body>
    <div id="root"></div>
    <script type="module" src="/index.tsx"></script>
  </body>
</html>
```

### 10. Create `app/src/renderer/index.tsx`

```tsx
import React from 'react'
import { createRoot } from 'react-dom/client'

const root = createRoot(document.getElementById('root')!)
root.render(
  <React.StrictMode>
    <div style={{ padding: 20, fontFamily: 'system-ui' }}>
      <h1>Right — NYC Tenant Rights</h1>
      <p>App loading...</p>
    </div>
  </React.StrictMode>
)
```

### 11. Update `app/package.json` scripts

```json
{
  "main": "dist/main/main.js",
  "scripts": {
    "dev:renderer": "vite",
    "dev:main": "tsc -p tsconfig.main.json --watch",
    "dev": "concurrently \"npm run dev:renderer\" \"npm run dev:main\" \"wait-on http://localhost:5173 && electron .\"",
    "build": "npm run build:main && npm run build:renderer",
    "build:main": "tsc -p tsconfig.main.json",
    "build:renderer": "vite build"
  }
}
```

Install concurrently and wait-on:
```bash
npm install --save-dev concurrently wait-on
```

### 12. Compile and run

```bash
# Compile main process
npx tsc -p tsconfig.main.json

# In one terminal: start Vite dev server
npx vite

# In another terminal: start Electron
NODE_ENV=development npx electron .
```

## Verify Before Moving On

- [ ] `npx tsc -p tsconfig.main.json` compiles without TypeScript errors
- [ ] Electron window opens with the stub "App loading..." text
- [ ] DevTools opens automatically in dev mode
- [ ] No "contextIsolation is disabled" warnings in console
- [ ] `window.api` is available in the DevTools console (type it — should return an object, not undefined)
- [ ] Window close button quits the app on Windows

## Next Step
→ `14-preload-and-ipc-skeleton.md`
