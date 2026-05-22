# Step 22 — Copy-to-Clipboard LLM Mode

## Goal
Add a "Copy prompt" button to the Chat screen that copies the assembled RAG prompt to the clipboard. This is the primary LLM mode for users without a CLI tool or API key.

## Prerequisites
- Step 21 complete (citation chips and sources panel working)

## Instructions

### 1. Expose clipboard in sidecar response

The sidecar `/query` endpoint already returns a `prompt` field (the assembled RAG prompt string). The IPC handler passes it through. Confirm this is in the response from step 18.

If not present, update the `/query` endpoint in `main.py` to include `"prompt": prompt` in the response dict.

### 2. Add clipboard IPC handler to `ipc-handlers.ts`

```typescript
import { clipboard } from 'electron'

ipcMain.handle('clipboard:write', async (_e, { text }: { text: string }) => {
  clipboard.writeText(text)
  return { ok: true }
})
```

Also add to `global.d.ts`:
```typescript
invoke(channel: 'clipboard:write', payload: { text: string }): Promise<{ ok: boolean }>
```

### 3. Update Chat.tsx to store the prompt and show "Copy prompt" button

```tsx
// Add to Message interface:
interface Message {
  role: 'user' | 'assistant'
  content: string
  citations?: Citation[]
  escalation?: string | null
  prompt?: string  // full RAG prompt for copy mode
}

// After receiving query result, store the prompt:
setMessages(prev => [...prev, {
  role: 'assistant',
  content: result.response,
  citations: result.citations,
  escalation: result.escalation,
  prompt: (result as any).prompt,  // type assertion until we add it to types
}])
```

Add a copy button below each assistant message:

```tsx
function CopyPromptButton({ prompt }: { prompt?: string }) {
  const [copied, setCopied] = useState(false)

  if (!prompt) return null

  async function handleCopy() {
    await window.api.invoke('clipboard:write', { text: prompt! })
    setCopied(true)
    setTimeout(() => setCopied(false), 2000)
  }

  return (
    <button
      onClick={handleCopy}
      className="mt-2 text-xs text-gray-400 hover:text-gray-600 flex items-center gap-1 transition-colors"
      title="Copy the full RAG prompt to paste into Claude or another LLM"
    >
      {copied ? '✓ Copied!' : '📋 Copy prompt to paste into Claude'}
    </button>
  )
}
```

Add below `SourcesPanel` in the assistant message bubble:
```tsx
<CopyPromptButton prompt={msg.prompt} />
```

### 4. Add instruction text below the copy button

When copy mode is active (Settings LLM mode = 'copy'), show a one-time dismissible banner at top of Chat:

```tsx
function CopyModeBanner() {
  const [dismissed, setDismissed] = useState(false)
  if (dismissed) return null
  return (
    <div className="mx-6 mt-4 p-3 bg-blue-50 border border-blue-200 rounded-lg flex items-start gap-3">
      <span className="text-blue-500 shrink-0">ℹ️</span>
      <div className="flex-1 text-sm text-blue-800">
        <strong>Copy mode active.</strong> The app will find relevant sources, then you copy the prompt and paste it into{' '}
        <strong>claude.ai</strong> or any other LLM.
        <br />
        To use a local LLM automatically, configure it in Settings.
      </div>
      <button onClick={() => setDismissed(true)} className="text-blue-400 hover:text-blue-600 shrink-0">✕</button>
    </div>
  )
}
```

### 5. Test copy mode end-to-end

1. Ask a question in the Chat screen
2. After the response appears, click "Copy prompt to paste into Claude"
3. Open claude.ai in a browser and paste
4. Verify the response from Claude cites the numbered sources correctly

## Verify Before Moving On

- [ ] "Copy prompt" button appears below each assistant response
- [ ] Clicking it shows "✓ Copied!" for 2 seconds
- [ ] Pasting the clipboard contents shows the full RAG prompt with source blocks and user query
- [ ] The prompt includes citation labels [1], [2] etc. that match the sources panel
- [ ] Blue "Copy mode" banner appears at top of Chat on first visit
- [ ] Banner can be dismissed with X button
- [ ] `clipboard.writeText` doesn't fail on Windows (Electron has full clipboard access)

## Next Step
→ `23-conversation-persistence.md`
