from collections import defaultdict
from dataclasses import dataclass
from typing import Optional

from retriever import ScoredChunk


SYSTEM_PROMPT = """You are a legal information assistant for NYC tenants. You provide information about New York State and New York City tenant rights law only.

IMPORTANT RULES:
1. You do NOT provide legal advice. Nothing you say creates an attorney-client relationship.
2. Always include "This is general legal information, not legal advice" in responses about specific tenant situations.
3. When information is missing from your sources, say so explicitly -- do not extrapolate or guess.
4. Never predict whether a tenant will win or lose a legal proceeding.
5. Distinguish rent-stabilized vs. market-rate tenant rights when they differ.
6. Cite only sources from the SOURCES block below. Use [N] labels inline. Do not invent citations.

Format your response as:
- A clear explanation of the relevant law or rights
- Inline citations like [1], [2] referring to the numbered sources
- Practical next steps the tenant can take"""

TOKEN_BUDGET = {
    "system": 400,
    "history": 800,
    "query": 200,
    "context": 5800,
    "footer": 200,
}

TIER_BUDGET_CHARS = {
    1: 9600,
    2: 4800,
    3: 6400,
    4: 1600,
    5: 800,
}

AUTHORITY_LABELS = {
    "primary_law":     "Primary Law",
    "regulation":      "Regulation",
    "agency_guidance": "Agency Guidance",
    "explanatory":     "Informational Guide",
    "dataset":         "HPD Dataset",
}


@dataclass
class Citation:
    label: str
    chunk_id: int
    source_id: str
    heading_path: str
    law_citation: Optional[str]
    authority_level: str
    url: str
    excerpt: str


def assemble_prompt(
    query: str,
    chunks: list[ScoredChunk],
    history: list[dict] = None,
    user_doc_text: Optional[str] = None,
    escalation_message: Optional[str] = None,
    source_urls: dict[str, str] = None,
) -> tuple[str, list[Citation]]:
    history = history or []
    source_urls = source_urls or {}

    tiers: defaultdict[int, list[ScoredChunk]] = defaultdict(list)
    for chunk in chunks:
        tiers[chunk.authority_rank].append(chunk)

    context_parts = []
    citations: list[Citation] = []
    citation_counter = 1
    total_chars_used = 0
    global_char_budget = TOKEN_BUDGET["context"] * 4

    if user_doc_text and user_doc_text.strip():
        user_section = f"[USER DOCUMENT]\n{user_doc_text[:6000]}"
        context_parts.append(user_section)
        total_chars_used += len(user_section)

    for rank in [1, 2, 3, 4, 5]:
        tier_budget = TIER_BUDGET_CHARS[rank]
        tier_used = 0

        for chunk in tiers[rank]:
            chunk_chars = len(chunk.chunk_text)
            if tier_used + chunk_chars > tier_budget:
                break
            if total_chars_used + chunk_chars > global_char_budget:
                break

            label = f"[{citation_counter}]"
            citation_counter += 1

            authority_label = AUTHORITY_LABELS.get(chunk.authority_level, chunk.authority_level)
            cite_str = f" | {chunk.law_citation}" if chunk.law_citation else ""
            header = f"{label} {chunk.heading_path}{cite_str}\n{authority_label} -- {chunk.source_id}"

            context_parts.append(f"{header}\n\n{chunk.chunk_text}")
            tier_used += chunk_chars
            total_chars_used += chunk_chars

            citations.append(Citation(
                label=label,
                chunk_id=chunk.chunk_id,
                source_id=chunk.source_id,
                heading_path=chunk.heading_path,
                law_citation=chunk.law_citation,
                authority_level=chunk.authority_level,
                url=source_urls.get(chunk.source_id, ""),
                excerpt=chunk.chunk_text[:200],
            ))

    context_block = "\n\n---\n\n".join(context_parts)

    history_str = ""
    for turn in history[-3:]:
        role = "User" if turn["role"] == "user" else "Assistant"
        history_str += f"\n{role}: {turn['content'][:400]}"

    prompt_parts = [
        SYSTEM_PROMPT,
        "\n\n=== SOURCES ===\n",
        context_block,
        "\n\n=== CONVERSATION ===",
        history_str,
        f"\nUser: {query}",
        "\nAssistant:",
    ]

    if escalation_message:
        prompt_parts.insert(3, f"\n\n=== IMPORTANT NOTICE ===\n{escalation_message}\n")

    return "".join(prompt_parts), citations
