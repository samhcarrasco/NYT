# Step 31 — First-Run Experience

## Goal
On first launch, show an onboarding screen that explains the app, displays ingest progress source-by-source, and only enters the main UI once the knowledge base is ready.

## Prerequisites
- Step 26 complete (all main screens working)
- Step 17 complete (sidecar manager with status events)

## Instructions

### 1. Detect first run in main process

In `app/src/main/settings.ts`, add:

```typescript
export function isFirstRun(): boolean {
  const settings = readSettingsFile()
  return !(settings as any).onboarding_complete
}

export function markOnboardingComplete(): void {
  const settings = readSettingsFile()
  ;(settings as any).onboarding_complete = true
  writeSettingsFile(settings as any)
}
```

### 2. Add onboarding IPC handlers

In `ipc-handlers.ts`:

```typescript
import { isFirstRun, markOnboardingComplete } from './settings'

ipcMain.handle('onboarding:is-first-run', async () => {
  return { firstRun: isFirstRun() }
})

ipcMain.handle('onboarding:complete', async () => {
  markOnboardingComplete()
  return { ok: true }
})
```

Add `ingest:progress` event relay in the sidecar manager. When the sidecar reports ingest progress via SSE, forward it to the renderer:

In `SidecarManager.ts`, add a method:

```typescript
async watchIngestProgress(jobId: string, onProgress: (data: object) => void): Promise<void> {
  return this.streamRequest(`/ingest/stream/${jobId}`, {}, onProgress)
}
```

And add the `/ingest` endpoint + streaming in sidecar:

```python
import asyncio
import json

@app.post("/ingest")
async def trigger_ingest():
    """Start background ingest, return job_id."""
    import uuid
    job_id = str(uuid.uuid4())
    asyncio.create_task(_run_ingest(job_id))
    return {"job_id": job_id}

_ingest_progress: dict[str, list] = {}

async def _run_ingest(job_id: str):
    _ingest_progress[job_id] = []
    # Import and run ingest pipeline
    import sys
    sys.path.insert(0, str(PIPELINE_DIR))
    from ingest_all import ingest_all
    # ingest_all is sync — run in threadpool
    import asyncio
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, ingest_all)
    _ingest_progress[job_id].append({"done": True})

@app.get("/ingest/stream/{job_id}")
async def ingest_stream(job_id: str):
    async def gen():
        while True:
            events = _ingest_progress.get(job_id, [])
            for event in events:
                yield f"data: {json.dumps(event)}\n\n"
                if event.get("done"):
                    return
            await asyncio.sleep(0.5)
    return StreamingResponse(gen(), media_type="text/event-stream")
```

### 3. Create `app/src/renderer/screens/Onboarding.tsx`

```tsx
import { useState, useEffect } from 'react'

interface Props {
  onComplete: () => void
}

export default function Onboarding({ onComplete }: Props) {
  const [phase, setPhase] = useState<'welcome' | 'preparing' | 'ready'>('welcome')
  const [sidecarStatus, setSidecarStatus] = useState<'starting' | 'healthy' | 'crashed'>('starting')
  const [corpusStatus, setCorpusStatus] = useState<{ chunks_total: number; embedded: number } | null>(null)

  useEffect(() => {
    window.api.on('sidecar:status', (status) => {
      setSidecarStatus(status as any)
      if (status === 'healthy') {
        checkCorpus()
      }
    })
  }, [])

  async function checkCorpus() {
    const status = await window.api.invoke('corpus:status') as { chunks_total: number; embedded: number }
    setCorpusStatus(status)
    if (status.chunks_total > 0 && status.embedded > 0) {
      setPhase('ready')
    } else {
      setPhase('preparing')
    }
  }

  async function startPreparing() {
    setPhase('preparing')
    await window.api.invoke('corpus:ingest', {})
    // Poll corpus status
    const interval = setInterval(async () => {
      const status = await window.api.invoke('corpus:status') as { chunks_total: number; embedded: number }
      setCorpusStatus(status)
      if (status.embedded > 0) {
        clearInterval(interval)
        setPhase('ready')
      }
    }, 2000)
  }

  async function finish() {
    await window.api.invoke('onboarding:complete')
    onComplete()
  }

  return (
    <div className="min-h-screen bg-gray-900 flex items-center justify-center p-8">
      <div className="max-w-lg w-full">
        {/* Logo */}
        <div className="mb-8 text-center">
          <h1 className="text-4xl font-bold text-white mb-2">Right</h1>
          <p className="text-gray-400">NYC Tenant Rights Assistant</p>
        </div>

        {phase === 'welcome' && (
          <div className="bg-gray-800 rounded-xl p-6 space-y-4">
            <h2 className="text-xl font-semibold text-white">Welcome</h2>
            <div className="space-y-3 text-sm text-gray-300">
              <p>Right helps NYC renters understand their tenant rights.</p>
              <p>✓ Runs entirely on your computer — no account required</p>
              <p>✓ Sources include HCR fact sheets, NY statutes, HPD guides</p>
              <p>✓ Upload your lease or notices for context-aware answers</p>
              <p className="text-yellow-400 text-xs mt-4">
                ⚠ This app provides general legal information, not legal advice.
                For urgent situations, contact Legal Services NYC: 917-661-4500.
              </p>
            </div>

            <div className="pt-4">
              {sidecarStatus === 'starting' ? (
                <p className="text-gray-400 text-sm">Loading knowledge base engine...</p>
              ) : sidecarStatus === 'crashed' ? (
                <p className="text-red-400 text-sm">
                  Could not start the knowledge base engine. Make sure Python is installed.
                </p>
              ) : (
                <button
                  onClick={startPreparing}
                  className="w-full py-3 bg-blue-600 text-white rounded-lg font-medium hover:bg-blue-700 transition-colors"
                >
                  Get started →
                </button>
              )}
            </div>
          </div>
        )}

        {phase === 'preparing' && (
          <div className="bg-gray-800 rounded-xl p-6 space-y-4">
            <h2 className="text-xl font-semibold text-white">Building knowledge base...</h2>
            <p className="text-sm text-gray-400">
              Indexing tenant rights sources. This takes about 2–5 minutes on first run.
            </p>
            {corpusStatus && (
              <div className="space-y-2">
                <div className="flex justify-between text-sm text-gray-300">
                  <span>Sources processed</span>
                  <span>{corpusStatus.chunks_total.toLocaleString()} chunks</span>
                </div>
                <div className="flex justify-between text-sm text-gray-300">
                  <span>Embeddings generated</span>
                  <span>{corpusStatus.embedded.toLocaleString()}</span>
                </div>
                {corpusStatus.chunks_total > 0 && (
                  <div className="w-full bg-gray-700 rounded-full h-2 mt-2">
                    <div
                      className="bg-blue-500 h-2 rounded-full transition-all"
                      style={{ width: `${Math.min(100, (corpusStatus.embedded / Math.max(corpusStatus.chunks_total, 1)) * 100)}%` }}
                    />
                  </div>
                )}
              </div>
            )}
            {!corpusStatus && (
              <div className="flex gap-1 mt-2">
                {[0, 1, 2].map(i => (
                  <div key={i} className="w-2 h-2 bg-blue-400 rounded-full animate-bounce" style={{ animationDelay: `${i * 0.2}s` }} />
                ))}
              </div>
            )}
          </div>
        )}

        {phase === 'ready' && (
          <div className="bg-gray-800 rounded-xl p-6 space-y-4 text-center">
            <div className="text-5xl mb-2">✓</div>
            <h2 className="text-xl font-semibold text-white">Ready</h2>
            <p className="text-sm text-gray-400">
              Knowledge base loaded with {corpusStatus?.chunks_total.toLocaleString()} chunks from{' '}
              NYC and NY State tenant rights sources.
            </p>
            <button
              onClick={finish}
              className="w-full py-3 bg-blue-600 text-white rounded-lg font-medium hover:bg-blue-700 transition-colors"
            >
              Start using Right →
            </button>
          </div>
        )}
      </div>
    </div>
  )
}
```

### 4. Wrap `index.tsx` with first-run check

```tsx
import Onboarding from './screens/Onboarding'

function App() {
  const [showOnboarding, setShowOnboarding] = useState(true)
  const [checkingFirstRun, setCheckingFirstRun] = useState(true)

  useEffect(() => {
    window.api.invoke('onboarding:is-first-run').then((r: any) => {
      setShowOnboarding(r.firstRun)
      setCheckingFirstRun(false)
    })
  }, [])

  if (checkingFirstRun) return null
  if (showOnboarding) return <Onboarding onComplete={() => setShowOnboarding(false)} />

  return (
    <MemoryRouter>
      <AppProvider>
        <Routes>
          {/* ... existing routes */}
        </Routes>
      </AppProvider>
    </MemoryRouter>
  )
}
```

## Verify Before Moving On

- [ ] First launch (with no `settings.json`) shows Onboarding screen, not Chat
- [ ] Sidecar status dot turns green before "Get started" button appears
- [ ] Clicking "Get started" starts ingest progress bar
- [ ] Progress bar fills as embeddings are generated
- [ ] On completion, "Ready" screen shows correct chunk count
- [ ] Clicking "Start using Right →" enters main UI and never shows onboarding again
- [ ] Second launch skips onboarding completely (goes straight to Chat)
- [ ] If Python is missing, crash state is shown with helpful message

## Next Step
→ `32-legal-disclaimer.md`
