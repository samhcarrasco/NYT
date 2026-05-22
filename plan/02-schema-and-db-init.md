# Step 02 — SQLite Schema and DB Init

## Goal
Write the full SQLite schema and a script to create the database with all tables.

## Prerequisites
- Step 01 complete (pipeline/ directory exists)

## Instructions

### 1. Create `nyc-tenant-data/pipeline/schema.sql`

Copy the full DDL below exactly. The `chunk_embeddings` table using `vec0` will be created separately in step 09 after sqlite-vec is installed — leave a comment placeholder here.

```sql
-- Schema version tracking
CREATE TABLE IF NOT EXISTS schema_version (
    version    INTEGER NOT NULL,
    applied_at TEXT    NOT NULL
);

-- Sources: mirrors sources.yml, populated at ingest time
CREATE TABLE IF NOT EXISTS sources (
    source_id       TEXT    PRIMARY KEY,
    source_type     TEXT    NOT NULL,
    jurisdiction    TEXT    NOT NULL,
    topic           TEXT    NOT NULL,
    authority_level TEXT    NOT NULL,
    authority_rank  INTEGER NOT NULL,
    url             TEXT    NOT NULL,
    title           TEXT,
    downloaded_at   TEXT,
    sha256          TEXT,
    bytes           INTEGER,
    parse_status    TEXT    DEFAULT 'pending',
    parse_error     TEXT,
    parsed_at       TEXT,
    is_manual       INTEGER DEFAULT 0
);

-- Raw documents: one row per file on disk
CREATE TABLE IF NOT EXISTS raw_documents (
    doc_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id     TEXT    NOT NULL REFERENCES sources(source_id),
    raw_path      TEXT    NOT NULL,
    detected_type TEXT    NOT NULL,
    byte_size     INTEGER NOT NULL,
    sha256        TEXT    NOT NULL,
    ingest_at     TEXT    NOT NULL
);

-- Parsed sections: logical divisions within a document
CREATE TABLE IF NOT EXISTS parsed_sections (
    section_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id    TEXT    NOT NULL REFERENCES sources(source_id),
    doc_id       INTEGER NOT NULL REFERENCES raw_documents(doc_id),
    seq          INTEGER NOT NULL,
    section_type TEXT    NOT NULL,
    heading      TEXT,
    law_citation TEXT,
    page_number  INTEGER,
    char_count   INTEGER NOT NULL,
    raw_text     TEXT    NOT NULL,
    UNIQUE(source_id, seq)
);
CREATE INDEX IF NOT EXISTS idx_sections_source ON parsed_sections(source_id);

-- Chunks: the retrieval unit
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id       TEXT    NOT NULL REFERENCES sources(source_id),
    section_id      INTEGER REFERENCES parsed_sections(section_id),
    chunk_index     INTEGER NOT NULL,
    chunk_text      TEXT    NOT NULL,
    char_count      INTEGER NOT NULL,
    token_estimate  INTEGER NOT NULL,
    heading_path    TEXT,
    law_citation    TEXT,
    authority_level TEXT    NOT NULL,
    authority_rank  INTEGER NOT NULL,
    jurisdiction    TEXT    NOT NULL,
    topic           TEXT    NOT NULL,
    content_hash    TEXT    NOT NULL,
    embedded_at     TEXT,
    UNIQUE(source_id, chunk_index)
);
CREATE INDEX IF NOT EXISTS idx_chunks_source    ON chunks(source_id);
CREATE INDEX IF NOT EXISTS idx_chunks_authority ON chunks(authority_rank);
CREATE INDEX IF NOT EXISTS idx_chunks_topic     ON chunks(topic);

-- FTS5: BM25 keyword search
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
    chunk_text,
    heading_path,
    law_citation,
    topic,
    content=chunks,
    content_rowid=chunk_id,
    tokenize='unicode61 remove_diacritics 1'
);

CREATE TRIGGER IF NOT EXISTS chunks_fts_insert AFTER INSERT ON chunks BEGIN
    INSERT INTO chunks_fts(rowid, chunk_text, heading_path, law_citation, topic)
    VALUES (new.chunk_id, new.chunk_text, new.heading_path, new.law_citation, new.topic);
END;

CREATE TRIGGER IF NOT EXISTS chunks_fts_delete AFTER DELETE ON chunks BEGIN
    INSERT INTO chunks_fts(chunks_fts, rowid, chunk_text, heading_path, law_citation, topic)
    VALUES ('delete', old.chunk_id, old.chunk_text, old.heading_path, old.law_citation, old.topic);
END;

-- chunk_embeddings created separately in step 09 after sqlite-vec install
-- CREATE VIRTUAL TABLE chunk_embeddings USING vec0(chunk_id INTEGER PRIMARY KEY, embedding FLOAT[384]);

-- HPD lookup tables (populated from CSVs, not embedded)
CREATE TABLE IF NOT EXISTS hpd_violations (
    violationid    TEXT PRIMARY KEY,
    bbl            TEXT,
    housenumber    TEXT,
    streetname     TEXT,
    zip            TEXT,
    apartment      TEXT,
    class          TEXT,
    inspectiondate TEXT,
    novdescription TEXT,
    currentstatus  TEXT,
    rentimpairing  TEXT
);
CREATE INDEX IF NOT EXISTS idx_violations_bbl     ON hpd_violations(bbl);
CREATE INDEX IF NOT EXISTS idx_violations_address ON hpd_violations(housenumber, streetname);

CREATE TABLE IF NOT EXISTS hpd_complaints (
    complaint_id       TEXT PRIMARY KEY,
    bbl                TEXT,
    housenumber        TEXT,
    streetname         TEXT,
    post_code          TEXT,
    major_category     TEXT,
    minor_category     TEXT,
    status_description TEXT,
    received_date      TEXT
);
CREATE INDEX IF NOT EXISTS idx_complaints_address ON hpd_complaints(housenumber, streetname);

CREATE TABLE IF NOT EXISTS hpd_registrations (
    registrationid       TEXT PRIMARY KEY,
    bbl                  TEXT,
    housenumber          TEXT,
    streetname           TEXT,
    zip                  TEXT,
    lastregistrationdate TEXT,
    registrationenddate  TEXT
);
CREATE INDEX IF NOT EXISTS idx_registrations_bbl ON hpd_registrations(bbl);

-- Citations: which chunks appeared in which conversation turn
CREATE TABLE IF NOT EXISTS citations (
    citation_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT    NOT NULL,
    turn_index      INTEGER NOT NULL,
    chunk_id        INTEGER NOT NULL REFERENCES chunks(chunk_id),
    relevance_score REAL,
    citation_label  TEXT,
    shown_in_ui     INTEGER DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_citations_conv ON citations(conversation_id, turn_index);

-- User-uploaded documents
CREATE TABLE IF NOT EXISTS user_documents (
    user_doc_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    filename     TEXT    NOT NULL,
    file_path    TEXT    NOT NULL,
    mime_type    TEXT    NOT NULL,
    byte_size    INTEGER NOT NULL,
    sha256       TEXT    NOT NULL,
    uploaded_at  TEXT    NOT NULL,
    parsed_text  TEXT,
    parse_status TEXT    DEFAULT 'pending',
    doc_type     TEXT,
    notes        TEXT
);

-- Conversations
CREATE TABLE IF NOT EXISTS conversations (
    conversation_id TEXT PRIMARY KEY,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL,
    title           TEXT,
    user_doc_ids    TEXT,
    archived        INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS conversation_turns (
    turn_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id   TEXT    NOT NULL REFERENCES conversations(conversation_id),
    turn_index        INTEGER NOT NULL,
    role              TEXT    NOT NULL,
    content           TEXT    NOT NULL,
    prompt_tokens     INTEGER,
    completion_tokens INTEGER,
    retrieval_ms      INTEGER,
    llm_ms            INTEGER,
    created_at        TEXT    NOT NULL,
    UNIQUE(conversation_id, turn_index)
);
CREATE INDEX IF NOT EXISTS idx_turns_conv ON conversation_turns(conversation_id, turn_index);
```

### 2. Create `nyc-tenant-data/pipeline/create_db.py`

```python
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "processed" / "tenant_rights.db"
SCHEMA_PATH = Path(__file__).parent / "schema.sql"

def create_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA_PATH.read_text())
    conn.execute("INSERT OR IGNORE INTO schema_version VALUES (1, datetime('now'))")
    conn.commit()
    conn.close()
    print(f"DB created at {DB_PATH}")

    # Verify
    conn = sqlite3.connect(DB_PATH)
    tables = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    print("Tables:", [t[0] for t in tables])
    conn.close()

if __name__ == "__main__":
    create_db()
```

### 3. Create `processed/` directory and run

```bash
cd nyc-tenant-data/pipeline
python create_db.py
```

## Verify Before Moving On

- [ ] `processed/tenant_rights.db` exists
- [ ] Script prints the table list without errors
- [ ] Table list includes: `chunks`, `chunks_fts`, `citations`, `conversations`, `conversation_turns`, `hpd_complaints`, `hpd_registrations`, `hpd_violations`, `parsed_sections`, `raw_documents`, `schema_version`, `sources`, `user_documents`
- [ ] Run: `sqlite3 processed/tenant_rights.db ".schema sources"` — confirm all columns present

## Next Step
→ `03-populate-sources-table.md`
