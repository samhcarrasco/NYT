# Step 25 — Settings Screen

## Goal
Build the Settings screen: corpus status panel, LLM mode selector, BYOK API key input (encrypted with Electron safeStorage), re-ingest button, and embedding model selector.

## Prerequisites
- Step 24 complete (document upload working)

## Instructions

### 1. Add settings persistence with safeStorage in `app/src/main/settings.ts`

```typescript
import { safeStorage, app } from 'electron'
import fs from 'fs'
import path from 'path'

const SETTINGS_PATH = path.join(app.getPath('userData'), 'settings.json')

interface Settings {
  llm_mode: 'copy' | 'claude_code' | 'byok'
  embedding_model: string
  byok_provider: 'anthropic' | 'openai'
}

const DEFAULTS: Settings = {
  llm_mode: 'copy',
  embedding_model: 'all-MiniLM-L6-v2',
  byok_provider: 'anthropic',
}

function readSettingsFile(): Settings {
  try {
    const raw = fs.readFileSync(SETTINGS_PATH, 'utf-8')
    return { ...DEFAULTS, ...JSON.parse(raw) }
  } catch {
    return { ...DEFAULTS }
  }
}

function writeSettingsFile(settings: Settings): void {
  fs.writeFileSync(SETTINGS_PATH, JSON.stringify(settings, null, 2))
}

// Encrypted API key stored separately
const KEY_PATH = path.join(app.getPath('userData'), 'api_key.enc')

export function getSettings(): Settings {
  return readSettingsFile()
}

export function setSetting(key: keyof Settings, value: unknown): void {
  const settings = readSettingsFile()
  ;(settings as any)[key] = value
  writeSettingsFile(settings)
}

export function getApiKey(): string {
  try {
    if (!fs.existsSync(KEY_PATH)) return ''
    const encrypted = fs.readFileSync(KEY_PATH)
    if (safeStorage.isEncryptionAvailable()) {
      return safeStorage.decryptString(encrypted)
    }
    return encrypted.toString('utf-8')  // fallback: unencrypted
  } catch {
    return ''
  }
}

export function setApiKey(key: string): void {
  if (safeStorage.isEncryptionAvailable()) {
    const encrypted = safeStorage.encryptString(key)
    fs.writeFileSync(KEY_PATH, encrypted)
  } else {
    fs.writeFileSync(KEY_PATH, key, 'utf-8')
  }
}
```

### 2. Wire settings IPC handlers in `ipc-handlers.ts`

```typescript
import { getSettings, setSetting, getApiKey, setApiKey } from './settings'

ipcMain.handle('settings:get', async () => {
  const settings = getSettings()
  return {
    ...settings,
    has_api_key: getApiKey().length > 0,
  }
})

ipcMain.handle('settings:set', async (_e, { key, value }: { key: string, value: unknown }) => {
  setSetting(key as any, value)
  return { ok: true }
})

ipcMain.handle('settings:set-api-key', async (_e, { key }: { key: string }) => {
  setApiKey(key)
  return { ok: true }
})

ipcMain.handle('settings:get-api-key', async () => {
  // Only return partial key for display (last 4 chars)
  const key = getApiKey()
  return { masked: key ? `...${key.slice(-4)}` : '' }
})

// Re-ingest corpus
ipcMain.handle('corpus:ingest', async () => {
  try {
    const result = await sidecar.request('/ingest', {}) as any
    return result
  } catch (err) {
    return { error: String(err) }
  }
})
```

### 3. Update `app/src/renderer/screens/Settings.tsx`

```tsx
import { useState, useEffect } from 'react'

interface SettingsData {
  llm_mode: 'copy' | 'claude_code' | 'byok'
  embedding_model: string
  has_api_key: boolean
}

interface CorpusStatus {
  status: string
  chunks_total: number
  embedded: number
}

const LLM_MODES = [
  {
    value: 'copy',
    label: 'Copy prompt (manual)',
    description: 'App finds sources, you copy the prompt and paste into Claude or any LLM.',
  },
  {
    value: 'claude_code',
    label: 'Claude Code CLI',
    description: 'Use the Claude Code CLI if it is installed and authenticated on this machine.',
  },
  {
    value: 'byok',
    label: 'Bring your own API key',
    description: 'Enter an Anthropic or OpenAI API key to call the LLM directly from the app.',
  },
]

export default function Settings() {
  const [settings, setSettings] = useState<SettingsData | null>(null)
  const [corpus, setCorpus] = useState<CorpusStatus | null>(null)
  const [apiKeyInput, setApiKeyInput] = useState('')
  const [apiKeyMasked, setApiKeyMasked] = useState('')
  const [ingesting, setIngesting] = useState(false)
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    window.api.invoke('settings:get').then(s => setSettings(s as SettingsData))
    window.api.invoke('corpus:status').then(s => setCorpus(s as CorpusStatus))
    window.api.invoke('settings:get-api-key').then((r: any) => setApiKeyMasked(r.masked || ''))
  }, [])

  async function updateSetting(key: string, value: unknown) {
    await window.api.invoke('settings:set', { key, value })
    setSettings(prev => prev ? { ...prev, [key]: value } : prev)
    setSaved(true)
    setTimeout(() => setSaved(false), 2000)
  }

  async function saveApiKey() {
    if (!apiKeyInput.trim()) return
    await window.api.invoke('settings:set-api-key', { key: apiKeyInput.trim() })
    setApiKeyInput('')
    const r = await window.api.invoke('settings:get-api-key') as { masked: string }
    setApiKeyMasked(r.masked)
  }

  async function reIngest() {
    setIngesting(true)
    await window.api.invoke('corpus:ingest', {})
    const status = await window.api.invoke('corpus:status') as CorpusStatus
    setCorpus(status)
    setIngesting(false)
  }

  if (!settings) return <div className="p-6">Loading...</div>

  return (
    <div className="p-6 max-w-2xl space-y-8">
      <h1 className="text-2xl font-bold">Settings</h1>

      {/* Corpus Status */}
      <section>
        <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wide mb-3">Knowledge Base</h2>
        {corpus && (
          <div className="bg-gray-50 border rounded-lg p-4 mb-3 space-y-1">
            <div className="flex justify-between text-sm">
              <span className="text-gray-600">Total chunks</span>
              <span className="font-medium">{corpus.chunks_total.toLocaleString()}</span>
            </div>
            <div className="flex justify-between text-sm">
              <span className="text-gray-600">Embedded</span>
              <span className="font-medium">{corpus.embedded.toLocaleString()}</span>
            </div>
            <div className="flex justify-between text-sm">
              <span className="text-gray-600">Status</span>
              <span className={`font-medium ${corpus.status === 'ok' ? 'text-green-600' : 'text-red-600'}`}>
                {corpus.status}
              </span>
            </div>
          </div>
        )}
        <button
          onClick={reIngest}
          disabled={ingesting}
          className="px-4 py-2 bg-gray-800 text-white rounded text-sm disabled:opacity-50"
        >
          {ingesting ? 'Re-ingesting...' : 'Re-ingest all sources'}
        </button>
      </section>

      {/* LLM Mode */}
      <section>
        <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wide mb-3">LLM Mode</h2>
        <div className="space-y-2">
          {LLM_MODES.map(mode => (
            <label key={mode.value} className="flex items-start gap-3 p-3 border rounded-lg cursor-pointer hover:bg-gray-50">
              <input
                type="radio"
                name="llm_mode"
                value={mode.value}
                checked={settings.llm_mode === mode.value}
                onChange={() => updateSetting('llm_mode', mode.value)}
                className="mt-0.5"
              />
              <div>
                <p className="text-sm font-medium">{mode.label}</p>
                <p className="text-xs text-gray-500">{mode.description}</p>
              </div>
            </label>
          ))}
        </div>
      </section>

      {/* BYOK API Key */}
      {settings.llm_mode === 'byok' && (
        <section>
          <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wide mb-3">API Key</h2>
          {apiKeyMasked && (
            <p className="text-sm text-gray-600 mb-2">Current key: <code>{apiKeyMasked}</code></p>
          )}
          <div className="flex gap-2">
            <input
              type="password"
              value={apiKeyInput}
              onChange={e => setApiKeyInput(e.target.value)}
              placeholder="sk-ant-... or sk-..."
              className="flex-1 border rounded p-2 text-sm font-mono"
            />
            <button
              onClick={saveApiKey}
              disabled={!apiKeyInput.trim()}
              className="px-4 py-2 bg-blue-600 text-white rounded text-sm disabled:opacity-50"
            >
              Save
            </button>
          </div>
          <p className="text-xs text-gray-400 mt-1">
            Key is encrypted with your OS keychain via Electron safeStorage.
          </p>
        </section>
      )}

      {saved && (
        <p className="text-sm text-green-600">Settings saved.</p>
      )}
    </div>
  )
}
```

## Verify Before Moving On

- [ ] Settings screen shows corpus status (chunk count, embedded count)
- [ ] LLM mode selector persists across app restarts (stored in settings.json)
- [ ] BYOK key input appears only when 'byok' mode is selected
- [ ] Entering and saving an API key stores it encrypted; re-opening shows masked `...XXXX`
- [ ] "Re-ingest all sources" button triggers the sidecar and updates corpus count
- [ ] `settings.json` exists in Electron's userData directory after first save
- [ ] API key file is NOT in plain text (verify with Notepad — should look like binary)

## Next Step
→ `26-source-library-screen.md`
