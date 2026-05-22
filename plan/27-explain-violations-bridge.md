# Step 27 — Explain Violations Bridge + User Docs in Chat

## Goal
1. Wire the "Explain my rights →" button in BuildingLookup to open Chat pre-loaded with the violation context.
2. Allow a user document to be included as context in a chat query.

## Prerequisites
- Step 26 complete (source library working)
- Step 23 complete (conversation persistence)

## Instructions

### 1. Add global navigation state

The app needs a way for BuildingLookup to trigger navigation to Chat with pre-filled data. Use a simple shared state atom via React context.

Create `app/src/renderer/AppContext.tsx`:

```tsx
import { createContext, useContext, useState, ReactNode } from 'react'

interface PendingQuery {
  query: string
  context?: string  // extra context to prepend (e.g. violation summary)
}

interface AppContextValue {
  pendingQuery: PendingQuery | null
  setPendingQuery: (q: PendingQuery | null) => void
}

const AppContext = createContext<AppContextValue>({
  pendingQuery: null,
  setPendingQuery: () => {},
})

export function AppProvider({ children }: { children: ReactNode }) {
  const [pendingQuery, setPendingQuery] = useState<PendingQuery | null>(null)
  return (
    <AppContext.Provider value={{ pendingQuery, setPendingQuery }}>
      {children}
    </AppContext.Provider>
  )
}

export const useAppContext = () => useContext(AppContext)
```

Wrap the router in `index.tsx`:
```tsx
import { AppProvider } from './AppContext'
// Wrap <MemoryRouter> with <AppProvider>
```

### 2. Update BuildingLookup to use navigation + context

```tsx
import { useNavigate } from 'react-router-dom'
import { useAppContext } from '../AppContext'

// Inside BuildingLookup component:
const navigate = useNavigate()
const { setPendingQuery } = useAppContext()

function openViolationsExplain() {
  if (!result) return
  const summary = result.violations.slice(0, 8)
    .map(v => `• Class ${v.class}: ${v.novdescription} (${v.currentstatus}, ${v.inspectiondate?.slice(0, 10)})${v.rentimpairing === 'Y' ? ' [RENT IMPAIRING]' : ''}`)
    .join('\n')

  setPendingQuery({
    query: `My building at "${address}" has these HPD violations:\n\n${summary}\n\nWhat do these violations mean for my rights as a tenant? Can I withhold rent for any of them?`,
  })
  navigate('/')
}
```

### 3. Update Chat.tsx to consume pendingQuery

```tsx
import { useEffect } from 'react'
import { useAppContext } from '../AppContext'

// Inside Chat component:
const { pendingQuery, setPendingQuery } = useAppContext()

useEffect(() => {
  if (pendingQuery) {
    setInput(pendingQuery.query)
    setPendingQuery(null)
    // Auto-submit after a tick so input renders first
    setTimeout(() => sendQuery(pendingQuery.query), 100)
  }
}, [pendingQuery])

// Update sendQuery to accept optional override:
async function sendQuery(queryOverride?: string) {
  const query = (queryOverride || input).trim()
  // ... rest unchanged
}
```

### 4. Add user document scope to chat queries

Allow a user document's parsed text to be included as context.

In `Chat.tsx`, add a document selector above the input:

```tsx
const [docList, setDocList] = useState<{ user_doc_id: number; filename: string }[]>([])
const [selectedDocId, setSelectedDocId] = useState<number | null>(null)

useEffect(() => {
  window.api.invoke('docs:list').then(docs => setDocList(docs as any[]))
}, [])

// In the input area, add above the textarea:
{docList.length > 0 && (
  <div className="flex items-center gap-2 mb-2">
    <label className="text-xs text-gray-500">Include doc:</label>
    <select
      value={selectedDocId || ''}
      onChange={e => setSelectedDocId(e.target.value ? Number(e.target.value) : null)}
      className="text-xs border rounded px-2 py-1"
    >
      <option value="">None</option>
      {docList.map(d => (
        <option key={d.user_doc_id} value={d.user_doc_id}>{d.filename}</option>
      ))}
    </select>
    {selectedDocId && (
      <span className="text-xs text-blue-600">📄 included in context</span>
    )}
  </div>
)}
```

Pass `user_doc_ids` to the `chat:query` IPC call:

```typescript
await window.api.invoke('chat:query', {
  query,
  conversation_id: conversationId,
  user_doc_ids: selectedDocId ? [selectedDocId] : [],
  stream: true,
})
```

Update `chat:query` IPC handler to fetch the user doc text and pass it to the sidecar:

```typescript
// In ipc-handlers.ts, inside chat:query handler:
let userDocText: string | undefined
if (payload.user_doc_ids?.length) {
  const row = getDb().prepare(
    'SELECT parsed_text FROM user_documents WHERE user_doc_id=?'
  ).get(payload.user_doc_ids[0]) as { parsed_text: string } | undefined
  userDocText = row?.parsed_text?.slice(0, 6000)  // cap at 6000 chars
}

// Include user_doc_text in the body sent to sidecar
await sidecar.streamRequest('/query-stream', {
  ...payload,
  user_doc_text: userDocText,
}, ...)
```

Update sidecar `/query-stream` to use `user_doc_text` if provided:

```python
class QueryRequest(BaseModel):
    # ... existing fields ...
    user_doc_text: str = ""

# In the event_generator, pass to assemble_prompt:
prompt, citations = assemble_prompt(
    query=req.query,
    chunks=chunks[:10],
    history=req.conversation_history,
    user_doc_text=req.user_doc_text or None,
    escalation_message=...,
    source_urls=urls,
)
```

## Verify Before Moving On

- [ ] In BuildingLookup, searching an address with violations and clicking "Explain my rights →" navigates to Chat with the query pre-filled and auto-submitted
- [ ] The Chat response references the specific violation classes/descriptions
- [ ] Rent-impairing violations (Class C, rentimpairing=Y) cause the response to mention rent withholding rights
- [ ] Uploading a lease PDF in My Documents, then selecting it in Chat → the response references specific terms from the lease
- [ ] With no doc selected, `user_doc_ids: []` sends no doc text and chat works normally
- [ ] Navigation from BuildingLookup to Chat clears the pending query so it doesn't retrigger on back-navigation

## Next Step
→ `28-byok-llm-integration.md`
