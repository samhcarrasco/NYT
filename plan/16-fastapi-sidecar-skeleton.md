# Step 16 — FastAPI Sidecar Skeleton

## Goal
Create the Python FastAPI sidecar with `/health`, `/query` (stub), and `/building-lookup` (real) endpoints. Test with curl before wiring it to Electron.

## Prerequisites
- Step 12 complete (retriever and prompt_builder working in Python)
- Step 15 complete (Electron app renders)

## Instructions

### 1. Install sidecar dependencies

```bash
pip install fastapi uvicorn[standard] httpx
```

### 2. Create `nyc-tenant-data/sidecar/main.py`

```python
import sys
import random
import sqlite3
import asyncio
from pathlib import Path
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

# Add pipeline to path so we can import retriever, prompt_builder, etc.
PIPELINE_DIR = Path(__file__).parent.parent / "pipeline"
sys.path.insert(0, str(PIPELINE_DIR))

from retriever import retrieve, route_query, lookup_building
from prompt_builder import assemble_prompt
from guardrails import check_refusal, check_escalation
from embedder import load_model

DB_PATH = Path(__file__).parent.parent / "processed" / "tenant_rights.db"


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Load expensive resources at startup."""
    print("Loading embedding model...", flush=True)
    load_model()
    print("Sidecar ready.", flush=True)
    yield


app = FastAPI(lifespan=lifespan)


# ── Health ────────────────────────────────────────────────────

@app.get("/health")
def health():
    conn = sqlite3.connect(DB_PATH)
    chunks_total = conn.execute("SELECT count(*) FROM chunks").fetchone()[0]
    embedded = conn.execute("SELECT count(*) FROM chunks WHERE embedded_at IS NOT NULL").fetchone()[0]
    conn.close()
    return {"status": "ok", "chunks_total": chunks_total, "embedded": embedded}


# ── Query ─────────────────────────────────────────────────────

class QueryRequest(BaseModel):
    query: str
    conversation_id: str
    turn_index: int = 0
    conversation_history: list[dict] = []
    user_doc_ids: list[int] = []
    stream: bool = False


@app.post("/query")
async def query_endpoint(req: QueryRequest):
    # Guardrails
    refusal = check_refusal(req.query)
    if refusal.action == "refuse":
        return {"response": refusal.message, "citations": [], "escalation": None, "confidence": 0.0}

    escalation = check_escalation(req.query)

    # Retrieve
    chunks = retrieve(req.query, top_k=20)
    confidence = chunks[0].final_score if chunks else 0.0

    # Get source URLs
    conn = sqlite3.connect(DB_PATH)
    source_ids = list({c.source_id for c in chunks})
    placeholders = ",".join("?" * len(source_ids))
    urls = {r[0]: r[1] for r in conn.execute(
        f"SELECT source_id, url FROM sources WHERE source_id IN ({placeholders})",
        source_ids
    ).fetchall()} if source_ids else {}
    conn.close()

    prompt, citations = assemble_prompt(
        query=req.query,
        chunks=chunks[:10],
        history=req.conversation_history,
        escalation_message=escalation.message if escalation.action == "escalate" else None,
        source_urls=urls,
    )

    # For now: return the prompt itself as the "response" (copy mode)
    # Step 18 will add real LLM integration
    response_text = (
        f"[COPY MODE — paste this prompt into your LLM]\n\n{prompt[:500]}..."
        if len(prompt) > 500 else prompt
    )

    return {
        "response": response_text,
        "citations": [
            {
                "label": c.label,
                "chunk_id": c.chunk_id,
                "source_id": c.source_id,
                "heading_path": c.heading_path,
                "law_citation": c.law_citation,
                "authority_level": c.authority_level,
                "url": c.url,
                "excerpt": c.excerpt,
            }
            for c in citations
        ],
        "escalation": escalation.message if escalation.action == "escalate" else None,
        "confidence": confidence,
        "prompt": prompt,  # included so copy mode works
    }


# ── Building Lookup ───────────────────────────────────────────

class BuildingRequest(BaseModel):
    address: str
    zip: str = ""


@app.post("/building-lookup")
def building_lookup(req: BuildingRequest):
    result = lookup_building(req.address)
    return result


# ── Parse Document ────────────────────────────────────────────

class ParseRequest(BaseModel):
    file_path: str
    doc_type: str = "other"


@app.post("/parse-document")
def parse_document(req: ParseRequest):
    from detect import detect_file_type
    from parser_pdf import parse_pdf
    from parser_html import parse_html

    path = Path(req.file_path)
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"File not found: {req.file_path}")

    actual_type = detect_file_type(path)
    if actual_type == "pdf":
        result = parse_pdf(path.stem, path)
    else:
        result = parse_html(path.stem, path)

    full_text = "\n\n".join(s.text for s in result.sections)
    return {"text": full_text, "page_count": result.page_count, "word_count": result.word_count}


# ── Entry point ───────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    port = random.randint(49152, 65535)
    print(f"SIDECAR_PORT={port}", flush=True)  # main process reads this line
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
```

### 3. Test with curl

Start the sidecar:
```bash
cd nyc-tenant-data/sidecar
python main.py
```

Note the port printed on stdout (e.g., `SIDECAR_PORT=52341`), then in another terminal:

```bash
# Health check
curl http://127.0.0.1:52341/health

# Query test
curl -X POST http://127.0.0.1:52341/query \
  -H "Content-Type: application/json" \
  -d '{"query": "My landlord hasnt returned my security deposit", "conversation_id": "test-1"}'

# Building lookup
curl -X POST http://127.0.0.1:52341/building-lookup \
  -H "Content-Type: application/json" \
  -d '{"address": "123 Main Street Brooklyn"}'
```

### 4. Create `nyc-tenant-data/sidecar/requirements.txt`

```
fastapi
uvicorn[standard]
pdfplumber
pymupdf
beautifulsoup4
lxml
sentence-transformers
pyyaml
```

## Verify Before Moving On

- [ ] `python main.py` starts without import errors
- [ ] `SIDECAR_PORT=XXXXX` printed to stdout on startup
- [ ] `GET /health` returns JSON with `status: "ok"` and correct chunk counts
- [ ] `POST /query` returns JSON with `response`, `citations`, `escalation`, `confidence` fields
- [ ] For the security deposit query: `citations` array contains at least 1 citation
- [ ] `POST /building-lookup` returns JSON without crashing (may return empty arrays if test address has no matches)
- [ ] Sidecar recovers from a bad query (e.g., empty string) without crashing — returns 200 with empty citations

## Next Step
→ `17-sidecar-manager-in-electron.md`
