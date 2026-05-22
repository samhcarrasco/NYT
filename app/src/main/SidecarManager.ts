import { spawn, ChildProcess } from 'child_process'
import path from 'path'
import http from 'http'
import { BrowserWindow } from 'electron'

const SIDECAR_SCRIPT = path.join(
  __dirname,
  '../../../nyc-tenant-data/sidecar/main.py'
)

const HEALTH_INTERVAL_MS = 5000
const STARTUP_TIMEOUT_MS = 120000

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
    this.healthFailCount = 0
    this.notifyStatus('starting')

    return new Promise((resolve, reject) => {
      this.proc = spawn('python', [SIDECAR_SCRIPT], {
        env: { ...process.env },
        stdio: ['ignore', 'pipe', 'pipe'],
      })

      const startupTimeout = setTimeout(() => {
        this.proc?.kill()
        reject(new Error('Sidecar startup timeout'))
      }, STARTUP_TIMEOUT_MS)

      this.proc.stdout!.on('data', (data: Buffer) => {
        const lines = data.toString().split('\n')
        for (const line of lines) {
          const trimmed = line.trim()
          if (!trimmed) continue
          console.log('[sidecar stdout]', trimmed)

          const match = trimmed.match(/SIDECAR_PORT=(\d+)/)
          if (match) {
            this.port = parseInt(match[1], 10)
          }

          if (trimmed.includes('Sidecar ready.') && this.port) {
            clearTimeout(startupTimeout)
            this.starting = false
            this.notifyStatus('healthy')
            this.startHealthCheck()
            resolve()
          }
        }
      })

      this.proc.stderr!.on('data', (data: Buffer) => {
        console.error('[sidecar stderr]', data.toString())
      })

      this.proc.on('exit', (code) => {
        console.warn(`[sidecar] exited with code ${code}`)
        this.port = null
        this.proc = null
        this.notifyStatus('crashed')
        this.stopHealthCheck()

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

  async requestWithTimeout(endpoint: string, timeoutMs: number): Promise<unknown> {
    return new Promise((resolve, reject) => {
      const options: http.RequestOptions = {
        hostname: '127.0.0.1',
        port: this.port!,
        path: endpoint,
        method: 'GET',
      }
      const req = http.request(options, (res) => {
        let data = ''
        res.on('data', chunk => { data += chunk })
        res.on('end', () => {
          try { resolve(JSON.parse(data)) } catch { resolve(data) }
        })
      })
      req.setTimeout(timeoutMs, () => { req.destroy(); reject(new Error('timeout')) })
      req.on('error', reject)
      req.end()
    })
  }

  async request(endpoint: string, body?: object): Promise<unknown> {
    if (!this.port) throw new Error('Sidecar not ready')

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
          try { resolve(JSON.parse(data)) } catch { resolve(data) }
        })
      })

      req.on('error', reject)
      if (bodyStr) req.write(bodyStr)
      req.end()
    })
  }

  async streamRequest(
    endpoint: string,
    body: object,
    onData: (data: Record<string, unknown>) => void
  ): Promise<void> {
    if (!this.port) throw new Error('Sidecar not ready')
    return new Promise((resolve, reject) => {
      const bodyStr = JSON.stringify(body)
      const options: http.RequestOptions = {
        hostname: '127.0.0.1',
        port: this.port!,
        path: endpoint,
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Content-Length': Buffer.byteLength(bodyStr),
        },
      }
      const req = http.request(options, (res) => {
        let buffer = ''
        res.on('data', (chunk: Buffer) => {
          buffer += chunk.toString()
          // SSE events are separated by \n\n
          const parts = buffer.split('\n\n')
          buffer = parts.pop() || ''
          for (const part of parts) {
            for (const line of part.split('\n')) {
              if (line.startsWith('data: ')) {
                try { onData(JSON.parse(line.slice(6))) } catch { /* skip malformed */ }
              }
            }
          }
        })
        res.on('end', () => resolve())
        res.on('error', reject)
      })
      req.on('error', reject)
      req.write(bodyStr)
      req.end()
    })
  }

  private healthFailCount = 0

  private startHealthCheck(): void {
    this.healthTimer = setInterval(async () => {
      try {
        await this.requestWithTimeout('/health', 3000)
        this.healthFailCount = 0
      } catch {
        this.healthFailCount++
        console.warn(`[sidecar] health check failed (${this.healthFailCount})`)
        if (this.healthFailCount >= 2) {
          this.notifyStatus('crashed')
          if (this.proc) this.proc.kill()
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
