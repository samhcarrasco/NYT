import sqlite3
import sys
from pathlib import Path
from detect import detect_file_type
from parser_pdf import parse_pdf
from parser_html import parse_html
from chunker import chunk_parse_result, insert_chunks

RAW_DIR = Path(__file__).parent.parent / "raw"
DB_PATH = Path(__file__).parent.parent / "processed" / "tenant_rights.db"

def get_source_meta(conn, source_id):
    row = conn.execute("""
        SELECT authority_level, authority_rank, jurisdiction, topic
        FROM sources WHERE source_id = ?
    """, [source_id]).fetchone()
    if not row:
        return None
    return {"authority_level": row[0], "authority_rank": row[1],
            "jurisdiction": row[2], "topic": row[3]}

def ingest_all(force=False):
    conn = sqlite3.connect(DB_PATH)
    summary = {"ok": [], "skip": [], "error": []}

    all_files = (
        list((RAW_DIR / "html").iterdir()) +
        list((RAW_DIR / "pdf").iterdir())
    )

    for f in sorted(all_files):
        if f.suffix == ".yml" or not f.is_file():
            continue

        source_id = f.stem
        actual_type = detect_file_type(f)

        if actual_type == "csv":
            continue

        meta = get_source_meta(conn, source_id)
        if not meta:
            summary["skip"].append(source_id)
            continue

        if not force:
            existing = conn.execute(
                "SELECT count(*) FROM chunks WHERE source_id=?", [source_id]
            ).fetchone()[0]
            if existing > 0:
                print(f"  -- {source_id} ({existing} chunks, skipping)")
                summary["skip"].append(source_id)
                continue

        try:
            if actual_type == "pdf":
                result = parse_pdf(source_id, f)
            else:
                result = parse_html(source_id, f)

            chunks = chunk_parse_result(result, meta)
            n = insert_chunks(chunks, meta)

            conn.execute("""
                UPDATE sources SET parse_status='ok', parsed_at=datetime('now') WHERE source_id=?
            """, [source_id])
            conn.commit()

            print(f"  OK  [{actual_type}] {source_id}: {n} chunks")
            summary["ok"].append(source_id)
        except Exception as e:
            conn.execute("""
                UPDATE sources SET parse_status='error', parse_error=? WHERE source_id=?
            """, [str(e), source_id])
            conn.commit()
            print(f"  ERR {source_id}: {e}")
            summary["error"].append(source_id)

    total = conn.execute("SELECT count(*) FROM chunks").fetchone()[0]
    conn.close()

    print(f"\n{'='*50}")
    print(f"Ingested: {len(summary['ok'])}  Skipped: {len(summary['skip'])}  Errors: {len(summary['error'])}")
    print(f"Total chunks in DB: {total}")
    if summary["error"]:
        print(f"Error sources: {summary['error']}")
    return total

if __name__ == "__main__":
    force = "--force" in sys.argv
    ingest_all(force=force)
