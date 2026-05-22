# Step 14 — Preload and IPC Skeleton

## Goal
Register all IPC channel handlers in the main process returning mock/stub data. Confirm that the renderer can call any channel and get a response.

## Prerequisites
- Step 13 complete (Electron window opens)

## Instructions

### 1. Create `app/src/main/ipc-handlers.ts`

This file registers all IPC channels in one place. All handlers return stubs for now — they'll be wired to the real sidecar in step 18.

```typescript
import { ipcMain, BrowserWindow } from 'electron'

export function registerHandlers(_win: BrowserWindow) {

  // ── Chat ──────────────────────────────────────────────
  ipcMain.handle('chat:query', async (_e, payload: {
    query: string
    conversation_id: string
    user_doc_ids?: number[]
    stream?: boolean
  }) => {
    console.log('[IPC] chat:query', payload.query.slice(0, 60))
    return {
      response: `[STUB] Answer for: "${payload.query}"`,
      citations: [
        { label: '[1]', source_id: 'stub_source', heading_path: 'Stub Section', authority_level: 'explanatory', url: '', excerpt: 'Stub text.' }
      ],
      escalation: null,
      confidence: 0.85,
    }
  })

  ipcMain.handle('chat:history', async () => {
    return []  // empty list
  })

  ipcMain.handle('chat:get-turns', async (_e, { conversation_id }: { conversation_id: string }) => {
    console.log('[IPC] chat:get-turns', conversation_id)
    return []
  })

  ipcMain.handle('chat:delete', async (_e, { conversation_id }: { conversation_id: string }) => {
    console.log('[IPC] chat:delete', conversation_id)
    return { ok: true }
  })

  // ── Documents ─────────────────────────────────────────
  ipcMain.handle('docs:upload', async (_e, { file_path, doc_type }: { file_path: string, doc_type: string }) => {
    console.log('[IPC] docs:upload', file_path)
    return { user_doc_id: 1 }
  })

  ipcMain.handle('docs:list', async () => {
    return []
  })

  ipcMain.handle('docs:delete', async (_e, { user_doc_id }: { user_doc_id: number }) => {
    console.log('[IPC] docs:delete', user_doc_id)
    return { ok: true }
  })

  // ── Building Lookup ───────────────────────────────────
  ipcMain.handle('building:lookup', async (_e, { address }: { address: string }) => {
    console.log('[IPC] building:lookup', address)
    return {
      violations: [
        { class: 'B', novdescription: 'STUB: Missing smoke detector', currentstatus: 'OPEN', inspectiondate: '2024-01-01', rentimpairing: 'N', apartment: '2A' }
      ],
      complaints: [],
      registrations: [],
    }
  })

  // ── Corpus ────────────────────────────────────────────
  ipcMain.handle('corpus:status', async () => {
    return {
      total_chunks: 0,
      embedded: 0,
      sources_ok: 0,
      sources_error: 0,
      sources_pending: 0,
    }
  })

  ipcMain.handle('corpus:ingest', async (_e, { source_ids }: { source_ids?: string[] }) => {
    console.log('[IPC] corpus:ingest', source_ids)
    return { job_id: 'stub-job-1' }
  })

  // ── Settings ──────────────────────────────────────────
  ipcMain.handle('settings:get', async () => {
    return {
      llm_mode: 'copy',         // 'copy' | 'claude_code' | 'byok'
      byok_api_key: '',
      embedding_model: 'all-MiniLM-L6-v2',
      data_dir: '',
    }
  })

  ipcMain.handle('settings:set', async (_e, { key, value }: { key: string, value: unknown }) => {
    console.log('[IPC] settings:set', key, value)
    return { ok: true }
  })
}
```

### 2. Update `app/src/main/main.ts` to register handlers

```typescript
// Add to main.ts, import at top:
import { registerHandlers } from './ipc-handlers'

// Inside createWindow(), after win is created:
registerHandlers(win)
```

### 3. Add TypeScript types for window.api in renderer

Create `app/src/renderer/global.d.ts`:

```typescript
interface Citation {
  label: string
  source_id: string
  heading_path: string
  law_citation?: string
  authority_level: string
  url: string
  excerpt: string
}

interface Window {
  api: {
    invoke(channel: 'chat:query', payload: {
      query: string
      conversation_id: string
      user_doc_ids?: number[]
      stream?: boolean
    }): Promise<{ response: string; citations: Citation[]; escalation: string | null; confidence: number }>

    invoke(channel: 'chat:history'): Promise<{ conversation_id: string; title: string; updated_at: string }[]>

    invoke(channel: 'building:lookup', payload: { address: string }): Promise<{
      violations: object[]
      complaints: object[]
      registrations: object[]
    }>

    invoke(channel: 'corpus:status'): Promise<{
      total_chunks: number
      embedded: number
      sources_ok: number
    }>

    invoke(channel: string, payload?: unknown): Promise<unknown>

    on(channel: string, callback: (...args: unknown[]) => void): void
    off(channel: string, callback: (...args: unknown[]) => void): void
  }
}
```

### 4. Test IPC from DevTools

Open Electron DevTools console and run:

```javascript
// Test chat:query
window.api.invoke('chat:query', {
  query: 'test question',
  conversation_id: 'test-123'
}).then(r => console.log(r))

// Test building:lookup
window.api.invoke('building:lookup', { address: '123 Main Street' })
  .then(r => console.log(r))

// Test corpus:status
window.api.invoke('corpus:status').then(r => console.log(r))
```

All three should return stub data without errors.

## Verify Before Moving On

- [ ] TypeScript compiles without errors after changes to `main.ts`
- [ ] Electron window opens and shows no console errors
- [ ] `window.api.invoke('chat:query', {...})` in DevTools returns the stub response object
- [ ] `window.api.invoke('building:lookup', {...})` returns stub violations array
- [ ] `window.api.invoke('corpus:status')` returns status object
- [ ] `window.api.on('stream:chunk', cb)` does not throw (even though nothing sends it yet)
- [ ] All IPC channels are registered — if you call an unregistered channel name you get a clear error, not a hang

## Next Step
→ `15-react-router-and-screen-stubs.md`
