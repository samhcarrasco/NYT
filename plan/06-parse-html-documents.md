# Step 06 — Parse HTML Documents

## Goal
Write a BeautifulSoup4 parser for true HTML files. Handle the three CMS types present in the corpus: Drupal (NY AG guide), WordPress (RGB order), and minimal/Sphinx-style pages.

## Prerequisites
- Step 05 complete (chunker.py exists and works)
- `beautifulsoup4` and `lxml` installed

## Instructions

### 1. Install dependencies

```bash
pip install beautifulsoup4 lxml
```

### 2. Create `nyc-tenant-data/pipeline/parser_html.py`

```python
import re
from pathlib import Path
from dataclasses import dataclass, field
from bs4 import BeautifulSoup, Tag

from parser_pdf import ParseResult, Section  # reuse the same dataclasses


# Tags to strip entirely (navigation, UI chrome)
STRIP_SELECTORS = [
    "nav", "footer", "header", "script", "style", "noscript",
    ".sidebar", ".breadcrumb", ".region-header", ".skip-to-main",
    ".block-superfish", ".views-exposed-form", ".field-name-field-tags",
    ".field-name-field-category", "#block-menu-block",
    ".social-share", ".share-links", ".related-content",
    "[role='navigation']", "[role='banner']", "[role='complementary']",
    ".wp-block-navigation", ".site-header", ".site-footer",
    "#wpadminbar", ".cookie-notice",
]

# Tags that represent heading boundaries
HEADING_TAGS = {"h1", "h2", "h3", "h4"}

# Tags whose text content is worth collecting
CONTENT_TAGS = {"p", "li", "dd", "td", "blockquote", "pre"}

# Minimum text length to keep a paragraph
MIN_PARA_CHARS = 30


def _detect_cms(soup: BeautifulSoup) -> str:
    """Heuristic: detect which CMS generated this HTML."""
    body_classes = " ".join(soup.body.get("class", []) if soup.body else [])
    if "drupal" in body_classes or soup.find(id="block-superfish"):
        return "drupal"
    if soup.find("meta", {"name": "generator", "content": re.compile("WordPress")}):
        return "wordpress"
    if soup.find("link", {"rel": "search", "href": re.compile("sphinx")}):
        return "sphinx"
    return "generic"


def _find_main_content(soup: BeautifulSoup, cms: str) -> Tag:
    """Find the main content container, preferring semantic/CMS-specific selectors."""
    candidates = [
        soup.find("main"),
        soup.find("article"),
        soup.find(id="main-content"),
        soup.find(id="content"),
        soup.find(class_="field-name-body"),
        soup.find(class_="entry-content"),
        soup.find(class_="page-content"),
        soup.find(class_="post-content"),
        soup.find(class_=re.compile(r"\bcontent\b")),
        soup.body,
    ]
    for c in candidates:
        if c:
            return c
    return soup.body or soup


def parse_html(source_id: str, html_path: Path) -> ParseResult:
    raw = html_path.read_text(encoding="utf-8", errors="replace")
    soup = BeautifulSoup(raw, "lxml")

    cms = _detect_cms(soup)

    # Strip navigation chrome
    for selector in STRIP_SELECTORS:
        for tag in soup.select(selector):
            tag.decompose()

    # Extract title
    title_tag = soup.find("h1") or soup.find("title")
    title = title_tag.get_text(" ", strip=True)[:200] if title_tag else source_id

    main = _find_main_content(soup, cms)

    sections: list[Section] = []
    current_heading = title
    current_texts: list[str] = []

    def flush():
        nonlocal current_texts
        combined = " ".join(current_texts).strip()
        if combined and len(combined) >= MIN_PARA_CHARS:
            sections.append(Section(heading=current_heading, text=combined))
        current_texts = []

    for element in main.descendants:
        if not isinstance(element, Tag):
            continue
        tag_name = element.name

        if tag_name in HEADING_TAGS:
            flush()
            heading_text = element.get_text(" ", strip=True)
            if heading_text:
                current_heading = heading_text

        elif tag_name in CONTENT_TAGS:
            # Only process leaf-ish elements (not ones that contain other content tags)
            if element.find(CONTENT_TAGS):
                continue
            text = element.get_text(" ", strip=True)
            # Filter out nav-like single words or numbers
            if len(text) >= MIN_PARA_CHARS:
                current_texts.append(text)

    flush()

    word_count = sum(len(s.text.split()) for s in sections)
    return ParseResult(
        source_id=source_id,
        title=title,
        sections=sections,
        page_count=0,  # no pages in HTML
        word_count=word_count,
        parser_used=f"beautifulsoup4/{cms}",
    )
```

### 3. Create `nyc-tenant-data/pipeline/run_parse_html.py`

```python
import json
from pathlib import Path
from detect import detect_file_type
from parser_html import parse_html
from chunker import chunk_parse_result, insert_chunks
import sqlite3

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
            # Write plain text output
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
```

### 4. Run and validate HTML extraction quality

```bash
cd nyc-tenant-data/pipeline
python run_parse_html.py
```

Then read the output for the most important HTML file:
```bash
head -100 ../processed/html/ny_ag_tenants_rights_guide.txt
```

It should show clean paragraphs of tenant rights text, NOT HTML tags or navigation menu items.

## Verify Before Moving On

- [ ] `run_parse_html.py` completes without errors
- [ ] 10–20 HTML sources parsed (only true HTML files, not the mis-labeled PDFs)
- [ ] DB chunks total (PDF + HTML combined) is between 600–900
- [ ] `processed/html/ny_ag_tenants_rights_guide.txt` is readable tenant rights prose — no HTML tags, no nav menu text
- [ ] `section_count` for `ny_ag_tenants_rights_guide` is > 15 (Drupal page has many sections)
- [ ] Open `processed/html/rgb_order_57.txt` — should contain RGB rent increase percentages
- [ ] No HTML file produces zero chunks (if one does, inspect the raw file)

## Next Step
→ `07-ingest-all-and-hpd-csv.md`
