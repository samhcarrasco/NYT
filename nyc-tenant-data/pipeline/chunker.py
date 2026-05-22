import hashlib
import sqlite3
from pathlib import Path
from dataclasses import dataclass
from parser_pdf import ParseResult, Section

DB_PATH = Path(__file__).parent.parent / "processed" / "tenant_rights.db"

WINDOW_CHARS = 900
OVERLAP_CHARS = 150
MAX_SECTION_CHARS = 1200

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
    if len(text) <= window:
        return [text]

    chunks = []
    pos = 0
    while pos < len(text):
        end = min(pos + window, len(text))
        if end < len(text):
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
    chunks = []
    idx = 0

    for section in result.sections:
        text = section.text.strip()
        if not text or len(text) < 50:
            continue

        sub_texts = _slide(text) if len(text) > MAX_SECTION_CHARS else [text]

        for sub in sub_texts:
            sub = sub.strip()
            if not sub:
                continue
            chunks.append(Chunk(
                source_id=result.source_id,
                chunk_index=idx,
                chunk_text=sub,
                heading_path=section.heading or "",
                law_citation=section.law_citation,
                page_number=section.page_number,
                char_count=len(sub),
                token_estimate=len(sub) // 4,
                content_hash=_content_hash(sub),
            ))
            idx += 1

    return chunks


def insert_chunks(chunks: list[Chunk], source_meta: dict, section_id: int | None = None):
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
            pass
    conn.commit()
    conn.close()
    return inserted
