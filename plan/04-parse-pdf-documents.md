# Step 04 — Parse PDF Documents

## Goal
Write a PDF parser using pdfplumber that handles both true PDFs in `raw/pdf/` and PDFs mis-saved as `.html` in `raw/html/`. Output plain text to `processed/pdf/` and `processed/pdf_from_html/`.

## Prerequisites
- Step 01 complete (detect_file_type exists)
- Step 03 complete (sources table populated)
- `pdfplumber` installed: `pip install pdfplumber`
- Also install fallback: `pip install pymupdf`

## Instructions

### 1. Install dependencies

```bash
pip install pdfplumber pymupdf
```

### 2. Create `nyc-tenant-data/pipeline/parser_pdf.py`

```python
import re
from pathlib import Path
from dataclasses import dataclass, field

try:
    import pdfplumber
    HAS_PDFPLUMBER = True
except ImportError:
    HAS_PDFPLUMBER = False

try:
    import fitz  # pymupdf
    HAS_PYMUPDF = True
except ImportError:
    HAS_PYMUPDF = False


@dataclass
class Section:
    heading: str
    text: str
    page_number: int | None = None
    law_citation: str | None = None


@dataclass
class ParseResult:
    source_id: str
    title: str
    sections: list[Section] = field(default_factory=list)
    page_count: int = 0
    word_count: int = 0
    parser_used: str = ""


HEADING_PATTERNS = [
    re.compile(r"^[A-Z][A-Z\s\-\,\/]+[A-Z]$"),   # ALL CAPS line
    re.compile(r"^Q[:\.]?\s+\w"),                   # Q: question format
    re.compile(r"^\d+\.\s+[A-Z]"),                  # "1. SECTION TITLE"
]

def _looks_like_heading(line: str) -> bool:
    stripped = line.strip()
    if len(stripped) < 4 or len(stripped) > 120:
        return False
    return any(p.match(stripped) for p in HEADING_PATTERNS)


def _extract_text_pdfplumber(pdf_path: Path) -> tuple[list[tuple[int, str]], int]:
    """Returns list of (page_num, page_text) and page count."""
    pages = []
    with pdfplumber.open(pdf_path) as pdf:
        count = len(pdf.pages)
        for i, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            if text.strip():
                pages.append((i + 1, text))
    return pages, count


def _extract_text_pymupdf(pdf_path: Path) -> tuple[list[tuple[int, str]], int]:
    """Fallback extractor using PyMuPDF."""
    pages = []
    doc = fitz.open(pdf_path)
    count = doc.page_count
    for i, page in enumerate(doc):
        text = page.get_text()
        if text.strip():
            pages.append((i + 1, text))
    doc.close()
    return pages, count


def parse_pdf(source_id: str, pdf_path: Path) -> ParseResult:
    """Parse a PDF file into structured sections."""
    # Try pdfplumber first, fall back to pymupdf
    try:
        if HAS_PDFPLUMBER:
            pages, page_count = _extract_text_pdfplumber(pdf_path)
            parser_used = "pdfplumber"
        elif HAS_PYMUPDF:
            pages, page_count = _extract_text_pymupdf(pdf_path)
            parser_used = "pymupdf"
        else:
            raise RuntimeError("No PDF parser available. Install pdfplumber or pymupdf.")
    except Exception:
        if HAS_PYMUPDF:
            pages, page_count = _extract_text_pymupdf(pdf_path)
            parser_used = "pymupdf-fallback"
        else:
            raise

    if not pages:
        return ParseResult(source_id=source_id, title=source_id, parser_used=parser_used)

    # Extract title from first page first non-empty lines
    first_page_lines = [l.strip() for l in pages[0][1].split("\n") if l.strip()]
    title = first_page_lines[0][:200] if first_page_lines else source_id

    # Split into sections by heading detection
    sections = []
    current_heading = title
    current_lines = []
    current_page = pages[0][0]

    for page_num, page_text in pages:
        for line in page_text.split("\n"):
            stripped = line.strip()
            if not stripped:
                continue
            if _looks_like_heading(stripped):
                if current_lines:
                    sections.append(Section(
                        heading=current_heading,
                        text=" ".join(current_lines),
                        page_number=current_page,
                    ))
                    current_lines = []
                current_heading = stripped
                current_page = page_num
            else:
                current_lines.append(stripped)

    if current_lines:
        sections.append(Section(
            heading=current_heading,
            text=" ".join(current_lines),
            page_number=current_page,
        ))

    total_words = sum(len(s.text.split()) for s in sections)
    return ParseResult(
        source_id=source_id,
        title=title,
        sections=sections,
        page_count=page_count,
        word_count=total_words,
        parser_used=parser_used,
    )
```

### 3. Create `nyc-tenant-data/pipeline/run_parse_pdfs.py`

This script parses all PDFs (true and mis-labeled) and writes output to `processed/`.

```python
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

        # Determine output directory
        if f.parent.name == "html":
            out_dir = PROCESSED_DIR / "pdf_from_html"
            source_type_label = "pdf_from_html"
        else:
            out_dir = PROCESSED_DIR / "pdf"
            source_type_label = "pdf"

        out_dir.mkdir(parents=True, exist_ok=True)
        source_id = f.stem  # filename without extension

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
```

### 4. Run it

```bash
cd nyc-tenant-data/pipeline
python run_parse_pdfs.py
```

## Verify Before Moving On

- [ ] No Python import errors (pdfplumber/pymupdf installed)
- [ ] 20–25 files parsed from `raw/html/` (the mis-labeled PDFs)
- [ ] 5 files parsed from `raw/pdf/` (the true PDFs)
- [ ] Each `.txt` output file in `processed/pdf/` or `processed/pdf_from_html/` is human-readable plain text (not binary garbage)
- [ ] Open `processed/pdf/hcr_rent_stabilization_code.txt` — should see readable legal text, not `%PDF-1.4` binary
- [ ] `word_count` for the rent stabilization code should be > 5,000 words
- [ ] Open one HCR fact sheet output — should see question/answer structure visible

## Next Step
→ `05-chunk-pdf-documents.md`
