# Step 28 — CLI LLM Bridge (Claude Code / Codex)

## Goal
Add a second LLM mode alongside copy-prompt: detect if the user has the Claude Code CLI (`claude`) or OpenAI Codex CLI (`codex`) installed and authenticated in their terminal, spawn it as a subprocess, pipe the assembled prompt, and stream the response back through the existing SSE infrastructure. No API key entry in the app — the user authenticates via their own terminal separately.

## Prerequisites
- Step 22 complete (copy-prompt mode working)
- Step 20 complete (SSE streaming infrastructure working)

## Instructions

### 1. Detect installed CLIs in the sidecar

Add `cli_bridge.py` in the sidecar directory:

```python
import shutil
import subprocess
import asyncio
from typing import AsyncIterator, Optional

def _which(cmd: str) -> Optional[str]:
    """Return full path to cmd if found on PATH, else None."""
    return shutil.which(cmd)

def detect_available_clis() -> dict:
    """Return which CLIs are installed and responding."""
    result = {}

    claude_path = _which("claude")
    if claude_path:
        try:
            out = subprocess.run(
                ["claude", "--version"],
                capture_output=True, text=True, timeout=5
            )
            result["claude"] = {
                "available": out.returncode == 0,
                "path": claude_path,
                "version": out.stdout.strip(),
            }
        except Exception:
            result["claude"] = {"available": False, "path": claude_path}

    codex_path = _which("codex")
    if codex_path:
        try:
            out = subprocess.run(
                ["codex", "--version"],
                capture_output=True, text=True, timeout=5
            )
            result["codex"] = {
                "available": out.returncode == 0,
                "path": codex_path,
                "version": out.stdout.strip(),
            }
        except Exception:
            result["codex"] = {"available": False, "path": codex_path}

    return result


async def stream_via_claude_cli(prompt: str) -> AsyncIterator[str]:
    """
    Spawn `claude` CLI, pipe prompt via stdin, yield stdout line by line.
    Claude CLI: `claude -p` reads prompt from stdin and streams to stdout.
    """
    proc = await asyncio.create_subprocess_exec(
        "claude", "-p",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    # Write prompt and close stdin
    proc.stdin.write(prompt.encode())
    await proc.stdin.drain()
    proc.stdin.close()

    # Stream stdout
    while True:
        line = await proc.stdout.read(256)
        if not line:
            break
        yield line.decode(errors="replace")

    await proc.wait()
    if proc.returncode != 0:
        stderr = await proc.stderr.read()
        raise RuntimeError(f"claude CLI exited {proc.returncode}: {stderr.decode()[:200]}")


async def stream_via_codex_cli(prompt: str) -> AsyncIterator[str]:
    """
    Spawn `codex` CLI, pipe prompt via stdin, yield stdout chunks.
    Codex CLI: `codex --stdin` reads from stdin and streams to stdout.
    """
    proc = await asyncio.create_subprocess_exec(
        "codex", "--stdin",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    proc.stdin.write(prompt.encode())
    await proc.stdin.drain()
    proc.stdin.close()

    while True:
        chunk = await proc.stdout.read(256)
        if not chunk:
            break
        yield chunk.decode(errors="replace")

    await proc.wait()
    if proc.returncode != 0:
        stderr = await proc.stderr.read()
        raise RuntimeError(f"codex CLI exited {proc.returncode}: {stderr.decode()[:200]}")
```

### 2. Add `/cli-status` endpoint to sidecar

In `main.py`, import and expose CLI detection:

```python
from cli_bridge import detect_available_clis, stream_via_claude_cli, stream_via_codex_cli

@app.get("/cli-status")
async def cli_status():
    """Return which LLM CLIs are available on PATH."""
    return detect_available_clis()
```

### 3. Update `/query-stream` to support CLI mode

In `main.py`, the existing `/query-stream` endpoint should check the `llm_mode` field in the request body:

```python
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

class QueryRequest(BaseModel):
    query: str
    conversation_id: str
    user_doc_text: Optional[str] = None
    llm_mode: str = "copy"          # "copy" | "claude_cli" | "codex_cli"
    stream: bool = True

@app.post("/query-stream")
async def query_stream(req: QueryRequest):
    import sys
    sys.path.insert(0, str(PIPELINE_DIR))
    from retriever import retrieve
    from prompt_builder import assemble_prompt
    from guardrails import check_refusal, check_escalation

    refusal = check_refusal(req.query)
    if refusal.action == "refuse":
        async def refuse_gen():
            yield f"data: {json.dumps({'type': 'text', 'text': refusal.message})}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'citations': []})}\n\n"
        return StreamingResponse(refuse_gen(), media_type="text/event-stream")

    escalation = check_escalation(req.query)
    chunks = retrieve(req.query, top_k=10)
    prompt, citations = assemble_prompt(
        query=req.query,
        chunks=chunks,
        user_doc_text=req.user_doc_text,
        conversation_history=[],
    )

    async def gen():
        # Always emit escalation banner first if needed
        if escalation.action == "escalate":
            yield f"data: {json.dumps({'type': 'escalation', 'message': escalation.message})}\n\n"

        if req.llm_mode == "claude_cli":
            try:
                async for chunk in stream_via_claude_cli(prompt):
                    yield f"data: {json.dumps({'type': 'text', 'text': chunk})}\n\n"
            except RuntimeError as e:
                yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

        elif req.llm_mode == "codex_cli":
            try:
                async for chunk in stream_via_codex_cli(prompt):
                    yield f"data: {json.dumps({'type': 'text', 'text': chunk})}\n\n"
            except RuntimeError as e:
                yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

        else:
            # copy mode: return the assembled prompt so the UI can display it
            yield f"data: {json.dumps({'type': 'prompt', 'text': prompt})}\n\n"

        citation_dicts = [
            {
                "chunk_id": c.chunk_id,
                "source_id": c.source_id,
                "label": f"[{i+1}]",
                "heading_path": c.heading_path,
                "authority_level": c.authority_level,
                "excerpt": c.chunk_text[:200],
                "url": c.url,
            }
            for i, c in enumerate(citations)
        ]
        yield f"data: {json.dumps({'type': 'done', 'citations': citation_dicts})}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")
```

### 4. Add `cli-status` IPC handler in Electron

In `ipc-handlers.ts`:

```typescript
ipcMain.handle('cli:status', async () => {
  try {
    const data = await sidecarManager.request('GET', '/cli-status')
    return data
  } catch {
    return {}
  }
})
```

### 5. Update Settings screen to show CLI status (not API key input)

Replace the BYOK API key input section in `Settings.tsx` with CLI status display:

```tsx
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

// In Settings component:
const [cliStatus, setCliStatus] = useState<CliStatus>({})

useEffect(() => {
  window.api.invoke('cli:status').then((s: any) => setCliStatus(s))
}, [])

// In the LLM mode section:
<section>
  <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wide mb-3">LLM Mode</h2>

  <div className="space-y-3">
    <label className="flex items-start gap-3 cursor-pointer">
      <input
        type="radio"
        name="llm_mode"
        value="copy"
        checked={settings.llm_mode === 'copy'}
        onChange={() => window.api.invoke('settings:set', { key: 'llm_mode', value: 'copy' })}
        className="mt-0.5"
      />
      <div>
        <div className="text-sm font-medium text-gray-200">Copy prompt</div>
        <div className="text-xs text-gray-400">
          Assembles the prompt with sources and copies it. Paste into Claude.ai or any LLM.
        </div>
      </div>
    </label>

    <label className={`flex items-start gap-3 ${cliStatus.claude?.available ? 'cursor-pointer' : 'opacity-40 cursor-not-allowed'}`}>
      <input
        type="radio"
        name="llm_mode"
        value="claude_cli"
        checked={settings.llm_mode === 'claude_cli'}
        disabled={!cliStatus.claude?.available}
        onChange={() => window.api.invoke('settings:set', { key: 'llm_mode', value: 'claude_cli' })}
        className="mt-0.5"
      />
      <div className="flex-1">
        <div className="flex items-center gap-2">
          <span className="text-sm font-medium text-gray-200">Claude Code CLI</span>
          {cliStatus.claude?.available ? (
            <span className="text-xs bg-green-900 text-green-300 px-1.5 py-0.5 rounded">
              installed · {cliStatus.claude.version}
            </span>
          ) : (
            <span className="text-xs bg-gray-700 text-gray-400 px-1.5 py-0.5 rounded">
              not found
            </span>
          )}
        </div>
        <div className="text-xs text-gray-400 mt-0.5">
          Uses your existing `claude` CLI session. Log in via terminal first: <code className="bg-gray-800 px-1 rounded">claude login</code>
        </div>
      </div>
    </label>

    <label className={`flex items-start gap-3 ${cliStatus.codex?.available ? 'cursor-pointer' : 'opacity-40 cursor-not-allowed'}`}>
      <input
        type="radio"
        name="llm_mode"
        value="codex_cli"
        checked={settings.llm_mode === 'codex_cli'}
        disabled={!cliStatus.codex?.available}
        onChange={() => window.api.invoke('settings:set', { key: 'llm_mode', value: 'codex_cli' })}
        className="mt-0.5"
      />
      <div className="flex-1">
        <div className="flex items-center gap-2">
          <span className="text-sm font-medium text-gray-200">Codex CLI</span>
          {cliStatus.codex?.available ? (
            <span className="text-xs bg-green-900 text-green-300 px-1.5 py-0.5 rounded">
              installed · {cliStatus.codex.version}
            </span>
          ) : (
            <span className="text-xs bg-gray-700 text-gray-400 px-1.5 py-0.5 rounded">
              not found
            </span>
          )}
        </div>
        <div className="text-xs text-gray-400 mt-0.5">
          Uses your existing Codex CLI session. Log in via terminal first: <code className="bg-gray-800 px-1 rounded">codex login</code>
        </div>
      </div>
    </label>
  </div>
</section>
```

### 6. Update `chat:query` IPC to pass `llm_mode`

In `ipc-handlers.ts`, read the current llm_mode from settings and include it in the sidecar request:

```typescript
ipcMain.handle('chat:query', async (event, { query, conversation_id, user_doc_ids, stream }) => {
  const settings = readSettingsFile()
  const llmMode = (settings as any).llm_mode ?? 'copy'

  if (stream) {
    await sidecarManager.streamRequest(
      '/query-stream',
      { query, conversation_id, user_doc_text: null, llm_mode: llmMode, stream: true },
      (data) => {
        const win = BrowserWindow.getAllWindows()[0]
        if (!win) return
        if (data.type === 'text') {
          win.webContents.send('stream:chunk', { conversation_id, text_delta: data.text })
        } else if (data.type === 'done') {
          win.webContents.send('stream:done', { conversation_id, citations: data.citations })
        } else if (data.type === 'escalation') {
          win.webContents.send('stream:escalation', { conversation_id, message: data.message })
        } else if (data.type === 'prompt') {
          win.webContents.send('stream:prompt', { conversation_id, prompt: data.text })
        } else if (data.type === 'error') {
          win.webContents.send('stream:error', { conversation_id, message: data.message })
        }
      }
    )
    return { ok: true }
  }
  // non-streaming fallback omitted for brevity
})
```

### 7. Update Chat.tsx for CLI error handling

Add a handler for `stream:error` to show an inline error message:

```tsx
useEffect(() => {
  window.api.on('stream:error', ({ message }: { message: string }) => {
    setMessages(prev => [
      ...prev,
      {
        role: 'assistant' as const,
        content: `**Error calling CLI:** ${message}\n\nTry switching to Copy mode in Settings, or check that the CLI is authenticated: run \`claude login\` in your terminal.`,
        citations: [],
        isError: true,
      }
    ])
    setLoading(false)
  })
}, [])
```

## Verify Before Moving On

- [ ] `GET /cli-status` returns `{"claude": {"available": true, ...}}` when `claude` CLI is on PATH
- [ ] `GET /cli-status` returns `{}` when no CLI is installed
- [ ] Settings screen shows "installed · v1.x.x" badge next to Claude CLI when available
- [ ] Settings screen shows "not found" badge and disabled radio when CLI absent
- [ ] Selecting "Claude Code CLI" mode and asking a question streams a real response from the CLI
- [ ] CLI mode error (e.g. not logged in) shows inline error message in Chat with instructions
- [ ] Copy mode still works regardless of CLI status
- [ ] `llm_mode` persists across app restarts (stored in settings.json)
- [ ] No API keys are stored, logged, or transmitted anywhere

## Note on CLI authentication

The user must authenticate separately in their terminal before CLI mode works:
- Claude Code CLI: `claude login` (opens browser, stores session token in OS credential store)
- Codex CLI: `codex login` (similar flow)

The app does not handle login — it only detects whether the CLI is installed and passes prompts to it. If the CLI session expires, the error handler in Chat.tsx guides the user to re-authenticate in their terminal.

## Next Step
→ `29-golden-qa-eval-suite.md`
