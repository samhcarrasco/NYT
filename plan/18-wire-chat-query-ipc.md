# Step 18 — Wire chat:query IPC End-to-End

## Goal
Replace the stub `chat:query` IPC handler with a real call to the sidecar `/query` endpoint. Connect the Chat screen to the live retrieval pipeline.

## Prerequisites
- Step 17 complete (sidecar manager running)
- Step 16 complete (sidecar /query endpoint works)

## Instructions

### 1. Update `chat:query` handler in `app/src/main/ipc-handlers.ts`

```typescript
ipcMain.handle('chat:query', async (_e, payload: {
  query: string
  conversation_id: string
  user_doc_ids?: number[]
  stream?: boolean
}) => {
  try {
    const result = await sidecar.request('/query', {
      query: payload.query,
      conversation_id: payload.conversation_id,
      turn_index: 0,
      conversation_history: [],
      user_doc_ids: payload.user_doc_ids || [],
      stream: false,
    }) as {
      response: string
      citations: object[]
      escalation: string | null
      confidence: number
      prompt: string
    }
    return result
  } catch (err) {
    return {
      response: 'The knowledge base is not ready yet. Please wait a moment and try again.',
      citations: [],
      escalation: null,
      confidence: 0,
    }
  }
})
```

Also update `corpus:status` to use the real sidecar:

```typescript
ipcMain.handle('corpus:status', async () => {
  try {
    return await sidecar.request('/health')
  } catch {
    return { status: 'unavailable', chunks_total: 0, embedded: 0 }
  }
})
```

### 2. Build a real Chat screen in `app/src/renderer/screens/Chat.tsx`

```tsx
import { useState, useRef, useEffect } from 'react'

interface Message {
  role: 'user' | 'assistant'
  content: string
  citations?: Citation[]
  escalation?: string | null
}

interface Citation {
  label: string
  source_id: string
  heading_path: string
  authority_level: string
  url: string
  excerpt: string
}

const AUTHORITY_COLORS: Record<string, string> = {
  primary_law:    'bg-blue-100 text-blue-800',
  regulation:     'bg-teal-100 text-teal-800',
  agency_guidance: 'bg-green-100 text-green-800',
  explanatory:    'bg-gray-100 text-gray-700',
  dataset:        'bg-orange-100 text-orange-700',
}

export default function Chat() {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [conversationId] = useState(() => crypto.randomUUID())
  const bottomRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  async function sendQuery() {
    const query = input.trim()
    if (!query || loading) return

    setInput('')
    setMessages(prev => [...prev, { role: 'user', content: query }])
    setLoading(true)

    try {
      const result = await window.api.invoke('chat:query', {
        query,
        conversation_id: conversationId,
      }) as { response: string; citations: Citation[]; escalation: string | null }

      setMessages(prev => [...prev, {
        role: 'assistant',
        content: result.response,
        citations: result.citations,
        escalation: result.escalation,
      }])
    } catch (err) {
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: 'An error occurred. Please try again.',
      }])
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="flex flex-col h-full">
      {/* Message list */}
      <div className="flex-1 overflow-auto p-6 space-y-4">
        {messages.length === 0 && (
          <div className="text-center text-gray-400 mt-24">
            <p className="text-xl font-medium mb-2">Right — NYC Tenant Rights</p>
            <p className="text-sm">Ask a question about your rights as an NYC renter.</p>
          </div>
        )}
        {messages.map((msg, i) => (
          <div key={i} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div className={`max-w-2xl rounded-lg p-4 ${
              msg.role === 'user'
                ? 'bg-blue-600 text-white'
                : 'bg-gray-50 border border-gray-200 text-gray-800'
            }`}>
              {/* Escalation banner */}
              {msg.escalation && (
                <div className="mb-3 p-3 bg-red-50 border border-red-200 rounded text-red-800 text-sm whitespace-pre-line">
                  {msg.escalation}
                </div>
              )}

              {/* Message text */}
              <p className="text-sm whitespace-pre-wrap">{msg.content}</p>

              {/* Citations */}
              {msg.citations && msg.citations.length > 0 && (
                <div className="mt-3 pt-3 border-t border-gray-200">
                  <p className="text-xs text-gray-500 mb-2">Sources</p>
                  <div className="space-y-1">
                    {msg.citations.map((c, ci) => (
                      <div key={ci} className="flex items-start gap-2 text-xs">
                        <span className="font-mono text-gray-500 shrink-0">{c.label}</span>
                        <div>
                          <span className={`inline-block px-1 rounded text-xs mr-1 ${AUTHORITY_COLORS[c.authority_level] || 'bg-gray-100'}`}>
                            {c.authority_level.replace('_', ' ')}
                          </span>
                          <span className="text-gray-600">{c.heading_path}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>
        ))}
        {loading && (
          <div className="flex justify-start">
            <div className="bg-gray-50 border border-gray-200 rounded-lg p-4">
              <div className="flex gap-1">
                <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce" />
                <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce [animation-delay:0.2s]" />
                <div className="w-2 h-2 bg-gray-400 rounded-full animate-bounce [animation-delay:0.4s]" />
              </div>
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Disclaimer */}
      <div className="px-6 py-2 text-xs text-center text-gray-400 bg-gray-50 border-t">
        This is general legal information, not legal advice. For urgent situations, contact Legal Services NYC: 917-661-4500.
      </div>

      {/* Input area */}
      <div className="px-6 py-4 border-t bg-white">
        <div className="flex gap-2">
          <textarea
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); sendQuery() } }}
            placeholder="Ask about your tenant rights..."
            rows={2}
            className="flex-1 border rounded-lg p-3 text-sm resize-none focus:outline-none focus:ring-2 focus:ring-blue-500"
            disabled={loading}
          />
          <button
            onClick={sendQuery}
            disabled={loading || !input.trim()}
            className="px-4 bg-blue-600 text-white rounded-lg text-sm font-medium disabled:opacity-40 hover:bg-blue-700 transition-colors"
          >
            Ask
          </button>
        </div>
      </div>
    </div>
  )
}
```

### 3. Test the full flow

Start Electron, navigate to the Chat screen, ask:
1. "My landlord hasn't returned my security deposit after 3 months"
2. "My landlord changed my locks while I was at work"

## Verify Before Moving On

- [ ] Sending a query shows a loading indicator, then an assistant message appears
- [ ] Assistant message contains actual retrieval-based text (not just the stub "[COPY MODE]" output)
- [ ] Citations panel shows sources with authority level badges
- [ ] Lockout query triggers the red escalation banner with emergency numbers
- [ ] Sending "how do I evict my tenant" returns the refusal message
- [ ] Enter key submits the query (Shift+Enter for newline)
- [ ] Loading state prevents double-submission
- [ ] Query response time is under 30 seconds (mostly embedding lookup time)

## Next Step
→ `19-wire-building-lookup-ipc.md`
