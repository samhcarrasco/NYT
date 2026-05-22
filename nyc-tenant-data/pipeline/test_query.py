#!/usr/bin/env python3
"""
CLI tool for end-to-end retrieval + prompt assembly testing.
Usage: python test_query.py "my landlord hasn't returned my security deposit"
"""
import sys
from retriever import retrieve, route_query, lookup_building
from prompt_builder import assemble_prompt
from guardrails import check_refusal, check_escalation


def run(query: str):
    print(f"\n{'=' * 70}")
    print(f"QUERY: {query}")

    refusal = check_refusal(query)
    if refusal.action == "refuse":
        print(f"\nREFUSED: {refusal.message}")
        return

    escalation = check_escalation(query)
    if escalation.action == "escalate":
        print(f"\nESCALATION: {escalation.message[:120]}...")

    route = route_query(query)
    print(f"ROUTE: {route}")

    chunks = retrieve(query, top_k=20)
    print(f"\nRETRIEVED {len(chunks)} chunks. Top 5:")
    for i, c in enumerate(chunks[:5]):
        print(f"  [{i + 1}] score={c.final_score:.4f} | rank={c.authority_rank} | {c.source_id}")
        print(f"       {c.heading_path}")
        print(f"       {c.chunk_text[:80]}...")

    if route in ("address", "mixed"):
        addr = lookup_building(query)
        print(f"\nADDRESS LOOKUP: {len(addr['violations'])} violations, "
              f"{len(addr['complaints'])} complaints")

    escalation_msg = escalation.message if escalation.action == "escalate" else None
    prompt, citations = assemble_prompt(
        query=query,
        chunks=chunks[:10],
        escalation_message=escalation_msg,
    )

    print(f"\nPROMPT ({len(prompt)} chars, ~{len(prompt) // 4} tokens):")
    print("-" * 40)
    print(prompt[:1500])
    if len(prompt) > 1500:
        print(f"... [{len(prompt) - 1500} more chars] ...")

    print(f"\nCITATIONS ({len(citations)}):")
    for c in citations:
        print(f"  {c.label} {c.source_id} -- {c.heading_path[:60]}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python test_query.py 'your question here'")
        sys.exit(1)
    run(" ".join(sys.argv[1:]))
