import sys
import json
import random
import sqlite3
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

PIPELINE_DIR = Path(__file__).parent.parent / "pipeline"
sys.path.insert(0, str(PIPELINE_DIR))

from retriever import retrieve, lookup_building
from prompt_builder import assemble_prompt
from guardrails import check_refusal, check_escalation
from embedder import load_model
from cli_bridge import detect_available_clis, stream_via_claude_cli, stream_via_codex_cli

DB_PATH = Path(__file__).parent.parent / "processed" / "tenant_rights.db"


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Loading embedding model...", flush=True)
    load_model()
    print("Sidecar ready.", flush=True)
    yield


app = FastAPI(lifespan=lifespan)


@app.get("/health")
def health():
    conn = sqlite3.connect(DB_PATH)
    chunks_total = conn.execute("SELECT count(*) FROM chunks").fetchone()[0]
    embedded = conn.execute("SELECT count(*) FROM chunks WHERE embedded_at IS NOT NULL").fetchone()[0]
    conn.close()
    return {"status": "ok", "chunks_total": chunks_total, "embedded": embedded}


class QueryRequest(BaseModel):
    query: str
    conversation_id: str
    turn_index: int = 0
    conversation_history: list[dict] = []
    user_doc_ids: list[int] = []
    stream: bool = False


@app.post("/query")
async def query_endpoint(req: QueryRequest):
    refusal = check_refusal(req.query)
    if refusal.action == "refuse":
        return {"response": refusal.message, "citations": [], "escalation": None, "confidence": 0.0, "prompt": ""}

    escalation = check_escalation(req.query)

    chunks = retrieve(req.query, top_k=20)
    confidence = chunks[0].final_score if chunks else 0.0

    conn = sqlite3.connect(DB_PATH)
    source_ids = list({c.source_id for c in chunks})
    if source_ids:
        placeholders = ",".join("?" * len(source_ids))
        urls = {r[0]: r[1] for r in conn.execute(
            f"SELECT source_id, url FROM sources WHERE source_id IN ({placeholders})",
            source_ids
        ).fetchall()}
    else:
        urls = {}
    conn.close()

    prompt, citations = assemble_prompt(
        query=req.query,
        chunks=chunks[:10],
        history=req.conversation_history,
        escalation_message=escalation.message if escalation.action == "escalate" else None,
        source_urls=urls,
    )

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
        "prompt": prompt,
    }


@app.get("/cli-status")
async def cli_status():
    return detect_available_clis()


class StreamQueryRequest(BaseModel):
    query: str
    conversation_id: str
    user_doc_text: Optional[str] = None
    llm_mode: str = "claude_cli"
    stream: bool = True


@app.post("/query-stream")
async def query_stream(req: StreamQueryRequest):
    refusal = check_refusal(req.query)
    if refusal.action == "refuse":
        async def refuse_gen():
            yield f"data: {json.dumps({'type': 'text', 'text': refusal.message})}\n\n"
            yield f"data: {json.dumps({'type': 'done', 'citations': []})}\n\n"
        return StreamingResponse(refuse_gen(), media_type="text/event-stream")

    escalation = check_escalation(req.query)
    chunks = retrieve(req.query, top_k=10)

    conn = sqlite3.connect(DB_PATH)
    source_ids = list({c.source_id for c in chunks})
    if source_ids:
        placeholders = ",".join("?" * len(source_ids))
        urls = {r[0]: r[1] for r in conn.execute(
            f"SELECT source_id, url FROM sources WHERE source_id IN ({placeholders})",
            source_ids
        ).fetchall()}
    else:
        urls = {}
    conn.close()

    prompt, citations = assemble_prompt(
        query=req.query,
        chunks=chunks[:10],
        history=[],
        user_doc_text=req.user_doc_text or None,
        escalation_message=escalation.message if escalation.action == "escalate" else None,
        source_urls=urls,
    )

    citation_dicts = [
        {
            "chunk_id": c.chunk_id,
            "source_id": c.source_id,
            "label": c.label,
            "heading_path": c.heading_path,
            "authority_level": c.authority_level,
            "excerpt": c.excerpt,
            "url": c.url,
        }
        for c in citations
    ]

    async def gen():
        if escalation.action == "escalate":
            yield f"data: {json.dumps({'type': 'escalation', 'message': escalation.message})}\n\n"

        if req.llm_mode == "claude_cli":
            try:
                async for chunk in stream_via_claude_cli(prompt):
                    yield f"data: {json.dumps({'type': 'text', 'text': chunk})}\n\n"
            except RuntimeError as e:
                yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

        elif req.llm_mode == "codex_cli":
            try:
                async for chunk in stream_via_codex_cli(prompt):
                    yield f"data: {json.dumps({'type': 'text', 'text': chunk})}\n\n"
            except RuntimeError as e:
                yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

        else:
            # copy mode: emit the assembled prompt so the UI can display/copy it
            yield f"data: {json.dumps({'type': 'prompt', 'text': prompt})}\n\n"

        yield f"data: {json.dumps({'type': 'done', 'citations': citation_dicts})}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream")


class BuildingRequest(BaseModel):
    address: str
    zip: str = ""


@app.post("/building-lookup")
def building_lookup(req: BuildingRequest):
    return lookup_building(req.address)


class ParseRequest(BaseModel):
    file_path: str
    doc_type: str = "other"


@app.get("/sources")
def list_sources(topic: str = "", authority_level: str = ""):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    query = """
        SELECT source_id, source_type, jurisdiction, topic, authority_level, authority_rank,
               url, title, parse_status, parse_error, is_manual, downloaded_at, bytes
        FROM sources
    """
    conditions, params = [], []
    if topic:
        conditions.append("topic = ?"); params.append(topic)
    if authority_level:
        conditions.append("authority_level = ?"); params.append(authority_level)
    if conditions:
        query += " WHERE " + " AND ".join(conditions)
    query += " ORDER BY authority_rank ASC, source_id ASC"
    rows = conn.execute(query, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/sources/topics")
def list_topics():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT DISTINCT topic FROM sources WHERE topic IS NOT NULL ORDER BY topic").fetchall()
    conn.close()
    return [r[0] for r in rows]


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


if __name__ == "__main__":
    import uvicorn
    port = random.randint(49152, 65535)
    print(f"SIDECAR_PORT={port}", flush=True)
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
