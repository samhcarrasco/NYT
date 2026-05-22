# Step 23 — Conversation Persistence

## Goal
Persist conversations and turns to SQLite. Show past conversations in a sidebar. Clicking a past conversation loads it.

## Prerequisites
- Step 22 complete (full chat flow working)

## Instructions

### 1. Add SQLite helpers to `app/src/main/db.ts`

```typescript
import Database from 'better-sqlite3'
import path from 'path'
import { app } from 'electron'

// DB is in the nyc-tenant-data/processed/ directory
const DB_PATH = path.join(
  app.getAppPath(),
  '../nyc-tenant-data/processed/tenant_rights.db'
)

let _db: Database.Database | null = null

export function getDb(): Database.Database {
  if (!_db) {
    _db = new Database(DB_PATH)
    _db.pragma('journal_mode = WAL')
    _db.pragma('foreign_keys = ON')
  }
  return _db
}

export function saveConversation(id: string, title: string, userDocIds: number[] = []): void {
  const db = getDb()
  db.prepare(`
    INSERT OR IGNORE INTO conversations (conversation_id, created_at, updated_at, title, user_doc_ids)
    VALUES (?, datetime('now'), datetime('now'), ?, ?)
  `).run(id, title, JSON.stringify(userDocIds))
}

export function updateConversationTitle(id: string, title: string): void {
  const db = getDb()
  db.prepare(`
    UPDATE conversations SET title=?, updated_at=datetime('now') WHERE conversation_id=?
  `).run(title, id)
}

export function saveTurn(
  conversationId: string,
  turnIndex: number,
  role: 'user' | 'assistant',
  content: string,
  extra: { retrievalMs?: number; promptTokens?: number } = {}
): void {
  const db = getDb()
  db.prepare(`
    INSERT OR IGNORE INTO conversation_turns
      (conversation_id, turn_index, role, content, retrieval_ms, prompt_tokens, created_at)
    VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
  `).run(
    conversationId, turnIndex, role, content,
    extra.retrievalMs || null, extra.promptTokens || null
  )
  db.prepare(`UPDATE conversations SET updated_at=datetime('now') WHERE conversation_id=?`).run(conversationId)
}

export function getConversations(limit = 50): object[] {
  const db = getDb()
  return db.prepare(`
    SELECT conversation_id, title, updated_at
    FROM conversations
    WHERE archived=0
    ORDER BY updated_at DESC
    LIMIT ?
  `).all(limit)
}

export function getTurns(conversationId: string): object[] {
  const db = getDb()
  return db.prepare(`
    SELECT role, content, turn_index, created_at
    FROM conversation_turns
    WHERE conversation_id=?
    ORDER BY turn_index ASC
  `).all(conversationId)
}

export function deleteConversation(conversationId: string): void {
  const db = getDb()
  db.prepare(`UPDATE conversations SET archived=1 WHERE conversation_id=?`).run(conversationId)
}
```

### 2. Wire up IPC handlers in `ipc-handlers.ts`

```typescript
import { saveConversation, saveTurn, getConversations, getTurns, deleteConversation, updateConversationTitle } from './db'

// Replace stub handlers:
ipcMain.handle('chat:history', async () => {
  return getConversations()
})

ipcMain.handle('chat:get-turns', async (_e, { conversation_id }: { conversation_id: string }) => {
  return getTurns(conversation_id)
})

ipcMain.handle('chat:delete', async (_e, { conversation_id }: { conversation_id: string }) => {
  deleteConversation(conversation_id)
  return { ok: true }
})

// Update chat:query handler to save turns after getting response:
// After getting result from sidecar, call:
// saveConversation(payload.conversation_id, payload.query.slice(0, 60))
// saveTurn(payload.conversation_id, 0, 'user', payload.query)
// saveTurn(payload.conversation_id, 1, 'assistant', result.response)
```

### 3. Create `app/src/renderer/components/ConversationList.tsx`

```tsx
import { useEffect, useState } from 'react'

interface ConversationSummary {
  conversation_id: string
  title: string
  updated_at: string
}

export default function ConversationList({
  activeId,
  onSelect,
  onNew,
}: {
  activeId: string
  onSelect: (id: string) => void
  onNew: () => void
}) {
  const [conversations, setConversations] = useState<ConversationSummary[]>([])

  async function loadHistory() {
    const result = await window.api.invoke('chat:history') as ConversationSummary[]
    setConversations(result)
  }

  useEffect(() => {
    loadHistory()
    // Refresh every 10s
    const timer = setInterval(loadHistory, 10000)
    return () => clearInterval(timer)
  }, [])

  async function deleteConv(id: string, e: React.MouseEvent) {
    e.stopPropagation()
    await window.api.invoke('chat:delete', { conversation_id: id })
    loadHistory()
  }

  return (
    <div className="flex flex-col h-full">
      <div className="px-3 py-2 border-b border-gray-700">
        <button
          onClick={onNew}
          className="w-full text-left px-3 py-2 rounded text-sm bg-blue-600 text-white hover:bg-blue-700 transition-colors"
        >
          + New conversation
        </button>
      </div>
      <div className="flex-1 overflow-auto">
        {conversations.length === 0 && (
          <p className="px-3 py-4 text-xs text-gray-500">No past conversations</p>
        )}
        {conversations.map(c => (
          <div
            key={c.conversation_id}
            onClick={() => onSelect(c.conversation_id)}
            className={`group flex items-start px-3 py-2 cursor-pointer hover:bg-gray-800 ${
              c.conversation_id === activeId ? 'bg-gray-800' : ''
            }`}
          >
            <div className="flex-1 min-w-0">
              <p className="text-xs text-gray-300 truncate">{c.title || 'Untitled'}</p>
              <p className="text-xs text-gray-500">{c.updated_at?.slice(0, 10)}</p>
            </div>
            <button
              onClick={(e) => deleteConv(c.conversation_id, e)}
              className="opacity-0 group-hover:opacity-100 text-gray-500 hover:text-red-400 text-xs ml-1 shrink-0"
            >
              ✕
            </button>
          </div>
        ))}
      </div>
    </div>
  )
}
```

### 4. Update `Chat.tsx` to use ConversationList

Wrap the Chat screen in a layout with the sidebar:

```tsx
// In Chat.tsx, replace the outer div with:
<div className="flex h-full">
  {/* Conversation sidebar */}
  <div className="w-48 border-r bg-gray-900 shrink-0">
    <ConversationList
      activeId={conversationId}
      onSelect={loadConversation}
      onNew={startNewConversation}
    />
  </div>
  {/* Chat area */}
  <div className="flex-1 flex flex-col">
    {/* existing chat UI */}
  </div>
</div>
```

Add `loadConversation` and `startNewConversation` functions:

```tsx
const [conversationId, setConversationId] = useState(() => crypto.randomUUID())

function startNewConversation() {
  setConversationId(crypto.randomUUID())
  setMessages([])
}

async function loadConversation(id: string) {
  const turns = await window.api.invoke('chat:get-turns', { conversation_id: id }) as {
    role: 'user' | 'assistant', content: string
  }[]
  setConversationId(id)
  setMessages(turns.map(t => ({ role: t.role, content: t.content })))
}
```

## Verify Before Moving On

- [ ] Sending a query saves a conversation to the DB (check with `sqlite3 tenant_rights.db "SELECT * FROM conversations LIMIT 5"`)
- [ ] Past conversations appear in the sidebar within 10 seconds
- [ ] Clicking a past conversation loads its messages
- [ ] "New conversation" button clears the chat and generates a new UUID
- [ ] Delete button (appears on hover) archives the conversation
- [ ] After deleting, conversation disappears from the list
- [ ] `better-sqlite3` loads without native module errors on Windows (may need to `npm rebuild` if issues)

## Next Step
→ `24-my-documents-screen.md`
