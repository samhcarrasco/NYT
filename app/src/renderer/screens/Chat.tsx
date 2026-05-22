import { useState, useRef, useEffect } from 'react'
import CitationChip from '../components/CitationChip'
import SourcesPanel from '../components/SourcesPanel'
import { useAppContext } from '../AppContext'

interface Message {
  role: 'user' | 'assistant'
  content: string
  citations?: Citation[]
  escalation?: string | null
}

function renderMessageContent(content: string, citations: Citation[]) {
  const citationMap = new Map(citations.map(c => [c.label, c]))
  const parts = content.split(/(\[\d+\])/g)
  return parts.map((part, i) => {
    const citation = citationMap.get(part)
    if (citation) return <CitationChip key={i} citation={citation} />
    return <span key={i}>{part}</span>
  })
}

export default function Chat() {
  const [messages, setMessages] = useState<Message[]>([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [conversationId] = useState(() => crypto.randomUUID())
  const bottomRef = useRef<HTMLDivElement>(null)
  const { pendingQuery, setPendingQuery } = useAppContext()

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  useEffect(() => {
    if (pendingQuery) {
      setPendingQuery(null)
      setTimeout(() => sendQuery(pendingQuery.query), 100)
    }
  }, [pendingQuery])

  async function sendQuery(queryOverride?: string) {
    const query = (queryOverride || input).trim()
    if (!query || loading) return

    setInput('')
    setMessages(prev => [...prev, { role: 'user', content: query }])
    setLoading(true)

    const acc = { text: '' }

    // Declare with let so cleanup (defined next) can close over them
    let handleDone: (...args: unknown[]) => void
    let handleError: (...args: unknown[]) => void

    const handleChunk = (...args: unknown[]) => {
      const data = args[0] as { conversation_id: string; delta: string }
      if (data.conversation_id !== conversationId) return
      acc.text += data.delta
      setMessages(prev => {
        const msgs = [...prev]
        const last = msgs[msgs.length - 1]
        if (last?.role === 'assistant') {
          msgs[msgs.length - 1] = { ...last, content: acc.text }
        } else {
          msgs.push({ role: 'assistant', content: acc.text })
        }
        return msgs
      })
    }

    const cleanup = () => {
      window.api.off('stream:chunk', handleChunk)
      window.api.off('stream:done', handleDone)
      window.api.off('stream:error', handleError)
    }

    handleDone = (...args: unknown[]) => {
      const data = args[0] as { conversation_id: string; citations: Citation[]; escalation?: string | null }
      if (data.conversation_id !== conversationId) return
      setMessages(prev => {
        const msgs = [...prev]
        const last = msgs[msgs.length - 1]
        if (last?.role === 'assistant') {
          msgs[msgs.length - 1] = { ...last, citations: data.citations, escalation: data.escalation ?? null }
        }
        return msgs
      })
      setLoading(false)
      cleanup()
    }

    handleError = (...args: unknown[]) => {
      const data = args[0] as { conversation_id: string; message: string }
      if (data.conversation_id !== conversationId) return
      const errorContent = `**CLI error:** ${data.message}\n\nTry switching to Copy mode in Settings, or re-authenticate: \`claude login\` in your terminal.`
      setMessages(prev => {
        const msgs = [...prev]
        const last = msgs[msgs.length - 1]
        if (last?.role === 'assistant') {
          msgs[msgs.length - 1] = { ...last, content: errorContent }
        } else {
          msgs.push({ role: 'assistant', content: errorContent, citations: [] })
        }
        return msgs
      })
      // handleDone fires after error and calls cleanup + setLoading(false)
    }

    window.api.on('stream:chunk', handleChunk)
    window.api.on('stream:done', handleDone)
    window.api.on('stream:error', handleError)

    try {
      await window.api.invoke('chat:query', { query, conversation_id: conversationId, stream: true })
    } catch {
      setMessages(prev => [...prev, { role: 'assistant', content: 'An error occurred. Please try again.' }])
      setLoading(false)
      cleanup()
    }
  }

  return (
    <div className="flex flex-col h-full">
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
              {msg.escalation && (
                <div className="mb-3 p-3 bg-red-50 border border-red-200 rounded text-red-800 text-sm whitespace-pre-line">
                  {msg.escalation}
                </div>
              )}
              <div className="text-sm whitespace-pre-wrap">
                {msg.role === 'assistant'
                  ? renderMessageContent(msg.content, msg.citations || [])
                  : msg.content}
              </div>
              {msg.role === 'assistant' && (
                <SourcesPanel citations={msg.citations || []} />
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

      <div className="px-6 py-2 text-xs text-center text-gray-400 bg-gray-50 border-t">
        This is general legal information, not legal advice. For urgent situations, contact Legal Services NYC: 917-661-4500.
      </div>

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
