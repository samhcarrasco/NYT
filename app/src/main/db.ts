import Database from 'better-sqlite3'
import path from 'path'
import { app } from 'electron'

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
  getDb().prepare(`
    INSERT OR IGNORE INTO conversations (conversation_id, created_at, updated_at, title, user_doc_ids)
    VALUES (?, datetime('now'), datetime('now'), ?, ?)
  `).run(id, title, JSON.stringify(userDocIds))
}

export function saveTurn(
  conversationId: string,
  turnIndex: number,
  role: 'user' | 'assistant',
  content: string,
  extra: { retrievalMs?: number; promptTokens?: number } = {}
): void {
  getDb().prepare(`
    INSERT OR IGNORE INTO conversation_turns
      (conversation_id, turn_index, role, content, retrieval_ms, prompt_tokens, created_at)
    VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
  `).run(conversationId, turnIndex, role, content, extra.retrievalMs || null, extra.promptTokens || null)
  getDb().prepare(`UPDATE conversations SET updated_at=datetime('now') WHERE conversation_id=?`).run(conversationId)
}

export function getConversations(limit = 50): unknown[] {
  return getDb().prepare(`
    SELECT conversation_id, title, updated_at
    FROM conversations
    WHERE archived=0
    ORDER BY updated_at DESC
    LIMIT ?
  `).all(limit)
}

export function getTurns(conversationId: string): unknown[] {
  return getDb().prepare(`
    SELECT role, content, turn_index, created_at
    FROM conversation_turns
    WHERE conversation_id=?
    ORDER BY turn_index ASC
  `).all(conversationId)
}

export function deleteConversation(conversationId: string): void {
  getDb().prepare(`UPDATE conversations SET archived=1 WHERE conversation_id=?`).run(conversationId)
}
