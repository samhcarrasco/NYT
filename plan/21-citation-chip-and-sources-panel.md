# Step 21 — Citation Chip and Sources Panel

## Goal
Build the `CitationChip` component (inline `[N]` badge with hover tooltip) and the `SourcesPanel` collapsible section that appears below each assistant message.

## Prerequisites
- Step 20 complete (streaming chat working)

## Instructions

### 1. Create `app/src/renderer/components/CitationChip.tsx`

```tsx
import { useState } from 'react'
import { shell } from 'electron'

interface Citation {
  label: string
  source_id: string
  heading_path: string
  law_citation?: string | null
  authority_level: string
  url: string
  excerpt: string
}

const AUTHORITY_LABELS: Record<string, string> = {
  primary_law:    'Primary Law',
  regulation:     'Regulation',
  agency_guidance: 'Agency Guidance',
  explanatory:    'Guide',
  dataset:        'HPD Data',
}

const AUTHORITY_COLORS: Record<string, string> = {
  primary_law:    'bg-blue-100 text-blue-800 border-blue-200',
  regulation:     'bg-teal-100 text-teal-800 border-teal-200',
  agency_guidance: 'bg-green-100 text-green-800 border-green-200',
  explanatory:    'bg-gray-100 text-gray-700 border-gray-200',
  dataset:        'bg-orange-100 text-orange-700 border-orange-200',
}

export default function CitationChip({ citation }: { citation: Citation }) {
  const [open, setOpen] = useState(false)
  const colorClass = AUTHORITY_COLORS[citation.authority_level] || 'bg-gray-100 text-gray-700'

  function openSource(e: React.MouseEvent) {
    e.stopPropagation()
    if (citation.url) {
      // In Electron, use shell.openExternal via IPC
      window.api.invoke('shell:open-url', { url: citation.url })
    }
  }

  return (
    <span className="relative inline-block">
      <button
        onClick={() => setOpen(!open)}
        className={`inline-flex items-center px-1.5 py-0.5 rounded text-xs font-mono border ${colorClass} cursor-pointer hover:opacity-80 transition-opacity`}
      >
        {citation.label}
      </button>

      {open && (
        <>
          {/* Backdrop */}
          <div className="fixed inset-0 z-10" onClick={() => setOpen(false)} />

          {/* Tooltip */}
          <div className="absolute bottom-full left-0 mb-2 w-72 bg-white border border-gray-200 rounded-lg shadow-lg p-3 z-20 text-left">
            <div className="flex items-start justify-between gap-2 mb-1">
              <span className={`inline-block px-1.5 py-0.5 rounded text-xs border ${colorClass}`}>
                {AUTHORITY_LABELS[citation.authority_level] || citation.authority_level}
              </span>
              {citation.url && (
                <button
                  onClick={openSource}
                  className="text-xs text-blue-600 hover:underline shrink-0"
                >
                  Open source ↗
                </button>
              )}
            </div>

            <p className="text-xs font-medium text-gray-800 mb-1">{citation.heading_path}</p>
            {citation.law_citation && (
              <p className="text-xs text-blue-700 font-mono mb-1">{citation.law_citation}</p>
            )}
            <p className="text-xs text-gray-500 line-clamp-3">{citation.excerpt}</p>
          </div>
        </>
      )}
    </span>
  )
}
```

### 2. Add `shell:open-url` IPC handler to `ipc-handlers.ts`

```typescript
import { shell } from 'electron'

ipcMain.handle('shell:open-url', async (_e, { url }: { url: string }) => {
  if (url.startsWith('http://') || url.startsWith('https://')) {
    await shell.openExternal(url)
  }
})
```

Also add to `global.d.ts`:
```typescript
// Add to the invoke overloads:
invoke(channel: 'shell:open-url', payload: { url: string }): Promise<void>
```

### 3. Create `app/src/renderer/components/SourcesPanel.tsx`

```tsx
import { useState } from 'react'

interface Citation {
  label: string
  source_id: string
  heading_path: string
  law_citation?: string | null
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

const AUTHORITY_LABELS: Record<string, string> = {
  primary_law:    'Primary Law',
  regulation:     'Regulation',
  agency_guidance: 'Agency Guidance',
  explanatory:    'Guide',
  dataset:        'HPD Data',
}

export default function SourcesPanel({ citations }: { citations: Citation[] }) {
  const [expanded, setExpanded] = useState(false)

  if (!citations || citations.length === 0) return null

  return (
    <div className="mt-3 pt-3 border-t border-gray-100">
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-1 text-xs text-gray-500 hover:text-gray-700 transition-colors"
      >
        <span>{expanded ? '▾' : '▸'}</span>
        <span>{citations.length} source{citations.length !== 1 ? 's' : ''} used</span>
      </button>

      {expanded && (
        <div className="mt-2 space-y-2">
          {citations.map((c, i) => (
            <div key={i} className="flex items-start gap-2 p-2 rounded bg-gray-50 border border-gray-100">
              <span className="font-mono text-xs text-gray-400 shrink-0 mt-0.5">{c.label}</span>
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-1.5 mb-0.5 flex-wrap">
                  <span className={`inline-block px-1.5 py-0.5 rounded text-xs ${AUTHORITY_COLORS[c.authority_level]}`}>
                    {AUTHORITY_LABELS[c.authority_level] || c.authority_level}
                  </span>
                  {c.law_citation && (
                    <span className="text-xs font-mono text-blue-700">{c.law_citation}</span>
                  )}
                </div>
                <p className="text-xs text-gray-700 truncate">{c.heading_path}</p>
                <p className="text-xs text-gray-500 mt-0.5 line-clamp-2">{c.excerpt}</p>
                {c.url && (
                  <button
                    onClick={() => window.api.invoke('shell:open-url', { url: c.url })}
                    className="text-xs text-blue-600 hover:underline mt-0.5"
                  >
                    View source ↗
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
```

### 4. Update `Chat.tsx` to parse inline citations and render chips

```tsx
import CitationChip from '../components/CitationChip'
import SourcesPanel from '../components/SourcesPanel'

// Replace the simple <p className="..."> for assistant messages with:
function renderMessageContent(content: string, citations: Citation[]) {
  const citationMap = new Map(citations.map(c => [c.label, c]))
  const parts = content.split(/(\[\d+\])/g)
  return parts.map((part, i) => {
    const citation = citationMap.get(part)
    if (citation) {
      return <CitationChip key={i} citation={citation} />
    }
    return <span key={i}>{part}</span>
  })
}

// In the JSX for assistant messages:
// <div className="text-sm">{renderMessageContent(msg.content, msg.citations || [])}</div>
// <SourcesPanel citations={msg.citations || []} />
```

## Verify Before Moving On

- [ ] `[1]`, `[2]` labels in assistant message text render as blue/teal/green/gray chips (depending on authority level)
- [ ] Clicking a citation chip opens a tooltip with source name, heading, law citation, and excerpt
- [ ] "Open source ↗" in tooltip opens the URL in the system browser (not inside Electron)
- [ ] SourcesPanel shows "2 sources used" button below the message
- [ ] Clicking the button expands the panel showing all citations as cards
- [ ] Cards show authority level badge + heading path + excerpt + "View source" link
- [ ] Closing the chip tooltip by clicking elsewhere works
- [ ] No console errors when `citations` is an empty array

## Next Step
→ `22-copy-to-clipboard-mode.md`
