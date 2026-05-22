# Step 05 — Chunk PDF Documents

## Goal
Write the sliding-window chunker for PDF ParseResult objects and insert chunks into the `chunks` table with correct metadata.

## Prerequisites
- Step 04 complete (parse_pdf works and produces ParseResult objects)
- Step 03 complete (sources table populated, authority_rank available per source)

## Instructions

### 1. Create `nyc-tenant-data/pipeline/chunker.py`

```python
import hashlib
import sqlite3
from pathlib import Path
from dataclasses import dataclass
from parser_pdf import ParseResult, Section

DB_PATH = Path(__file__).parent.parent / "processed" / "tenant_rights.db"

WINDOW_CHARS = 900
OVERLAP_CHARS = 150
MAX_SECTION_CHARS = 1200  # sections larger than this get slid

@dataclass
class Chunk:
    source_id: str
    chunk_index: int
    chunk_text: str
    heading_path: str
    law_citation: str | None
    page_number: int | None
    char_count: int
    token_estimate: int
    content_hash: str


def _content_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _slide(text: str, window: int = WINDOW_CHARS, overlap: int = OVERLAP_CHARS) -> list[str]:
    """Sliding window over text. Tries to split on sentence boundaries."""
    if len(text) <= window:
        return [text]

    chunks = []
    pos = 0
    while pos < len(text):
        end = min(pos + window, len(text))
        if end < len(text):
            # Try to trim to sentence boundary
            boundary = text.rfind(". ", pos + overlap, end)
            if boundary > pos + overlap:
                end = boundary + 1
        segment = text[pos:end].strip()
        if segment:
            chunks.append(segment)
        if end >= len(text):
            break
        pos = end - overlap
    return chunks


def chunk_parse_result(result: ParseResult, source_meta: dict) -> list[Chunk]:
    """
    Convert a ParseResult into a flat list of Chunk objects.
    source_meta must contain: authority_level, authority_rank, jurisdiction, topic.
    """
    chunks = []
    idx = 0

    for section in result.sections:
        text = section.text.strip()
        if not text or len(text) < 50:
            continue

        if len(text) > MAX_SECTION_CHARS:
            sub_texts = _slide(text)
        else:
            sub_texts = [text]

        for sub in sub_texts:
            sub = sub.strip()
            if not sub:
                continue
            chunk = Chunk(
                source_id=result.source_id,
                chunk_index=idx,
                chunk_text=sub,
                heading_path=section.heading or "",
                law_citation=section.law_citation,
                page_number=section.page_number,
                char_count=len(sub),
                token_estimate=len(sub) // 4,
                content_hash=_content_hash(sub),
            )
            chunks.append(chunk)
            idx += 1

    return chunks


def insert_chunks(chunks: list[Chunk], source_meta: dict, section_id: int | None = None):
    """Insert chunks into the chunks table. Returns count inserted."""
    conn = sqlite3.connect(DB_PATH)
    inserted = 0
    for chunk in chunks:
        try:
            conn.execute("""
                INSERT OR IGNORE INTO chunks
                    (source_id, section_id, chunk_index, chunk_text,
                     char_count, token_estimate, heading_path, law_citation,
                     authority_level, authority_rank, jurisdiction, topic, content_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                chunk.source_id,
                section_id,
                chunk.chunk_index,
                chunk.chunk_text,
                chunk.char_count,
                chunk.token_estimate,
                chunk.heading_path,
                chunk.law_citation,
                source_meta["authority_level"],
                source_meta["authority_rank"],
                source_meta["jurisdiction"],
                source_meta["topic"],
                chunk.content_hash,
            ))
            inserted += 1
        except sqlite3.IntegrityError:
            pass  # duplicate chunk_index for source_id, skip
    conn.commit()
    conn.close()
    return inserted
```

### 2. Create `nyc-tenant-data/pipeline/run_chunk_pdfs.py`

```python
import sqlite3
from pathlib import Path
from detect import detect_file_type
from parser_pdf import parse_pdf
from chunker import chunk_parse_result, insert_chunks

RAW_DIR = Path(__file__).parent.parent / "raw"
DB_PATH = Path(__file__).parent.parent / "processed" / "tenant_rights.db"

def get_source_meta(source_id: str) -> dict | None:
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("""
        SELECT authority_level, authority_rank, jurisdiction, topic
        FROM sources WHERE source_id = ?
    """, [source_id]).fetchone()
    conn.close()
    if not row:
        return None
    return {
        "authority_level": row[0],
        "authority_rank": row[1],
        "jurisdiction": row[2],
        "topic": row[3],
    }

def run():
    all_files = (
        list((RAW_DIR / "pdf").iterdir()) +
        list((RAW_DIR / "html").iterdir())
    )

    total_chunks = 0
    total_sources = 0

    for f in sorted(all_files):
        if f.suffix == ".yml" or not f.is_file():
            continue
        if detect_file_type(f) != "pdf":
            continue

        source_id = f.stem
        meta = get_source_meta(source_id)
        if not meta:
            print(f"  SKIP {source_id} (not in sources table)")
            continue

        try:
            result = parse_pdf(source_id, f)
            chunks = chunk_parse_result(result, meta)
            n = insert_chunks(chunks, meta)
            total_chunks += n
            total_sources += 1
            print(f"  OK  {source_id}: {len(chunks)} chunks ({n} inserted)")
        except Exception as e:
            print(f"  ERR {source_id}: {e}")

    print(f"\nTotal: {total_sources} sources, {total_chunks} chunks inserted")

    # Final DB count
    conn = sqlite3.connect(DB_PATH)
    db_count = conn.execute("SELECT count(*) FROM chunks").fetchone()[0]
    conn.close()
    print(f"DB chunks total: {db_count}")

if __name__ == "__main__":
    run()
```

### 3. Run it

```bash
cd nyc-tenant-data/pipeline
python run_chunk_pdfs.py
```

### 4. Spot-check chunks

```bash
sqlite3 ../processed/tenant_rights.db "
SELECT source_id, count(*) as n, min(char_count), max(char_count), avg(char_count)
FROM chunks
GROUP BY source_id
ORDER BY n DESC
LIMIT 15
"
```

Also spot-check a random chunk:
```bash
sqlite3 ../processed/tenant_rights.db "SELECT chunk_text FROM chunks WHERE source_id='hcr_rent_stabilization_code' LIMIT 3"
```

## Verify Before Moving On

- [ ] Script completes without errors
- [ ] Total chunks in DB is between 400–700 (PDF corpus only at this stage)
- [ ] `char_count` values are mostly between 200–1000 (not tiny 10-char fragments or huge 5000-char blobs)
- [ ] `heading_path` column is not empty for most chunks
- [ ] `authority_level` and `authority_rank` are correctly set (not NULL)
- [ ] Spot-checking 3 random chunks from different sources shows readable legal text
- [ ] No chunks with `chunk_text` that is pure binary garbage or just whitespace

## Next Step
→ `06-parse-html-documents.md`
