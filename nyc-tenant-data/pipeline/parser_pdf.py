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
    pages = []
    with pdfplumber.open(pdf_path) as pdf:
        count = len(pdf.pages)
        for i, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            if text.strip():
                pages.append((i + 1, text))
    return pages, count


def _extract_text_pymupdf(pdf_path: Path) -> tuple[list[tuple[int, str]], int]:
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

    first_page_lines = [l.strip() for l in pages[0][1].split("\n") if l.strip()]
    title = first_page_lines[0][:200] if first_page_lines else source_id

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
