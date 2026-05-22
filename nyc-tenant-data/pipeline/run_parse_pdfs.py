import json
from pathlib import Path
from detect import detect_file_type
from parser_pdf import parse_pdf

RAW_DIR = Path(__file__).parent.parent / "raw"
PROCESSED_DIR = Path(__file__).parent.parent / "processed"

def run():
    results = []
    errors = []

    all_files = (
        list((RAW_DIR / "pdf").iterdir()) +
        list((RAW_DIR / "html").iterdir())
    )

    for f in sorted(all_files):
        if f.suffix == ".yml" or not f.is_file():
            continue

        actual_type = detect_file_type(f)
        if actual_type != "pdf":
            continue

        if f.parent.name == "html":
            out_dir = PROCESSED_DIR / "pdf_from_html"
            source_type_label = "pdf_from_html"
        else:
            out_dir = PROCESSED_DIR / "pdf"
            source_type_label = "pdf"

        out_dir.mkdir(parents=True, exist_ok=True)
        source_id = f.stem

        try:
            result = parse_pdf(source_id, f)
            full_text = "\n\n".join(
                f"## {s.heading}\n{s.text}" for s in result.sections
            )
            (out_dir / f"{source_id}.txt").write_text(full_text, encoding="utf-8")
            meta = {
                "source_id": source_id,
                "title": result.title,
                "page_count": result.page_count,
                "word_count": result.word_count,
                "section_count": len(result.sections),
                "parser_used": result.parser_used,
                "source_type": source_type_label,
            }
            (out_dir / f"{source_id}.meta.json").write_text(
                json.dumps(meta, indent=2), encoding="utf-8"
            )
            results.append(meta)
            print(f"  OK  {source_id} ({result.page_count}p, {result.word_count}w, {len(result.sections)} sections)")
        except Exception as e:
            errors.append({"source_id": source_id, "error": str(e)})
            print(f"  ERR {source_id}: {e}")

    print(f"\nParsed: {len(results)}  Errors: {len(errors)}")
    total_words = sum(r["word_count"] for r in results)
    print(f"Total words across all PDFs: {total_words:,}")

if __name__ == "__main__":
    run()
