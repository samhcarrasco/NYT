# Step 10 — Retriever: Vector Search + FTS5

## Goal
Implement the first two retrieval stages: vector similarity search and BM25 keyword search via FTS5. Test each independently before combining them.

## Prerequisites
- Step 09 complete (chunk_embeddings populated, sqlite-vec loads)

## Instructions

### 1. Create `nyc-tenant-data/pipeline/retriever.py` (initial version)

```python
import re
import sqlite3
import numpy as np
from pathlib import Path
from dataclasses import dataclass
from typing import Optional

from embedder import embed, DLL_PATH, DB_PATH


@dataclass
class ScoredChunk:
    chunk_id: int
    source_id: str
    chunk_text: str
    heading_path: str
    law_citation: Optional[str]
    authority_level: str
    authority_rank: int
    jurisdiction: str
    topic: str
    token_estimate: int
    vector_score: float = 0.0
    fts_score: float = 0.0
    rrf_score: float = 0.0
    final_score: float = 0.0


def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    if DLL_PATH.exists():
        conn.enable_load_extension(True)
        conn.load_extension(str(DLL_PATH.resolve()))
    return conn


def _fts5_escape(query: str) -> str:
    """Escape query for FTS5 MATCH syntax."""
    # Remove FTS5 special characters that cause parse errors
    query = re.sub(r'["\*\(\)\[\]\{\}\+\-\^~]', ' ', query)
    tokens = [t for t in query.split() if len(t) > 2]
    if not tokens:
        return '""'
    return " OR ".join(tokens)


def retrieve_vector(query: str, top_k: int = 40) -> list[ScoredChunk]:
    """Stage 1a: cosine similarity vector search."""
    vec = embed([query])[0]
    conn = _get_conn()

    rows = conn.execute("""
        SELECT c.chunk_id, c.source_id, c.chunk_text, c.heading_path,
               c.law_citation, c.authority_level, c.authority_rank,
               c.jurisdiction, c.topic, c.token_estimate,
               vec_distance_cosine(e.embedding, ?) AS cos_dist
        FROM chunk_embeddings e
        JOIN chunks c ON c.chunk_id = e.chunk_id
        ORDER BY cos_dist ASC
        LIMIT ?
    """, [vec.tobytes(), top_k]).fetchall()

    conn.close()
    return [
        ScoredChunk(
            chunk_id=r["chunk_id"],
            source_id=r["source_id"],
            chunk_text=r["chunk_text"],
            heading_path=r["heading_path"] or "",
            law_citation=r["law_citation"],
            authority_level=r["authority_level"],
            authority_rank=r["authority_rank"],
            jurisdiction=r["jurisdiction"],
            topic=r["topic"],
            token_estimate=r["token_estimate"],
            vector_score=1.0 - r["cos_dist"],  # convert distance to similarity
        )
        for r in rows
    ]


def retrieve_fts(query: str, top_k: int = 40) -> list[ScoredChunk]:
    """Stage 1b: BM25 keyword search via FTS5."""
    escaped = _fts5_escape(query)
    conn = _get_conn()

    try:
        rows = conn.execute("""
            SELECT c.chunk_id, c.source_id, c.chunk_text, c.heading_path,
                   c.law_citation, c.authority_level, c.authority_rank,
                   c.jurisdiction, c.topic, c.token_estimate,
                   -fts.rank AS bm25_score
            FROM chunks_fts fts
            JOIN chunks c ON c.chunk_id = fts.rowid
            WHERE chunks_fts MATCH ?
            ORDER BY fts.rank
            LIMIT ?
        """, [escaped, top_k]).fetchall()
    except Exception as e:
        print(f"FTS error (query='{escaped}'): {e}")
        conn.close()
        return []

    conn.close()
    return [
        ScoredChunk(
            chunk_id=r["chunk_id"],
            source_id=r["source_id"],
            chunk_text=r["chunk_text"],
            heading_path=r["heading_path"] or "",
            law_citation=r["law_citation"],
            authority_level=r["authority_level"],
            authority_rank=r["authority_rank"],
            jurisdiction=r["jurisdiction"],
            topic=r["topic"],
            token_estimate=r["token_estimate"],
            fts_score=r["bm25_score"],
        )
        for r in rows
    ]
```

### 2. Test both retrievers independently

```python
# test_retrieval_stages.py
from retriever import retrieve_vector, retrieve_fts

TEST_QUERIES = [
    "security deposit return deadline",
    "heat season temperature requirements",
    "rent stabilized lease renewal refusal",
    "individual apartment improvement rent increase",
]

for q in TEST_QUERIES:
    print(f"\n=== QUERY: {q} ===")

    print("--- VECTOR TOP 3 ---")
    vec_results = retrieve_vector(q, top_k=5)
    for r in vec_results[:3]:
        print(f"  score={r.vector_score:.4f} | {r.source_id} | {r.heading_path}")
        print(f"    {r.chunk_text[:100]}...")

    print("--- FTS TOP 3 ---")
    fts_results = retrieve_fts(q, top_k=5)
    for r in fts_results[:3]:
        print(f"  score={r.fts_score:.4f} | {r.source_id} | {r.heading_path}")
        print(f"    {r.chunk_text[:100]}...")
```

```bash
python test_retrieval_stages.py
```

## Verify Before Moving On

- [ ] `retrieve_vector()` returns results for all 4 test queries
- [ ] `retrieve_fts()` returns results for all 4 test queries (may return fewer if terms don't match)
- [ ] For "security deposit return deadline": top vector result is from a security-deposit-related source
- [ ] For "heat season temperature requirements": top result mentions temperature numbers (68°F, 55°F)
- [ ] FTS results for "rent stabilized" contain the words "rent" and "stabilized" in chunk_text
- [ ] No Python exceptions during any query
- [ ] `_fts5_escape` handles weird inputs without crashing: test with `"what's my rights???"` and `"section 8"` (contains number)

## Next Step
→ `11-retriever-full-pipeline.md`
