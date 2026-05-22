import { useState } from 'react'

const AUTHORITY_LABELS: Record<string, string> = {
  primary_law:     'Primary Law',
  regulation:      'Regulation',
  agency_guidance: 'Agency Guidance',
  explanatory:     'Guide',
  dataset:         'HPD Data',
}

const AUTHORITY_COLORS: Record<string, string> = {
  primary_law:     'bg-blue-100 text-blue-800 border-blue-200',
  regulation:      'bg-teal-100 text-teal-800 border-teal-200',
  agency_guidance: 'bg-green-100 text-green-800 border-green-200',
  explanatory:     'bg-gray-100 text-gray-700 border-gray-200',
  dataset:         'bg-orange-100 text-orange-700 border-orange-200',
}

export default function CitationChip({ citation }: { citation: Citation }) {
  const [open, setOpen] = useState(false)
  const colorClass = AUTHORITY_COLORS[citation.authority_level] || 'bg-gray-100 text-gray-700 border-gray-200'

  function openSource(e: React.MouseEvent) {
    e.stopPropagation()
    if (citation.url) {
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
          <div className="fixed inset-0 z-10" onClick={() => setOpen(false)} />
          <div className="absolute bottom-full left-0 mb-2 w-72 bg-white border border-gray-200 rounded-lg shadow-lg p-3 z-20 text-left">
            <div className="flex items-start justify-between gap-2 mb-1">
              <span className={`inline-block px-1.5 py-0.5 rounded text-xs border ${colorClass}`}>
                {AUTHORITY_LABELS[citation.authority_level] || citation.authority_level}
              </span>
              {citation.url && (
                <button onClick={openSource} className="text-xs text-blue-600 hover:underline shrink-0">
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
