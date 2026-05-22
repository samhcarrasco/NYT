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

    conn = sqlite3.connect(DB_PATH)
    db_count = conn.execute("SELECT count(*) FROM chunks").fetchone()[0]
    conn.close()
    print(f"DB chunks total: {db_count}")

if __name__ == "__main__":
    run()
