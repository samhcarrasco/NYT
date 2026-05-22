import re
from pathlib import Path
from dataclasses import dataclass, field
from bs4 import BeautifulSoup, Tag

from parser_pdf import ParseResult, Section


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

HEADING_TAGS = {"h1", "h2", "h3", "h4"}
CONTENT_TAGS = {"p", "li", "dd", "td", "blockquote", "pre"}
MIN_PARA_CHARS = 30


def _detect_cms(soup: BeautifulSoup) -> str:
    body_classes = " ".join(soup.body.get("class", []) if soup.body else [])
    if "drupal" in body_classes or soup.find(id="block-superfish"):
        return "drupal"
    if soup.find("meta", {"name": "generator", "content": re.compile("WordPress")}):
        return "wordpress"
    if soup.find("link", {"rel": "search", "href": re.compile("sphinx")}):
        return "sphinx"
    return "generic"


def _find_main_content(soup: BeautifulSoup, cms: str) -> Tag:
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

    for selector in STRIP_SELECTORS:
        for tag in soup.select(selector):
            tag.decompose()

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
            if element.find(CONTENT_TAGS):
                continue
            text = element.get_text(" ", strip=True)
            if len(text) >= MIN_PARA_CHARS:
                current_texts.append(text)

    flush()

    word_count = sum(len(s.text.split()) for s in sections)
    return ParseResult(
        source_id=source_id,
        title=title,
        sections=sections,
        page_count=0,
        word_count=word_count,
        parser_used=f"beautifulsoup4/{cms}",
    )
