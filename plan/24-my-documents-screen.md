# Step 24 — My Documents Screen

## Goal
Build the My Documents screen: drag-and-drop file upload, document list with parse status, and document detail panel. Documents are parsed by the sidecar and their text stored in SQLite.

## Prerequisites
- Step 23 complete (conversation persistence working)

## Instructions

### 1. Add user documents IPC handlers in `ipc-handlers.ts`

```typescript
import { dialog } from 'electron'
import fs from 'fs'
import path from 'path'
import crypto from 'crypto'

const USER_DOCS_DIR = path.join(app.getPath('userData'), 'user_documents')

ipcMain.handle('docs:upload', async (_e, { file_path, doc_type }: { file_path: string, doc_type: string }) => {
  // Copy file to user data dir
  if (!fs.existsSync(USER_DOCS_DIR)) fs.mkdirSync(USER_DOCS_DIR, { recursive: true })

  const filename = path.basename(file_path)
  const dest = path.join(USER_DOCS_DIR, `${Date.now()}_${filename}`)
  fs.copyFileSync(file_path, dest)

  const stat = fs.statSync(dest)
  const sha256 = crypto.createHash('sha256').update(fs.readFileSync(dest)).digest('hex')

  const db = getDb()
  const result = db.prepare(`
    INSERT INTO user_documents (filename, file_path, mime_type, byte_size, sha256, uploaded_at, doc_type, parse_status)
    VALUES (?, ?, ?, ?, ?, datetime('now'), ?, 'pending')
  `).run(filename, dest, 'application/octet-stream', stat.size, sha256, doc_type)

  const user_doc_id = result.lastInsertRowid as number

  // Parse in background via sidecar
  sidecar.request('/parse-document', { file_path: dest, doc_type }).then((parsed: any) => {
    db.prepare(`
      UPDATE user_documents SET parsed_text=?, parse_status='ok' WHERE user_doc_id=?
    `).run(parsed.text, user_doc_id)
  }).catch((err: Error) => {
    db.prepare(`
      UPDATE user_documents SET parse_status='error' WHERE user_doc_id=?
    `).run(user_doc_id)
  })

  return { user_doc_id }
})

ipcMain.handle('docs:list', async () => {
  return getDb().prepare(`
    SELECT user_doc_id, filename, doc_type, parse_status, byte_size, uploaded_at
    FROM user_documents
    ORDER BY uploaded_at DESC
  `).all()
})

ipcMain.handle('docs:get-text', async (_e, { user_doc_id }: { user_doc_id: number }) => {
  const row = getDb().prepare(`
    SELECT filename, parsed_text, parse_status, doc_type, notes FROM user_documents WHERE user_doc_id=?
  `).get(user_doc_id) as any
  return row
})

ipcMain.handle('docs:delete', async (_e, { user_doc_id }: { user_doc_id: number }) => {
  const row = getDb().prepare(`SELECT file_path FROM user_documents WHERE user_doc_id=?`).get(user_doc_id) as any
  if (row?.file_path && fs.existsSync(row.file_path)) {
    fs.unlinkSync(row.file_path)
  }
  getDb().prepare(`DELETE FROM user_documents WHERE user_doc_id=?`).run(user_doc_id)
  return { ok: true }
})

ipcMain.handle('docs:open-picker', async () => {
  const result = await dialog.showOpenDialog({
    title: 'Select a document',
    filters: [
      { name: 'Documents', extensions: ['pdf', 'docx', 'txt', 'png', 'jpg', 'jpeg'] }
    ],
    properties: ['openFile'],
  })
  if (result.canceled || !result.filePaths.length) return null
  return result.filePaths[0]
})
```

Add `docs:get-text` and `docs:open-picker` to `global.d.ts`.

### 2. Update `app/src/renderer/screens/MyDocuments.tsx`

```tsx
import { useState, useEffect, useCallback } from 'react'

interface UserDocument {
  user_doc_id: number
  filename: string
  doc_type: string
  parse_status: 'pending' | 'ok' | 'error'
  byte_size: number
  uploaded_at: string
}

const DOC_TYPES = ['lease', 'notice', 'letter', 'other']

const STATUS_BADGES: Record<string, string> = {
  pending: 'bg-yellow-100 text-yellow-800',
  ok: 'bg-green-100 text-green-800',
  error: 'bg-red-100 text-red-800',
}

export default function MyDocuments() {
  const [docs, setDocs] = useState<UserDocument[]>([])
  const [selected, setSelected] = useState<UserDocument | null>(null)
  const [selectedText, setSelectedText] = useState('')
  const [uploading, setUploading] = useState(false)
  const [dragOver, setDragOver] = useState(false)

  async function loadDocs() {
    const result = await window.api.invoke('docs:list') as UserDocument[]
    setDocs(result)
  }

  useEffect(() => { loadDocs() }, [])

  async function uploadFile(filePath: string, docType = 'other') {
    setUploading(true)
    try {
      await window.api.invoke('docs:upload', { file_path: filePath, doc_type: docType })
      await loadDocs()
    } finally {
      setUploading(false)
    }
  }

  async function openPicker() {
    const filePath = await window.api.invoke('docs:open-picker') as string | null
    if (filePath) await uploadFile(filePath)
  }

  async function selectDoc(doc: UserDocument) {
    setSelected(doc)
    const detail = await window.api.invoke('docs:get-text', { user_doc_id: doc.user_doc_id }) as { parsed_text: string }
    setSelectedText(detail?.parsed_text || '')
  }

  async function deleteDoc(id: number, e: React.MouseEvent) {
    e.stopPropagation()
    await window.api.invoke('docs:delete', { user_doc_id: id })
    if (selected?.user_doc_id === id) setSelected(null)
    loadDocs()
  }

  const onDrop = useCallback(async (e: React.DragEvent) => {
    e.preventDefault()
    setDragOver(false)
    const file = e.dataTransfer.files[0]
    if (file) {
      // In Electron, DataTransfer files have a path property
      const filePath = (file as any).path
      if (filePath) await uploadFile(filePath)
    }
  }, [])

  return (
    <div className="flex h-full">
      {/* List panel */}
      <div className="w-80 border-r flex flex-col">
        <div className="p-4 border-b">
          <h1 className="text-lg font-semibold mb-3">My Documents</h1>
          {/* Upload zone */}
          <div
            onDragOver={e => { e.preventDefault(); setDragOver(true) }}
            onDragLeave={() => setDragOver(false)}
            onDrop={onDrop}
            onClick={openPicker}
            className={`border-2 border-dashed rounded-lg p-4 text-center cursor-pointer transition-colors ${
              dragOver ? 'border-blue-400 bg-blue-50' : 'border-gray-300 hover:border-gray-400'
            }`}
          >
            <p className="text-sm text-gray-500">
              {uploading ? 'Uploading...' : 'Drop file or click to upload'}
            </p>
            <p className="text-xs text-gray-400 mt-1">PDF, DOCX, TXT, images</p>
          </div>
        </div>

        {/* Document list */}
        <div className="flex-1 overflow-auto">
          {docs.length === 0 && (
            <p className="p-4 text-sm text-gray-400">No documents yet.</p>
          )}
          {docs.map(doc => (
            <div
              key={doc.user_doc_id}
              onClick={() => selectDoc(doc)}
              className={`group p-3 border-b cursor-pointer hover:bg-gray-50 ${
                selected?.user_doc_id === doc.user_doc_id ? 'bg-blue-50' : ''
              }`}
            >
              <div className="flex items-start justify-between gap-1">
                <p className="text-sm font-medium truncate flex-1">{doc.filename}</p>
                <button
                  onClick={e => deleteDoc(doc.user_doc_id, e)}
                  className="opacity-0 group-hover:opacity-100 text-gray-400 hover:text-red-500 text-xs"
                >✕</button>
              </div>
              <div className="flex items-center gap-2 mt-1">
                <span className={`px-1.5 py-0.5 rounded text-xs ${STATUS_BADGES[doc.parse_status]}`}>
                  {doc.parse_status}
                </span>
                <span className="text-xs text-gray-400 capitalize">{doc.doc_type}</span>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* Detail panel */}
      <div className="flex-1 p-6 overflow-auto">
        {selected ? (
          <>
            <h2 className="font-semibold mb-1">{selected.filename}</h2>
            <p className="text-xs text-gray-500 mb-4">
              {selected.parse_status === 'ok' ? `${selectedText.length} characters extracted` : selected.parse_status}
            </p>
            {selectedText ? (
              <pre className="text-xs text-gray-700 whitespace-pre-wrap bg-gray-50 p-4 rounded border max-h-96 overflow-auto">
                {selectedText.slice(0, 3000)}
                {selectedText.length > 3000 && '\n\n[...truncated for preview...]'}
              </pre>
            ) : (
              <p className="text-gray-400 text-sm">
                {selected.parse_status === 'pending' ? 'Parsing...' : 'No text extracted.'}
              </p>
            )}
          </>
        ) : (
          <div className="flex items-center justify-center h-full text-gray-400 text-sm">
            Select a document to preview
          </div>
        )}
      </div>
    </div>
  )
}
```

## Verify Before Moving On

- [ ] Drag-and-drop a PDF file onto the upload zone — it appears in the list with status 'pending'
- [ ] After a few seconds (sidecar parses), status changes to 'ok'
- [ ] Clicking the document shows a text preview in the detail panel
- [ ] Delete button removes the document from list and filesystem
- [ ] File picker opens when clicking the upload zone
- [ ] Uploading a non-PDF (TXT) also works
- [ ] If sidecar is unavailable, status stays 'pending' — no crash

## Next Step
→ `25-settings-screen.md`
