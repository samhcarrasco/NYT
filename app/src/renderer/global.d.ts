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

interface Citation {
  label: string
  source_id: string
  heading_path: string
  law_citation?: string
  authority_level: string
  url: string
  excerpt: string
}

interface Window {
  api: {
    invoke(channel: 'chat:query', payload: {
      query: string
      conversation_id: string
      user_doc_ids?: number[]
      stream?: boolean
    }): Promise<{ response: string; citations: Citation[]; escalation: string | null; confidence: number }>

    invoke(channel: 'chat:history'): Promise<{ conversation_id: string; title: string; updated_at: string }[]>

    invoke(channel: 'building:lookup', payload: { address: string }): Promise<{
      violations: object[]
      complaints: object[]
      registrations: object[]
    }>

    invoke(channel: 'corpus:status'): Promise<{
      total_chunks: number
      embedded: number
      sources_ok: number
    }>

    invoke(channel: 'sources:list', payload?: { topic?: string; authority_level?: string }): Promise<SourceEntry[]>
    invoke(channel: 'sources:get-topics'): Promise<string[]>
    invoke(channel: 'shell:open-url', payload: { url: string }): Promise<void>

    invoke(channel: 'cli:status'): Promise<{
      claude?: { available: boolean; path?: string; version?: string }
      codex?: { available: boolean; path?: string; version?: string }
    }>

    invoke(channel: 'settings:get'): Promise<{ llm_mode: string; [key: string]: unknown }>
    invoke(channel: 'settings:set', payload: { key: string; value: unknown }): Promise<{ ok: boolean }>

    invoke(channel: string, payload?: unknown): Promise<unknown>

    on(channel: string, callback: (...args: unknown[]) => void): void
    off(channel: string, callback: (...args: unknown[]) => void): void
  }
}
