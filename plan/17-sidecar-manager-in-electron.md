# Step 17 — Sidecar Manager in Electron Main Process

## Goal
Write a `SidecarManager` class that spawns the Python sidecar on app startup, reads its port from stdout, health-checks every 5 seconds, and restarts it on crash.

## Prerequisites
- Step 16 complete (sidecar starts and responds to curl)
- Step 14 complete (Electron IPC skeleton in place)

## Instructions

### 1. Create `app/src/main/SidecarManager.ts`

```typescript
import { spawn, ChildProcess } from 'child_process'
import path from 'path'
import http from 'http'
import { BrowserWindow } from 'electron'

const SIDECAR_SCRIPT = path.join(
  __dirname,
  '../../../nyc-tenant-data/sidecar/main.py'
)

const HEALTH_INTERVAL_MS = 5000
const STARTUP_TIMEOUT_MS = 30000

export class SidecarManager {
  private proc: ChildProcess | null = null
  private port: number | null = null
  private win: BrowserWindow
  private healthTimer: ReturnType<typeof setInterval> | null = null
  private starting = false

  constructor(win: BrowserWindow) {
    this.win = win
  }

  async start(): Promise<void> {
    if (this.starting) return
    this.starting = true
    this.notifyStatus('starting')

    return new Promise((resolve, reject) => {
      this.proc = spawn('python', [SIDECAR_SCRIPT], {
        env: { ...process.env },
        stdio: ['ignore', 'pipe', 'pipe'],
      })

      const startupTimeout = setTimeout(() => {
        reject(new Error('Sidecar startup timeout'))
      }, STARTUP_TIMEOUT_MS)

      this.proc.stdout!.on('data', (data: Buffer) => {
        const line = data.toString().trim()
        console.log('[sidecar stdout]', line)

        const match = line.match(/SIDECAR_PORT=(\d+)/)
        if (match) {
          this.port = parseInt(match[1], 10)
          clearTimeout(startupTimeout)
          this.starting = false
          this.notifyStatus('healthy')
          this.startHealthCheck()
          resolve()
        }
      })

      this.proc.stderr!.on('data', (data: Buffer) => {
        // uvicorn logs go to stderr — only log errors
        const msg = data.toString()
        if (msg.includes('ERROR') || msg.includes('Exception')) {
          console.error('[sidecar stderr]', msg)
        }
      })

      this.proc.on('exit', (code) => {
        console.warn(`[sidecar] exited with code ${code}`)
        this.port = null
        this.proc = null
        this.notifyStatus('crashed')
        this.stopHealthCheck()

        // Auto-restart after 2 seconds
        setTimeout(() => {
          console.log('[sidecar] restarting...')
          this.start().catch(console.error)
        }, 2000)
      })

      this.proc.on('error', (err) => {
        console.error('[sidecar] spawn error:', err)
        clearTimeout(startupTimeout)
        reject(err)
      })
    })
  }

  stop(): void {
    this.stopHealthCheck()
    if (this.proc) {
      this.proc.kill()
      this.proc = null
    }
    this.port = null
  }

  getPort(): number | null {
    return this.port
  }

  getBaseUrl(): string | null {
    return this.port ? `http://127.0.0.1:${this.port}` : null
  }

  async request(endpoint: string, body?: object): Promise<unknown> {
    const baseUrl = this.getBaseUrl()
    if (!baseUrl) throw new Error('Sidecar not ready')

    return new Promise((resolve, reject) => {
      const bodyStr = body ? JSON.stringify(body) : ''
      const options: http.RequestOptions = {
        hostname: '127.0.0.1',
        port: this.port!,
        path: endpoint,
        method: body ? 'POST' : 'GET',
        headers: body ? {
          'Content-Type': 'application/json',
          'Content-Length': Buffer.byteLength(bodyStr),
        } : {},
      }

      const req = http.request(options, (res) => {
        let data = ''
        res.on('data', chunk => { data += chunk })
        res.on('end', () => {
          try {
            resolve(JSON.parse(data))
          } catch {
            resolve(data)
          }
        })
      })

      req.on('error', reject)
      if (bodyStr) req.write(bodyStr)
      req.end()
    })
  }

  private startHealthCheck(): void {
    this.healthTimer = setInterval(async () => {
      try {
        await this.request('/health')
      } catch {
        console.warn('[sidecar] health check failed')
        this.notifyStatus('crashed')
        if (this.proc) {
          this.proc.kill()
        }
      }
    }, HEALTH_INTERVAL_MS)
  }

  private stopHealthCheck(): void {
    if (this.healthTimer) {
      clearInterval(this.healthTimer)
      this.healthTimer = null
    }
  }

  private notifyStatus(status: 'starting' | 'healthy' | 'crashed'): void {
    if (!this.win.isDestroyed()) {
      this.win.webContents.send('sidecar:status', status)
    }
  }
}
```

### 2. Update `app/src/main/main.ts`

```typescript
import { app, BrowserWindow, shell } from 'electron'
import path from 'path'
import { registerHandlers } from './ipc-handlers'
import { SidecarManager } from './SidecarManager'

let sidecar: SidecarManager | null = null

function createWindow() {
  const win = new BrowserWindow({
    width: 1280,
    height: 800,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  })

  sidecar = new SidecarManager(win)
  sidecar.start()
    .then(() => console.log('[main] sidecar started on port', sidecar!.getPort()))
    .catch(err => console.error('[main] sidecar failed to start:', err))

  registerHandlers(win, sidecar)

  if (process.env.NODE_ENV === 'development') {
    win.loadURL('http://localhost:5173')
    win.webContents.openDevTools()
  } else {
    win.loadFile(path.join(__dirname, '../renderer/index.html'))
  }

  return win
}

app.whenReady().then(createWindow)
app.on('window-all-closed', () => { sidecar?.stop(); if (process.platform !== 'darwin') app.quit() })
app.on('activate', () => { if (BrowserWindow.getAllWindows().length === 0) createWindow() })
```

### 3. Update `app/src/main/ipc-handlers.ts` to accept sidecar

Change signature:
```typescript
import { SidecarManager } from './SidecarManager'

export function registerHandlers(_win: BrowserWindow, sidecar: SidecarManager) {
  // existing handlers unchanged for now
}
```

### 4. Add a sidecar status indicator to the renderer

In `app/src/renderer/Layout.tsx`, add a small status dot in the sidebar footer:

```tsx
import { useEffect, useState } from 'react'

// Inside Layout component:
const [sidecarStatus, setSidecarStatus] = useState<'starting' | 'healthy' | 'crashed'>('starting')

useEffect(() => {
  window.api.on('sidecar:status', (status) => {
    setSidecarStatus(status as typeof sidecarStatus)
  })
}, [])

// Status indicator colors:
const statusColor = { starting: 'bg-yellow-400', healthy: 'bg-green-400', crashed: 'bg-red-500' }

// Add to sidebar bottom:
// <div className="mt-auto px-4 pb-4 flex items-center gap-2">
//   <div className={`w-2 h-2 rounded-full ${statusColor[sidecarStatus]}`} />
//   <span className="text-xs text-gray-400">
//     {sidecarStatus === 'healthy' ? 'Ready' : sidecarStatus === 'starting' ? 'Loading...' : 'Error'}
//   </span>
// </div>
```

## Verify Before Moving On

- [ ] Electron starts, sidecar spawns, and the sidebar status indicator turns green (healthy)
- [ ] Console shows `[main] sidecar started on port XXXXX`
- [ ] Kill the Python process manually: `taskkill /F /IM python.exe` → status dot turns red → 2 seconds later turns yellow → turns green again (auto-restart)
- [ ] No Python process leaks: after quitting Electron, confirm no `python` processes remain in Task Manager
- [ ] If Python is not installed, app starts without crashing — just stays in 'crashed' state
- [ ] Sidecar stderr output (uvicorn INFO logs) is NOT printed to Electron console (filtered out)

## Next Step
→ `18-wire-chat-query-ipc.md`
