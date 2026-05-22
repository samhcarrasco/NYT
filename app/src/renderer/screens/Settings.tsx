import { useEffect, useState } from 'react'

interface CliInfo {
  available: boolean
  path?: string
  version?: string
}

interface CliStatus {
  claude?: CliInfo
  codex?: CliInfo
}

type LlmMode = 'claude_cli' | 'codex_cli' | 'copy'

interface AppSettings {
  llm_mode: LlmMode
}

export default function Settings() {
  const [cliStatus, setCliStatus] = useState<CliStatus>({})
  const [settings, setSettings] = useState<AppSettings>({ llm_mode: 'claude_cli' })
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    Promise.all([
      window.api.invoke('cli:status') as Promise<CliStatus>,
      window.api.invoke('settings:get') as Promise<AppSettings>,
    ]).then(([status, s]) => {
      setCliStatus(status ?? {})
      setSettings(s ?? { llm_mode: 'claude_cli' })
      setLoading(false)
    })
  }, [])

  function setMode(mode: LlmMode) {
    setSettings(prev => ({ ...prev, llm_mode: mode }))
    window.api.invoke('settings:set', { key: 'llm_mode', value: mode })
  }

  if (loading) {
    return <div className="p-6 text-gray-400 text-sm">Loading...</div>
  }

  return (
    <div className="p-6 max-w-xl">
      <h1 className="text-xl font-semibold mb-6">Settings</h1>

      <section>
        <h2 className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-3">LLM Mode</h2>
        <div className="space-y-3">

          <label className="flex items-start gap-3 cursor-pointer">
            <input
              type="radio"
              name="llm_mode"
              value="claude_cli"
              checked={settings.llm_mode === 'claude_cli'}
              disabled={!cliStatus.claude?.available}
              onChange={() => setMode('claude_cli')}
              className="mt-0.5"
            />
            <div className="flex-1">
              <div className="flex items-center gap-2">
                <span className={`text-sm font-medium ${cliStatus.claude?.available ? 'text-gray-900' : 'text-gray-400'}`}>
                  Claude Code CLI
                </span>
                {cliStatus.claude?.available ? (
                  <span className="text-xs bg-green-100 text-green-700 px-1.5 py-0.5 rounded">
                    installed · {cliStatus.claude.version}
                  </span>
                ) : (
                  <span className="text-xs bg-gray-100 text-gray-400 px-1.5 py-0.5 rounded">not found</span>
                )}
              </div>
              <p className="text-xs text-gray-400 mt-0.5">
                Uses your existing <code className="bg-gray-100 px-1 rounded">claude</code> session.
                Authenticate in terminal: <code className="bg-gray-100 px-1 rounded">claude login</code>
              </p>
            </div>
          </label>

          <label className="flex items-start gap-3 cursor-pointer">
            <input
              type="radio"
              name="llm_mode"
              value="codex_cli"
              checked={settings.llm_mode === 'codex_cli'}
              disabled={!cliStatus.codex?.available}
              onChange={() => setMode('codex_cli')}
              className="mt-0.5"
            />
            <div className="flex-1">
              <div className="flex items-center gap-2">
                <span className={`text-sm font-medium ${cliStatus.codex?.available ? 'text-gray-900' : 'text-gray-400'}`}>
                  Codex CLI
                </span>
                {cliStatus.codex?.available ? (
                  <span className="text-xs bg-green-100 text-green-700 px-1.5 py-0.5 rounded">
                    installed · {cliStatus.codex.version}
                  </span>
                ) : (
                  <span className="text-xs bg-gray-100 text-gray-400 px-1.5 py-0.5 rounded">not found</span>
                )}
              </div>
              <p className="text-xs text-gray-400 mt-0.5">
                Uses your existing <code className="bg-gray-100 px-1 rounded">codex</code> session.
                Authenticate in terminal: <code className="bg-gray-100 px-1 rounded">codex login</code>
              </p>
            </div>
          </label>

          <label className="flex items-start gap-3 cursor-pointer">
            <input
              type="radio"
              name="llm_mode"
              value="copy"
              checked={settings.llm_mode === 'copy'}
              onChange={() => setMode('copy')}
              className="mt-0.5"
            />
            <div>
              <span className="text-sm font-medium text-gray-900">Copy prompt</span>
              <p className="text-xs text-gray-400 mt-0.5">
                Assembles the RAG prompt with sources and shows it inline. Paste into Claude.ai or any LLM.
              </p>
            </div>
          </label>

        </div>
      </section>
    </div>
  )
}
