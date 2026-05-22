# Step 26 — Source Library Screen

## Goal
Build the Source Library screen: grid of all knowledge-base sources with authority-level badges, topic filters, ingest status, and link to open each source URL.

## Prerequisites
- Step 25 complete (settings screen working)

## Instructions

### 1. Add `sources:list` IPC handler in `ipc-handlers.ts`

```typescript
ipcMain.handle('sources:list', async (_e, { topic, authority_level }: {
  topic?: string
  authority_level?: string
} = {}) => {
  const db = getDb()
  let query = `
    SELECT source_id, source_type, jurisdiction, topic, authority_level, authority_rank,
           url, title, parse_status, parse_error, is_manual, downloaded_at, bytes
    FROM sources
  `
  const conditions: string[] = []
  const params: unknown[] = []

  if (topic) { conditions.push('topic = ?'); params.push(topic) }
  if (authority_level) { conditions.push('authority_level = ?'); params.push(authority_level) }

  if (conditions.length) query += ' WHERE ' + conditions.join(' AND ')
  query += ' ORDER BY authority_rank ASC, source_id ASC'

  return db.prepare(query).all(...params)
})

ipcMain.handle('sources:get-topics', async () => {
  const db = getDb()
  return db.prepare('SELECT DISTINCT topic FROM sources ORDER BY topic').all()
    .map((r: any) => r.topic)
})
```

Add to `global.d.ts`:
```typescript
invoke(channel: 'sources:list', payload?: { topic?: string; authority_level?: string }): Promise<SourceEntry[]>
invoke(channel: 'sources:get-topics'): Promise<string[]>
```

### 2. Update `app/src/renderer/screens/SourceLibrary.tsx`

```tsx
import { useState, useEffect } from 'react'

interface SourceEntry {
  source_id: string
  source_type: string
  jurisdiction: string
  topic: string
  authority_level: string
  authority_rank: number
  url: string
  title: string | null
  parse_status: string
  parse_error: string | null
  is_manual: number
  downloaded_at: string | null
  bytes: number | null
}

const AUTHORITY_COLORS: Record<string, string> = {
  primary_law:    'bg-blue-100 text-blue-800 border-blue-200',
  regulation:     'bg-teal-100 text-teal-800 border-teal-200',
  agency_guidance: 'bg-green-100 text-green-800 border-green-200',
  explanatory:    'bg-gray-100 text-gray-700 border-gray-200',
  dataset:        'bg-orange-100 text-orange-700 border-orange-200',
}

const AUTHORITY_LABELS: Record<string, string> = {
  primary_law:    'Primary Law',
  regulation:     'Regulation',
  agency_guidance: 'Agency Guidance',
  explanatory:    'Guide',
  dataset:        'Dataset',
}

const STATUS_COLORS: Record<string, string> = {
  ok:         'text-green-600',
  pending:    'text-yellow-600',
  error:      'text-red-600',
  binary_pdf: 'text-blue-600',
}

const ALL_AUTHORITY_LEVELS = ['primary_law', 'regulation', 'agency_guidance', 'explanatory', 'dataset']

export default function SourceLibrary() {
  const [sources, setSources] = useState<SourceEntry[]>([])
  const [topics, setTopics] = useState<string[]>([])
  const [filterTopic, setFilterTopic] = useState('')
  const [filterAuthority, setFilterAuthority] = useState('')
  const [search, setSearch] = useState('')

  useEffect(() => {
    window.api.invoke('sources:get-topics').then(t => setTopics(t as string[]))
  }, [])

  useEffect(() => {
    window.api.invoke('sources:list', {
      topic: filterTopic || undefined,
      authority_level: filterAuthority || undefined,
    }).then(s => setSources(s as SourceEntry[]))
  }, [filterTopic, filterAuthority])

  const filtered = sources.filter(s =>
    !search || s.source_id.includes(search.toLowerCase()) || (s.title || '').toLowerCase().includes(search.toLowerCase())
  )

  const counts = {
    total: sources.length,
    ok: sources.filter(s => s.parse_status === 'ok').length,
    pending: sources.filter(s => s.parse_status === 'pending').length,
    error: sources.filter(s => s.parse_status === 'error').length,
    manual: sources.filter(s => s.is_manual).length,
  }

  return (
    <div className="p-6">
      <div className="flex items-start justify-between mb-4">
        <div>
          <h1 className="text-2xl font-bold">Source Library</h1>
          <p className="text-sm text-gray-500 mt-1">
            {counts.ok} parsed · {counts.pending} pending · {counts.error} errors · {counts.manual} manual
          </p>
        </div>
      </div>

      {/* Filters */}
      <div className="flex gap-3 mb-6 flex-wrap">
        <input
          value={search}
          onChange={e => setSearch(e.target.value)}
          placeholder="Search sources..."
          className="border rounded px-3 py-1.5 text-sm w-56"
        />
        <select
          value={filterTopic}
          onChange={e => setFilterTopic(e.target.value)}
          className="border rounded px-3 py-1.5 text-sm"
        >
          <option value="">All topics</option>
          {topics.map(t => <option key={t} value={t}>{t.replace(/_/g, ' ')}</option>)}
        </select>
        <select
          value={filterAuthority}
          onChange={e => setFilterAuthority(e.target.value)}
          className="border rounded px-3 py-1.5 text-sm"
        >
          <option value="">All authority levels</option>
          {ALL_AUTHORITY_LEVELS.map(a => (
            <option key={a} value={a}>{AUTHORITY_LABELS[a]}</option>
          ))}
        </select>
      </div>

      {/* Source grid */}
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-3">
        {filtered.map(src => (
          <div key={src.source_id} className="border rounded-lg p-3 hover:shadow-sm transition-shadow bg-white">
            {/* Header */}
            <div className="flex items-start justify-between gap-2 mb-2">
              <span className={`inline-block px-2 py-0.5 rounded text-xs border ${AUTHORITY_COLORS[src.authority_level] || 'bg-gray-100'}`}>
                {AUTHORITY_LABELS[src.authority_level] || src.authority_level}
              </span>
              <span className={`text-xs font-medium ${STATUS_COLORS[src.parse_status] || 'text-gray-500'}`}>
                {src.is_manual && src.parse_status === 'pending' ? '⚠ manual required' : src.parse_status}
              </span>
            </div>

            {/* Title / ID */}
            <p className="text-sm font-medium text-gray-800 mb-0.5 leading-tight">
              {src.title || src.source_id}
            </p>
            <p className="text-xs text-gray-400 font-mono mb-2">{src.source_id}</p>

            {/* Meta */}
            <div className="flex items-center gap-2 text-xs text-gray-400">
              <span className="uppercase">{src.source_type}</span>
              <span>·</span>
              <span>{src.jurisdiction}</span>
              {src.bytes && <><span>·</span><span>{(src.bytes / 1024).toFixed(0)} KB</span></>}
            </div>

            {/* Error */}
            {src.parse_error && (
              <p className="mt-1 text-xs text-red-500 truncate" title={src.parse_error}>
                {src.parse_error}
              </p>
            )}

            {/* Open source URL */}
            {src.url && (
              <button
                onClick={() => window.api.invoke('shell:open-url', { url: src.url })}
                className="mt-2 text-xs text-blue-600 hover:underline"
              >
                Open source ↗
              </button>
            )}
          </div>
        ))}
      </div>

      {filtered.length === 0 && (
        <p className="text-gray-400 text-sm mt-8 text-center">No sources match the current filters.</p>
      )}
    </div>
  )
}
```

## Verify Before Moving On

- [ ] Source Library shows all sources from DB (should be 100+ cards)
- [ ] Authority level badges render in correct colors
- [ ] "manual required" warning appears on sources that need browser download and haven't been parsed
- [ ] Topic and authority level dropdowns filter the grid correctly
- [ ] Search filters by source_id and title
- [ ] "Open source ↗" opens URL in system browser, not in Electron window
- [ ] Sources with `parse_status='error'` show the error message truncated
- [ ] Grid is readable at 1280×800 (default window size)

## Next Step
→ `27-explain-violations-bridge.md`
