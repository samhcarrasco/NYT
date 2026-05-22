# Step 20 — SSE Streaming in Sidecar + IPC Relay

## Goal
Add Server-Sent Events (SSE) streaming to the sidecar `/query` endpoint so text appears word-by-word in the UI. Relay stream chunks through Electron IPC to the renderer.

## Prerequisites
- Step 18 complete (non-streaming chat works end-to-end)

## Context
In copy-to-clipboard mode, streaming doesn't apply (the prompt is a static string). But when BYOK API mode is enabled, streaming from the LLM makes responses feel live. We implement the infrastructure now and use it for both modes.

For the stub LLM mode, we'll simulate streaming by yielding the response text word-by-word.

## Instructions

### 1. Add streaming endpoint to `nyc-tenant-data/sidecar/main.py`

Add this new endpoint (keep the existing `/query` for non-streaming):

```python
import json
import asyncio
from fastapi.responses import StreamingResponse


@app.post("/query-stream")
async def query_stream(req: QueryRequest):
    """SSE streaming version of /query."""

    async def event_generator():
        # Run guardrails + retrieval (same as non-streaming)
        refusal = check_refusal(req.query)
        if refusal.action == "refuse":
            yield f"data: {json.dumps({'type': 'done', 'response': refusal.message, 'citations': [], 'escalation': None})}\n\n"
            return

        escalation = check_escalation(req.query)
        chunks = retrieve(req.query, top_k=20)
        confidence = chunks[0].final_score if chunks else 0.0

        conn = sqlite3.connect(DB_PATH)
        source_ids = list({c.source_id for c in chunks})
        placeholders = ",".join("?" * len(source_ids)) if source_ids else "''"
        urls = {r[0]: r[1] for r in conn.execute(
            f"SELECT source_id, url FROM sources WHERE source_id IN ({placeholders})",
            source_ids if source_ids else []
        ).fetchall()}
        conn.close()

        prompt, citations = assemble_prompt(
            query=req.query,
            chunks=chunks[:10],
            history=req.conversation_history,
            escalation_message=escalation.message if escalation.action == "escalate" else None,
            source_urls=urls,
        )

        citation_dicts = [
            {
                "label": c.label, "chunk_id": c.chunk_id, "source_id": c.source_id,
                "heading_path": c.heading_path, "law_citation": c.law_citation,
                "authority_level": c.authority_level, "url": c.url, "excerpt": c.excerpt,
            }
            for c in citations
        ]

        # --- Simulated streaming (replace this block with real LLM streaming in step 33) ---
        simulated_response = (
            f"Based on the sources available, here is what I found regarding your question.\n\n"
            f"{prompt[:300]}..."
        )
        words = simulated_response.split()
        for i, word in enumerate(words):
            chunk_text = word + (" " if i < len(words) - 1 else "")
            yield f"data: {json.dumps({'type': 'chunk', 'delta': chunk_text})}\n\n"
            await asyncio.sleep(0.02)  # simulate LLM speed
        # --- End simulated streaming ---

        yield f"data: {json.dumps({'type': 'done', 'citations': citation_dicts, 'escalation': escalation.message if escalation.action == 'escalate' else None, 'confidence': confidence})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "Connection": "keep-alive"},
    )
```

### 2. Test SSE with curl

```bash
curl -X POST http://127.0.0.1:PORT/query-stream \
  -H "Content-Type: application/json" \
  -d '{"query": "My landlord hasnt returned my security deposit", "conversation_id": "test"}' \
  --no-buffer
```

You should see `data: {...}` lines streaming in one at a time.

### 3. Add SSE reader to `SidecarManager.ts`

```typescript
async streamRequest(
  endpoint: string,
  body: object,
  onChunk: (data: object) => void,
): Promise<void> {
  const baseUrl = this.getBaseUrl()
  if (!baseUrl) throw new Error('Sidecar not ready')

  const bodyStr = JSON.stringify(body)

  return new Promise((resolve, reject) => {
    const options: http.RequestOptions = {
      hostname: '127.0.0.1',
      port: this.port!,
      path: endpoint,
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        'Content-Length': Buffer.byteLength(bodyStr),
        'Accept': 'text/event-stream',
      },
    }

    const req = http.request(options, (res) => {
      let buffer = ''
      res.on('data', (chunk: Buffer) => {
        buffer += chunk.toString()
        const lines = buffer.split('\n')
        buffer = lines.pop() || ''  // keep incomplete line in buffer
        for (const line of lines) {
          if (line.startsWith('data: ')) {
            try {
              const parsed = JSON.parse(line.slice(6))
              onChunk(parsed)
            } catch {
              // skip malformed SSE line
            }
          }
        }
      })
      res.on('end', resolve)
      res.on('error', reject)
    })

    req.on('error', reject)
    req.write(bodyStr)
    req.end()
  })
}
```

### 4. Update `chat:query` IPC handler to use streaming

```typescript
ipcMain.handle('chat:query', async (_e, payload: {
  query: string
  conversation_id: string
  user_doc_ids?: number[]
  stream?: boolean
}) => {
  if (payload.stream) {
    // Streaming mode: relay chunks to renderer
    let finalResult: object = {}
    await sidecar.streamRequest('/query-stream', {
      query: payload.query,
      conversation_id: payload.conversation_id,
      turn_index: 0,
      conversation_history: [],
      user_doc_ids: payload.user_doc_ids || [],
    }, (data: object) => {
      const event = data as { type: string; delta?: string; citations?: object[]; escalation?: string }
      if (event.type === 'chunk') {
        _e.sender.send('stream:chunk', {
          conversation_id: payload.conversation_id,
          delta: event.delta,
        })
      } else if (event.type === 'done') {
        finalResult = event
        _e.sender.send('stream:done', {
          conversation_id: payload.conversation_id,
          citations: event.citations,
          escalation: event.escalation,
        })
      }
    })
    return finalResult
  } else {
    // Non-streaming fallback
    return await sidecar.request('/query', { ...payload, stream: false })
  }
})
```

### 5. Update Chat.tsx to use streaming

In the `sendQuery` function, use `stream: true` and accumulate deltas:

```tsx
// Replace the invoke call with streaming version
let accumulatedText = ''

// Add listener before sending
const handleChunk = (...args: unknown[]) => {
  const data = args[0] as { conversation_id: string; delta: string }
  if (data.conversation_id === conversationId) {
    accumulatedText += data.delta
    setMessages(prev => {
      const msgs = [...prev]
      const last = msgs[msgs.length - 1]
      if (last && last.role === 'assistant' && last.content !== 'loading') {
        msgs[msgs.length - 1] = { ...last, content: accumulatedText }
      }
      return msgs
    })
  }
}

const handleDone = (...args: unknown[]) => {
  const data = args[0] as { conversation_id: string; citations: Citation[]; escalation?: string }
  if (data.conversation_id === conversationId) {
    setMessages(prev => {
      const msgs = [...prev]
      const last = msgs[msgs.length - 1]
      if (last && last.role === 'assistant') {
        msgs[msgs.length - 1] = { ...last, citations: data.citations, escalation: data.escalation || null }
      }
      return msgs
    })
    setLoading(false)
    window.api.off('stream:chunk', handleChunk)
    window.api.off('stream:done', handleDone)
  }
}

window.api.on('stream:chunk', handleChunk)
window.api.on('stream:done', handleDone)

// Add a placeholder assistant message
setMessages(prev => [...prev, { role: 'assistant', content: '' }])

await window.api.invoke('chat:query', { query, conversation_id: conversationId, stream: true })
```

## Verify Before Moving On

- [ ] `curl --no-buffer` to `/query-stream` shows streaming SSE output
- [ ] In Electron, sending a chat message shows text appearing word-by-word
- [ ] After streaming completes, citation panel appears below the message
- [ ] Escalation banner appears immediately (before full text) for lockout queries
- [ ] No duplicate messages appear (only one assistant bubble per user query)
- [ ] Sending a second query while the first is streaming is blocked (button disabled)

## Next Step
→ `21-citation-chip-and-sources-panel.md`
