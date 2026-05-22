import { useState } from 'react'

const AUTHORITY_COLORS: Record<string, string> = {
  primary_law:     'bg-blue-100 text-blue-800',
  regulation:      'bg-teal-100 text-teal-800',
  agency_guidance: 'bg-green-100 text-green-800',
  explanatory:     'bg-gray-100 text-gray-700',
  dataset:         'bg-orange-100 text-orange-700',
}

const AUTHORITY_LABELS: Record<string, string> = {
  primary_law:     'Primary Law',
  regulation:      'Regulation',
  agency_guidance: 'Agency Guidance',
  explanatory:     'Guide',
  dataset:         'HPD Data',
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
                  <span className={`inline-block px-1.5 py-0.5 rounded text-xs ${AUTHORITY_COLORS[c.authority_level] || 'bg-gray-100 text-gray-700'}`}>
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
