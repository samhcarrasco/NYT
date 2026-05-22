import { ipcMain, BrowserWindow, shell, app } from 'electron'
import fs from 'fs'
import path from 'path'
import { SidecarManager } from './SidecarManager'

// ── Settings persistence ──────────────────────────────────
const SETTINGS_PATH = path.join(app.getPath('userData'), 'right-settings.json')

interface Settings {
  llm_mode: 'claude_cli' | 'codex_cli' | 'copy'
  [key: string]: unknown
}

function readSettingsFile(): Settings {
  try {
    return JSON.parse(fs.readFileSync(SETTINGS_PATH, 'utf8')) as Settings
  } catch {
    return { llm_mode: 'claude_cli' }
  }
}

function writeSettingsFile(settings: Settings): void {
  fs.writeFileSync(SETTINGS_PATH, JSON.stringify(settings, null, 2))
}

export function registerHandlers(_win: BrowserWindow, _sidecar: SidecarManager) {

  // ── Chat ──────────────────────────────────────────────
  ipcMain.handle('chat:query', async (_e, payload: {
    query: string
    conversation_id: string
    user_doc_ids?: number[]
    stream?: boolean
  }) => {
    console.log('[IPC] chat:query', payload.query.slice(0, 60))
    const settings = readSettingsFile()
    const llmMode = settings.llm_mode ?? 'claude_cli'

    if (payload.stream) {
      let escalationMessage: string | null = null

      try {
        await _sidecar.streamRequest(
          '/query-stream',
          {
            query: payload.query,
            conversation_id: payload.conversation_id,
            llm_mode: llmMode,
            stream: true,
          },
          (data) => {
            const type = data.type as string
            if (type === 'text') {
              _e.sender.send('stream:chunk', {
                conversation_id: payload.conversation_id,
                delta: data.text,
              })
            } else if (type === 'escalation') {
              escalationMessage = data.message as string
            } else if (type === 'error') {
              _e.sender.send('stream:error', {
                conversation_id: payload.conversation_id,
                message: data.message,
              })
            } else if (type === 'prompt') {
              // copy mode: show prompt inline so user can copy it
              _e.sender.send('stream:chunk', {
                conversation_id: payload.conversation_id,
                delta: `[Copy this prompt into Claude.ai or another LLM]\n\n${data.text}`,
              })
            } else if (type === 'done') {
              _e.sender.send('stream:done', {
                conversation_id: payload.conversation_id,
                citations: data.citations ?? [],
                escalation: escalationMessage,
              })
            }
          }
        )
      } catch (err) {
        const msg = err instanceof Error ? err.message : String(err)
        _e.sender.send('stream:error', { conversation_id: payload.conversation_id, message: msg })
        _e.sender.send('stream:done', { conversation_id: payload.conversation_id, citations: [], escalation: null })
      }
      return { ok: true }
    }

    // non-streaming fallback (unused by UI, kept for completeness)
    try {
      const result = await _sidecar.request('/query', {
        query: payload.query,
        conversation_id: payload.conversation_id,
        turn_index: 0,
        conversation_history: [],
        user_doc_ids: payload.user_doc_ids || [],
        stream: false,
      }) as { response: string; citations: object[]; escalation: string | null; confidence: number }
      return result
    } catch (err) {
      return { response: `Error: ${err instanceof Error ? err.message : String(err)}`, citations: [], escalation: null, confidence: 0 }
    }
  })

  ipcMain.handle('chat:history', async () => {
    return []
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
    console.log('[IPC] docs:upload', file_path, doc_type)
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
    try {
      return await _sidecar.request('/building-lookup', { address })
    } catch {
      return { violations: [], complaints: [], registrations: [], error: 'Sidecar unavailable' }
    }
  })

  // ── Sources ───────────────────────────────────────────
  ipcMain.handle('sources:list', async (_e, payload: { topic?: string; authority_level?: string } = {}) => {
    try {
      const params = new URLSearchParams()
      if (payload.topic) params.set('topic', payload.topic)
      if (payload.authority_level) params.set('authority_level', payload.authority_level)
      return await _sidecar.request(`/sources?${params}`)
    } catch {
      return []
    }
  })

  ipcMain.handle('sources:get-topics', async () => {
    try {
      return await _sidecar.request('/sources/topics')
    } catch {
      return []
    }
  })

  // ── Corpus ────────────────────────────────────────────
  ipcMain.handle('corpus:status', async () => {
    try {
      return await _sidecar.request('/health')
    } catch {
      return { status: 'unavailable', chunks_total: 0, embedded: 0 }
    }
  })

  ipcMain.handle('corpus:ingest', async (_e, { source_ids }: { source_ids?: string[] }) => {
    console.log('[IPC] corpus:ingest', source_ids)
    return { job_id: 'stub-job-1' }
  })

  // ── CLI status ────────────────────────────────────────
  ipcMain.handle('cli:status', async () => {
    try {
      return await _sidecar.request('/cli-status')
    } catch {
      return {}
    }
  })

  // ── Shell ─────────────────────────────────────────────
  ipcMain.handle('shell:open-url', async (_e, { url }: { url: string }) => {
    if (url.startsWith('http://') || url.startsWith('https://')) {
      await shell.openExternal(url)
    }
  })

  // ── Settings ──────────────────────────────────────────
  ipcMain.handle('settings:get', async () => {
    return readSettingsFile()
  })

  ipcMain.handle('settings:set', async (_e, { key, value }: { key: string, value: unknown }) => {
    const settings = readSettingsFile()
    settings[key] = value
    writeSettingsFile(settings)
    return { ok: true }
  })
}
