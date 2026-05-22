# Step 11 — Retriever: RRF + Authority Reranking + Address Routing

## Goal
Complete the 4-stage retrieval pipeline by adding Reciprocal Rank Fusion, authority-level reranking, and address-query routing. This is the core of the RAG system.

## Prerequisites
- Step 10 complete (`retrieve_vector` and `retrieve_fts` work)

## Instructions

### 1. Extend `nyc-tenant-data/pipeline/retriever.py` — add stages 2–4

Append these functions to the existing `retriever.py`:

```python
import re

ADDRESS_RE = re.compile(
    r"\b\d{1,5}\s+[A-Za-z][A-Za-z\s\-\.]+(?:street|st|avenue|ave|road|rd|"
    r"boulevard|blvd|place|pl|lane|ln|drive|dr|court|ct|terrace|ter)\b",
    re.IGNORECASE,
)

AUTHORITY_MULTIPLIER = {
    1: 1.25,  # primary_law: 25% boost (statute text)
    2: 1.15,  # regulation: 15% boost (NYC Admin Code, RSC)
    3: 1.00,  # agency_guidance: baseline (HCR fact sheets, AG guide)
    4: 0.90,  # explanatory: 10% penalty (overviews, summaries)
    5: 0.70,  # dataset: 30% penalty (HPD data)
}

RRF_K = 60  # standard constant; higher k = less sensitive to top-1 dominance


def rrf_merge(
    vector_results: list[ScoredChunk],
    fts_results: list[ScoredChunk],
    k: int = RRF_K,
) -> dict[int, float]:
    """Reciprocal Rank Fusion. Returns {chunk_id: rrf_score}."""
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
    """Apply authority-level multipliers and sort."""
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
    """
    Full 4-stage retrieval pipeline.
    Returns up to top_k ScoredChunk objects, sorted by final_score descending.
    """
    query_type = route_query(query)

    # Dataset chunks are suppressed unless the query is address-related
    suppress_dataset = query_type == "legal"

    # Stage 1: Dual retrieval
    vector_results = retrieve_vector(query, top_k=top_k * 2)
    fts_results = retrieve_fts(query, top_k=top_k * 2)

    # Filter dataset chunks if not an address query
    if suppress_dataset:
        vector_results = [c for c in vector_results if c.authority_rank != 5]
        fts_results = [c for c in fts_results if c.authority_rank != 5]

    # Apply optional topic filter
    if topic_filter:
        vector_results = [c for c in vector_results if c.topic == topic_filter]
        fts_results = [c for c in fts_results if c.topic == topic_filter]

    # Build lookup map from all candidates
    chunk_map: dict[int, ScoredChunk] = {}
    for c in vector_results + fts_results:
        chunk_map[c.chunk_id] = c

    # Stage 2: RRF merge
    rrf_scores = rrf_merge(vector_results, fts_results)

    # Stage 3: Authority rerank
    reranked = authority_rerank(rrf_scores, chunk_map)

    return reranked[:top_k]


def lookup_building(address: str) -> dict:
    """
    For address-routed queries: run HPD SQL lookups.
    Returns {violations, complaints, registrations}.
    """
    # Parse address: extract number and street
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
```

### 2. Test the full pipeline

```python
# test_retriever_full.py
from retriever import retrieve, route_query, lookup_building

GOLDEN_QUERIES = [
    ("security deposit return deadline", "legal"),
    ("My building has no heat in January", "legal"),
    ("My landlord changed my locks while I was at work", "legal"),
    ("Can my rent-stabilized landlord raise my rent above the RGB order?", "legal"),
    ("What violations does 123 Main Street Brooklyn have?", "address"),
    ("roommate subletting rent stabilized apartment", "legal"),
    ("eviction nonpayment petition received", "legal"),
]

for query, expected_route in GOLDEN_QUERIES:
    route = route_query(query)
    print(f"\n{'='*60}")
    print(f"QUERY: {query}")
    print(f"ROUTE: {route} (expected: {expected_route})")

    if route == "address":
        result = lookup_building(query)
        print(f"VIOLATIONS: {len(result['violations'])} found")
    else:
        chunks = retrieve(query, top_k=5)
        print(f"TOP RESULTS:")
        for i, c in enumerate(chunks[:3]):
            print(f"  [{i+1}] score={c.final_score:.4f} rank={c.authority_rank} | {c.source_id}")
            print(f"       {c.heading_path} | {c.chunk_text[:80]}...")
```

```bash
python test_retriever_full.py
```

## Verify Before Moving On

- [ ] All 7 test queries complete without errors
- [ ] Address query ("123 Main Street") routes to "address", not "legal"
- [ ] For the lockout query: top result has `authority_rank` 1 or 2 (statute/regulation), NOT 4 (explanatory)
- [ ] For "security deposit return deadline": source_id includes security deposit material
- [ ] For the heat query: chunks mentioning "68" or "October" appear in top 5
- [ ] `lookup_building` doesn't crash when no results found (empty address)
- [ ] Test with a garbage query ("asdfjkl"): `retrieve` still returns some results without crashing
- [ ] Authority multipliers are working: run `retrieve("eviction")` and verify that `authority_rank=1` chunks score higher than equivalent `authority_rank=4` chunks

## Next Step
→ `12-prompt-builder-and-test-cli.md`
