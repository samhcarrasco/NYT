# Step 19 — Wire building:lookup IPC + Basic Building Screen

## Goal
Replace the stub `building:lookup` IPC handler with a real call to the sidecar. Build the basic building lookup screen with address search and results.

## Prerequisites
- Step 18 complete (chat:query wired to real sidecar)

## Instructions

### 1. Update `building:lookup` handler in `app/src/main/ipc-handlers.ts`

```typescript
ipcMain.handle('building:lookup', async (_e, { address }: { address: string }) => {
  try {
    return await sidecar.request('/building-lookup', { address })
  } catch {
    return { violations: [], complaints: [], registrations: [], error: 'Sidecar unavailable' }
  }
})
```

### 2. Update `app/src/renderer/screens/BuildingLookup.tsx`

```tsx
import { useState } from 'react'

interface Violation {
  class: string
  novdescription: string
  currentstatus: string
  inspectiondate: string
  rentimpairing: string
  apartment: string
}

interface Complaint {
  major_category: string
  minor_category: string
  status_description: string
  received_date: string
}

interface LookupResult {
  violations: Violation[]
  complaints: Complaint[]
  registrations: object[]
}

const CLASS_COLORS: Record<string, string> = {
  A: 'bg-yellow-100 text-yellow-800',
  B: 'bg-orange-100 text-orange-800',
  C: 'bg-red-100 text-red-800',
}

export default function BuildingLookup() {
  const [address, setAddress] = useState('')
  const [result, setResult] = useState<LookupResult | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function doLookup() {
    if (!address.trim()) return
    setLoading(true)
    setError('')
    setResult(null)
    try {
      const r = await window.api.invoke('building:lookup', { address }) as LookupResult
      setResult(r)
    } catch {
      setError('Lookup failed. Try again.')
    } finally {
      setLoading(false)
    }
  }

  const openViolationsExplain = () => {
    if (!result) return
    const summary = result.violations.slice(0, 5)
      .map(v => `Class ${v.class}: ${v.novdescription} (${v.currentstatus})`)
      .join('\n')
    window.api.invoke('chat:query', {
      query: `My building at ${address} has these HPD violations:\n${summary}\n\nWhat do these mean for my tenant rights?`,
      conversation_id: crypto.randomUUID(),
    })
    // Navigate to Chat — for now just alert
    alert('Violation explanation will open in the Chat screen (navigation to be wired in step 30)')
  }

  return (
    <div className="p-6 max-w-4xl">
      <h1 className="text-2xl font-bold mb-2">Building Lookup</h1>
      <p className="text-gray-500 text-sm mb-6">
        Search HPD records for violations, complaints, and registration status.
      </p>

      {/* Search */}
      <div className="flex gap-2 mb-6">
        <input
          value={address}
          onChange={e => setAddress(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && doLookup()}
          placeholder="123 Main Street Brooklyn"
          className="flex-1 border rounded-lg p-3 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
        <button
          onClick={doLookup}
          disabled={loading || !address.trim()}
          className="px-4 bg-blue-600 text-white rounded-lg text-sm font-medium disabled:opacity-40 hover:bg-blue-700"
        >
          {loading ? 'Searching...' : 'Search'}
        </button>
      </div>

      {error && <p className="text-red-600 text-sm mb-4">{error}</p>}

      {result && (
        <div className="space-y-6">
          {/* Summary */}
          <div className="flex gap-4">
            <div className="bg-red-50 border border-red-200 rounded p-3 text-center">
              <div className="text-2xl font-bold text-red-700">{result.violations.length}</div>
              <div className="text-xs text-red-600">HPD Violations</div>
            </div>
            <div className="bg-orange-50 border border-orange-200 rounded p-3 text-center">
              <div className="text-2xl font-bold text-orange-700">{result.complaints.length}</div>
              <div className="text-xs text-orange-600">Complaints</div>
            </div>
            {result.violations.length > 0 && (
              <button
                onClick={openViolationsExplain}
                className="px-4 py-2 bg-blue-600 text-white rounded text-sm self-center"
              >
                Explain my rights →
              </button>
            )}
          </div>

          {/* Violations table */}
          {result.violations.length > 0 && (
            <div>
              <h2 className="font-semibold mb-2">HPD Violations</h2>
              <div className="border rounded overflow-hidden">
                <table className="w-full text-sm">
                  <thead className="bg-gray-50 border-b">
                    <tr>
                      <th className="text-left px-3 py-2">Class</th>
                      <th className="text-left px-3 py-2">Description</th>
                      <th className="text-left px-3 py-2">Apt</th>
                      <th className="text-left px-3 py-2">Status</th>
                      <th className="text-left px-3 py-2">Date</th>
                      <th className="text-left px-3 py-2">Rent Impairing</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.violations.slice(0, 25).map((v, i) => (
                      <tr key={i} className="border-b last:border-0">
                        <td className="px-3 py-2">
                          <span className={`px-2 py-0.5 rounded text-xs font-medium ${CLASS_COLORS[v.class] || 'bg-gray-100'}`}>
                            {v.class}
                          </span>
                        </td>
                        <td className="px-3 py-2 text-xs max-w-xs">{v.novdescription}</td>
                        <td className="px-3 py-2 text-xs">{v.apartment}</td>
                        <td className="px-3 py-2 text-xs">{v.currentstatus}</td>
                        <td className="px-3 py-2 text-xs">{v.inspectiondate?.slice(0, 10)}</td>
                        <td className="px-3 py-2 text-xs">
                          {v.rentimpairing === 'Y' && (
                            <span className="text-red-600 font-medium">Yes</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {result.violations.length > 25 && (
                  <p className="text-xs text-gray-500 px-3 py-2">
                    Showing 25 of {result.violations.length} violations.
                  </p>
                )}
              </div>
            </div>
          )}

          {/* No results */}
          {result.violations.length === 0 && result.complaints.length === 0 && (
            <p className="text-gray-500 text-sm">
              No HPD records found for this address. Try checking the spelling or searching by BBL.
            </p>
          )}
        </div>
      )}
    </div>
  )
}
```

## Verify Before Moving On

- [ ] Building Lookup screen renders with address input and Search button
- [ ] Searching a real NYC address (e.g., "1 Broadway New York") returns data from HPD tables (if loaded)
- [ ] Violations table shows Class A/B/C badges with correct colors (yellow/orange/red)
- [ ] "Rent Impairing: Yes" appears in red for Class C rent-impairing violations
- [ ] Empty address returns no crash — button is disabled when input is empty
- [ ] Searching a fictional address returns "No HPD records found" gracefully
- [ ] The table limits to 25 rows, shows count if there are more

## Next Step
→ `20-sse-streaming.md`
