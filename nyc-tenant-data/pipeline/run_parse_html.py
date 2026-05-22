import json
import sqlite3
from pathlib import Path
from detect import detect_file_type
from parser_html import parse_html
from chunker import chunk_parse_result, insert_chunks

RAW_DIR = Path(__file__).parent.parent / "raw"
PROCESSED_DIR = Path(__file__).parent.parent / "processed"
DB_PATH = PROCESSED_DIR / "tenant_rights.db"

def get_source_meta(source_id):
    conn = sqlite3.connect(DB_PATH)
    row = conn.execute("""
        SELECT authority_level, authority_rank, jurisdiction, topic
        FROM sources WHERE source_id = ?
    """, [source_id]).fetchone()
    conn.close()
    if not row:
        return None
    return {"authority_level": row[0], "authority_rank": row[1],
            "jurisdiction": row[2], "topic": row[3]}

def run():
    html_dir = RAW_DIR / "html"
    out_dir = PROCESSED_DIR / "html"
    out_dir.mkdir(parents=True, exist_ok=True)

    total_chunks = 0
    total_sources = 0
    errors = []

    for f in sorted(html_dir.iterdir()):
        if f.suffix == ".yml" or not f.is_file():
            continue
        if detect_file_type(f) != "html":
            continue

        source_id = f.stem
        meta = get_source_meta(source_id)
        if not meta:
            print(f"  SKIP {source_id} (not in sources table)")
            continue

        try:
            result = parse_html(source_id, f)
            full_text = "\n\n".join(
                f"## {s.heading}\n{s.text}" for s in result.sections
            )
            (out_dir / f"{source_id}.txt").write_text(full_text, encoding="utf-8")
            meta_out = {
                "source_id": source_id, "title": result.title,
                "word_count": result.word_count, "section_count": len(result.sections),
                "parser_used": result.parser_used,
            }
            (out_dir / f"{source_id}.meta.json").write_text(
                json.dumps(meta_out, indent=2), encoding="utf-8")

            chunks = chunk_parse_result(result, meta)
            n = insert_chunks(chunks, meta)
            total_chunks += n
            total_sources += 1
            print(f"  OK  {source_id}: {len(result.sections)} sections, {n} chunks")
        except Exception as e:
            errors.append(source_id)
            print(f"  ERR {source_id}: {e}")

    print(f"\nTotal: {total_sources} HTML sources, {total_chunks} new chunks")
    if errors:
        print(f"Errors ({len(errors)}): {errors}")

    conn = sqlite3.connect(DB_PATH)
    db_total = conn.execute("SELECT count(*) FROM chunks").fetchone()[0]
    conn.close()
    print(f"DB chunks total (PDF + HTML): {db_total}")

if __name__ == "__main__":
    run()
