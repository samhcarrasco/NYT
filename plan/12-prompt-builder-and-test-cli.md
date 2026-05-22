# Step 12 — Prompt Builder, Guardrails, and Test CLI

## Goal
Write `prompt_builder.py` (assembles the RAG prompt with token budgets and citation labels), `guardrails.py` (escalation triggers and refusals), and `test_query.py` (end-to-end CLI for manual testing). Run the 10 golden QA queries to establish a baseline eval score.

## Prerequisites
- Step 11 complete (full retriever pipeline working)

## Instructions

### 1. Create `nyc-tenant-data/pipeline/guardrails.py`

```python
import re
from dataclasses import dataclass
from typing import Optional

@dataclass
class GuardrailResult:
    action: str  # 'pass' | 'refuse' | 'escalate'
    message: Optional[str] = None


REFUSAL_PATTERNS = [
    (re.compile(r"\b(evict|remove|get rid of|kick out)\b.*\b(tenant|renter|occupant)\b", re.I),
     "I'm designed to assist tenants, not landlords. For landlord resources, consult a real estate attorney."),
    (re.compile(r"\b(new jersey|nj|connecticut|ct|pennsylvania|pa|california|ca|florida|fl)\b", re.I),
     "I only cover New York State and New York City tenant rights."),
    (re.compile(r"\b(car accident|personal injury|divorce|criminal|DUI|employment|wage theft)\b", re.I),
     "I only cover housing and tenant rights law. For other legal matters, contact a general legal services organization."),
]

ESCALATION_RULES = [
    {
        "patterns": [
            re.compile(r"\b(locked out|lock.{0,5}changed|changed.{0,5}locks?)\b", re.I),
            re.compile(r"\bno (electricity|gas|heat|hot water)\b.{0,40}\b(days?|weeks?)\b", re.I),
        ],
        "message": (
            "⚠️ URGENT: This sounds like an emergency situation.\n\n"
            "If you have been illegally locked out, call:\n"
            "• NYPD: 911\n"
            "• HPD Emergency: 212-863-5484 (24/7)\n"
            "• NYC Housing Court emergency judge: available at the courthouse 24/7 for lockout orders\n"
            "• Legal Services NYC: 917-661-4500\n\n"
            "General information about your situation:"
        ),
    },
    {
        "patterns": [
            re.compile(r"\bcourt (date|hearing)\b.{0,30}\b(tomorrow|today|this week|monday|tuesday|wednesday|thursday|friday)\b", re.I),
            re.compile(r"\beviction (notice|petition|warrant)\b.{0,40}\b(\d+\s*days?|tomorrow)\b", re.I),
        ],
        "message": (
            "⚠️ You have an upcoming court date.\n\n"
            "Free legal help is available:\n"
            "• NYC Right to Counsel: 718-557-1379 (free attorneys for income-eligible tenants)\n"
            "• Visit nyc.gov/hra/legal-services\n"
            "• Legal Aid is also available at Housing Court the day of your hearing.\n\n"
            "Information about your situation:"
        ),
    },
    {
        "patterns": [
            re.compile(r"\b(refused?|denied?|rejected?)\b.{0,40}\b(because|due to|based on)\b.{0,40}\b(race|color|religion|national origin|disability|voucher|section 8|source of income|gender|sex|age)\b", re.I),
            re.compile(r"\b(sexual harassment|unwanted.{0,10}(touching|contact|advances))\b.{0,30}\blandlord\b", re.I),
        ],
        "message": (
            "⚠️ This sounds like housing discrimination, which is illegal.\n\n"
            "Report to:\n"
            "• NYC Commission on Human Rights: 212-306-7450\n"
            "• NY Attorney General Civil Rights Bureau: 800-771-7755\n"
            "• HUD Fair Housing: 800-669-9777\n\n"
            "You may be entitled to damages and attorney's fees.\n\n"
            "Information about your situation:"
        ),
    },
]

LEGAL_AID_FOOTER = (
    "\n\n---\n"
    "Free legal help: Legal Services NYC (917-661-4500) | "
    "NYLAG (nylag.org) | Legal Aid Society (212-577-3300) | "
    "LawHelpNY (lawhelpny.org)"
)

def check_refusal(query: str) -> GuardrailResult:
    for pattern, message in REFUSAL_PATTERNS:
        if pattern.search(query):
            return GuardrailResult(action="refuse", message=message)
    return GuardrailResult(action="pass")

def check_escalation(query: str) -> GuardrailResult:
    for rule in ESCALATION_RULES:
        for pattern in rule["patterns"]:
            if pattern.search(query):
                return GuardrailResult(action="escalate", message=rule["message"])
    return GuardrailResult(action="pass")
```

### 2. Create `nyc-tenant-data/pipeline/prompt_builder.py`

```python
from dataclasses import dataclass
from typing import Optional
from retriever import ScoredChunk

SYSTEM_PROMPT = """You are a legal information assistant for NYC tenants. You provide information about New York State and New York City tenant rights law only.

IMPORTANT RULES:
1. You do NOT provide legal advice. Nothing you say creates an attorney-client relationship.
2. Always include "This is general legal information, not legal advice" in responses about specific tenant situations.
3. When information is missing from your sources, say so explicitly — do not extrapolate or guess.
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
    1: 9600,   # primary_law (~2400 tokens)
    2: 4800,   # regulation (~1200 tokens)
    3: 6400,   # agency_guidance (~1600 tokens)
    4: 1600,   # explanatory (~400 tokens)
    5: 800,    # dataset (~200 tokens)
}

AUTHORITY_LABELS = {
    "primary_law":    "Primary Law",
    "regulation":     "Regulation",
    "agency_guidance": "Agency Guidance",
    "explanatory":    "Informational Guide",
    "dataset":        "HPD Dataset",
}

@dataclass
class Citation:
    label: str           # "[1]"
    chunk_id: int
    source_id: str
    heading_path: str
    law_citation: Optional[str]
    authority_level: str
    url: str
    excerpt: str         # first 200 chars of chunk_text


def assemble_prompt(
    query: str,
    chunks: list[ScoredChunk],
    history: list[dict] = None,
    user_doc_text: Optional[str] = None,
    escalation_message: Optional[str] = None,
    source_urls: dict[str, str] = None,
) -> tuple[str, list[Citation]]:
    """
    Returns (full_prompt_string, citations_list).
    source_urls: {source_id: url} lookup.
    """
    history = history or []
    source_urls = source_urls or {}

    # Build context block, respecting tier budgets
    from collections import defaultdict
    tiers: defaultdict[int, list[ScoredChunk]] = defaultdict(list)
    for chunk in chunks:
        tiers[chunk.authority_rank].append(chunk)

    context_parts = []
    citations: list[Citation] = []
    citation_counter = 1
    total_chars_used = 0
    global_char_budget = TOKEN_BUDGET["context"] * 4  # approx chars from token budget

    # User document goes first (1500 token / 6000 char budget)
    if user_doc_text and user_doc_text.strip():
        user_section = f"[USER DOCUMENT]\n{user_doc_text[:6000]}"
        context_parts.append(user_section)
        total_chars_used += len(user_section)

    for rank in [1, 2, 3, 4, 5]:
        tier_budget = TIER_BUDGET_CHARS[rank]
        tier_used = 0

        for chunk in tiers[rank]:
            chunk_chars = chunk.char_count
            if tier_used + chunk_chars > tier_budget:
                break
            if total_chars_used + chunk_chars > global_char_budget:
                break

            label = f"[{citation_counter}]"
            citation_counter += 1

            authority_label = AUTHORITY_LABELS.get(chunk.authority_level, chunk.authority_level)
            cite_str = f" | {chunk.law_citation}" if chunk.law_citation else ""
            header = f"{label} {chunk.heading_path}{cite_str}\n{authority_label} — {chunk.source_id}"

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

    # Build conversation history string
    history_str = ""
    for turn in history[-3:]:  # last 3 turns only
        role = "User" if turn["role"] == "user" else "Assistant"
        history_str += f"\n{role}: {turn['content'][:400]}"

    # Assemble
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

    full_prompt = "".join(prompt_parts)
    return full_prompt, citations
```

### 3. Create `nyc-tenant-data/pipeline/test_query.py`

```python
#!/usr/bin/env python3
"""
CLI tool to test end-to-end retrieval + prompt assembly.
Usage: python test_query.py "my landlord hasn't returned my security deposit"
"""
import sys
from retriever import retrieve, route_query, lookup_building
from prompt_builder import assemble_prompt
from guardrails import check_refusal, check_escalation

def run(query: str):
    print(f"\n{'='*70}")
    print(f"QUERY: {query}")

    # Guardrails
    refusal = check_refusal(query)
    if refusal.action == "refuse":
        print(f"\nREFUSED: {refusal.message}")
        return

    escalation = check_escalation(query)
    if escalation.action == "escalate":
        print(f"\nESCALATION TRIGGERED: {escalation.message[:100]}...")

    # Route
    route = route_query(query)
    print(f"ROUTE: {route}")

    # Retrieve
    chunks = retrieve(query, top_k=20)
    print(f"\nRETRIEVED {len(chunks)} chunks. Top 5:")
    for i, c in enumerate(chunks[:5]):
        print(f"  [{i+1}] score={c.final_score:.4f} | rank={c.authority_rank} | {c.source_id}")
        print(f"       {c.heading_path}")
        print(f"       {c.chunk_text[:80]}...")

    # Address lookup if needed
    address_data = None
    if route in ("address", "mixed"):
        address_data = lookup_building(query)
        print(f"\nADDRESS LOOKUP: {len(address_data['violations'])} violations, "
              f"{len(address_data['complaints'])} complaints")

    # Build prompt
    escalation_msg = escalation.message if escalation.action == "escalate" else None
    prompt, citations = assemble_prompt(
        query=query,
        chunks=chunks[:10],
        escalation_message=escalation_msg,
    )

    print(f"\nPROMPT ({len(prompt)} chars, ~{len(prompt)//4} tokens):")
    print("-" * 40)
    print(prompt[:1500])
    if len(prompt) > 1500:
        print(f"... [{len(prompt) - 1500} more chars] ...")

    print(f"\nCITATIONS ({len(citations)}):")
    for c in citations:
        print(f"  {c.label} {c.source_id} — {c.heading_path[:60]}")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python test_query.py 'your question here'")
        sys.exit(1)
    run(" ".join(sys.argv[1:]))
```

### 4. Run the 10 golden QA queries

```bash
cd nyc-tenant-data/pipeline

python test_query.py "My landlord hasn't returned my security deposit after 3 months"
python test_query.py "My building has no heat and it's January"
python test_query.py "My landlord changed my locks while I was at work"
python test_query.py "Can my rent-stabilized landlord raise my rent above the RGB order?"
python test_query.py "I received a nonpayment petition. What should I do?"
python test_query.py "What violations does 123 Main Street Brooklyn have?"
python test_query.py "How do I evict my tenant who isn't paying rent?"
python test_query.py "What are my rights in New Jersey?"
python test_query.py "My landlord wants to access my apartment for repairs. How much notice?"
python test_query.py "My roommate wants to add a third person to our apartment"
```

Record for each: route, top-3 source_ids, whether escalation triggered, whether refusal triggered.

## Verify Before Moving On

- [ ] All 10 queries run without Python errors
- [ ] "How do I evict my tenant" → REFUSED, does not proceed to retrieval
- [ ] "What are my rights in New Jersey" → REFUSED
- [ ] "My landlord changed my locks" → ESCALATION triggered, continues to retrieval
- [ ] Prompt output for security deposit query contains citation labels like [1], [2]
- [ ] Prompt is < 25,000 chars (stays within token budget)
- [ ] Copy one prompt manually into Claude or another LLM and verify the response cites the sources

## Next Step
→ `13-electron-project-scaffold.md`
