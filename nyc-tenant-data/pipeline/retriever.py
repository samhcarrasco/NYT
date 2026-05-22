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
    query = re.sub(r"[^a-zA-Z0-9\s]", ' ', query)
    tokens = [t for t in query.split() if len(t) > 2]
    if not tokens:
        return '""'
    return " OR ".join(tokens)


def retrieve_vector(query: str, top_k: int = 40) -> list[ScoredChunk]:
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
            vector_score=1.0 - r["cos_dist"],
        )
        for r in rows
    ]


def retrieve_fts(query: str, top_k: int = 40) -> list[ScoredChunk]:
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


ADDRESS_RE = re.compile(
    r"\b\d{1,5}\s+[A-Za-z][A-Za-z\s\-\.]+(?:street|st|avenue|ave|road|rd|"
    r"boulevard|blvd|place|pl|lane|ln|drive|dr|court|ct|terrace|ter)\b",
    re.IGNORECASE,
)

AUTHORITY_MULTIPLIER = {
    1: 1.25,  # primary_law
    2: 1.15,  # regulation
    3: 1.00,  # agency_guidance
    4: 0.90,  # explanatory
    5: 0.70,  # dataset
}

RRF_K = 60


def rrf_merge(
    vector_results: list[ScoredChunk],
    fts_results: list[ScoredChunk],
    k: int = RRF_K,
) -> dict[int, float]:
    scores: dict[int, float] = {}
    for rank, chunk in enumerate(vector_results):
        scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1.0 / (k + rank + 1)
    for rank, chunk in enumerate(fts_results):
        scores[chunk.chunk_id] = scores.get(chunk.chunk_id, 0.0) + 1.0 / (k + rank + 1)
    return scores


def authority_rerank(
    rrf_scores: dict[int, float],
    chunk_map: dict[int, ScoredChunk],
) -> list[ScoredChunk]:
    reranked = []
    for chunk_id, rrf in rrf_scores.items():
        chunk = chunk_map[chunk_id]
        multiplier = AUTHORITY_MULTIPLIER.get(chunk.authority_rank, 1.0)
        chunk.rrf_score = rrf
        chunk.final_score = rrf * multiplier
        reranked.append(chunk)
    reranked.sort(key=lambda c: c.final_score, reverse=True)
    return reranked


def route_query(query: str) -> str:
    """Returns 'address' | 'legal' | 'mixed'."""
    has_address = bool(ADDRESS_RE.search(query))
    legal_keywords = [
        "rights", "lease", "landlord", "eviction", "security deposit",
        "heat", "repair", "stabilized", "rent", "lockout", "deposit",
        "notice", "discrimination", "harassment",
    ]
    has_legal = any(kw in query.lower() for kw in legal_keywords)
    if has_address and has_legal:
        return "mixed"
    if has_address:
        return "address"
    return "legal"


def retrieve(
    query: str,
    top_k: int = 20,
    topic_filter: Optional[str] = None,
) -> list[ScoredChunk]:
    """Full 4-stage pipeline: dual retrieval → RRF → authority rerank."""
    query_type = route_query(query)
    suppress_dataset = query_type == "legal"

    vector_results = retrieve_vector(query, top_k=top_k * 2)
    fts_results = retrieve_fts(query, top_k=top_k * 2)

    if suppress_dataset:
        vector_results = [c for c in vector_results if c.authority_rank != 5]
        fts_results = [c for c in fts_results if c.authority_rank != 5]

    if topic_filter:
        vector_results = [c for c in vector_results if c.topic == topic_filter]
        fts_results = [c for c in fts_results if c.topic == topic_filter]

    chunk_map: dict[int, ScoredChunk] = {}
    for c in vector_results + fts_results:
        chunk_map[c.chunk_id] = c

    rrf_scores = rrf_merge(vector_results, fts_results)
    reranked = authority_rerank(rrf_scores, chunk_map)
    return reranked[:top_k]


def lookup_building(address: str) -> dict:
    """HPD SQL lookups for address-routed queries."""
    match = ADDRESS_RE.search(address)
    if not match:
        return {"violations": [], "complaints": [], "registrations": []}

    parts = match.group(0).split()
    number = parts[0].upper()
    street = " ".join(parts[1:]).upper()

    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    violations = conn.execute("""
        SELECT class, novdescription, currentstatus, inspectiondate, rentimpairing, apartment
        FROM hpd_violations
        WHERE housenumber = ? AND streetname LIKE ?
        ORDER BY inspectiondate DESC
        LIMIT 50
    """, [number, street + "%"]).fetchall()

    complaints = conn.execute("""
        SELECT major_category, minor_category, status_description, received_date
        FROM hpd_complaints
        WHERE housenumber = ? AND streetname LIKE ?
        ORDER BY received_date DESC
        LIMIT 20
    """, [number, street + "%"]).fetchall()

    registrations = conn.execute("""
        SELECT registrationid, lastregistrationdate, registrationenddate
        FROM hpd_registrations
        WHERE housenumber = ? AND streetname LIKE ?
        LIMIT 5
    """, [number, street + "%"]).fetchall()

    conn.close()
    return {
        "violations": [dict(r) for r in violations],
        "complaints": [dict(r) for r in complaints],
        "registrations": [dict(r) for r in registrations],
    }
