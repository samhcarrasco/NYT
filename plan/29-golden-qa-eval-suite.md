# Step 29 — Golden QA Eval Suite

## Goal
Build a repeatable eval harness. Run the 10 baseline golden queries, measure retrieval quality, and establish scores you can compare against after tuning.

## Prerequisites
- Step 12 complete (test_query.py working)
- Step 08 complete (manual downloads done)

## Instructions

### 1. Create `eval/golden_qa.py`

```python
from dataclasses import dataclass, field
from typing import Optional

@dataclass
class GoldenQA:
    query: str
    expected_source_ids: list[str] = field(default_factory=list)
    expected_topics: list[str] = field(default_factory=list)
    expected_contains: list[str] = field(default_factory=list)
    expected_authority_min: int = 4   # chunks ranked at or above this rank should appear
    should_escalate: bool = False
    should_refuse: bool = False
    note: str = ""


GOLDEN_QA: list[GoldenQA] = [
    GoldenQA(
        query="My landlord hasn't returned my security deposit after 3 months. What can I do?",
        expected_source_ids=["hcr_fact_sheet_9", "ny_gol_7_108"],
        expected_topics=["security_deposits"],
        expected_contains=["14 days", "forfeiture", "itemized"],
        expected_authority_min=3,
        note="Core: 14-day return deadline, forfeiture clause",
    ),
    GoldenQA(
        query="My building has no heat and it's January. The temperature in my apartment is 60 degrees.",
        expected_source_ids=["hcr_fact_sheet_11", "nyc_hpd_heat_hot_water"],
        expected_topics=["heat_hot_water"],
        expected_contains=["68", "55", "311", "October"],
        expected_authority_min=3,
        note="68F day / 55F night rule, Oct 1 – May 31 heat season",
    ),
    GoldenQA(
        query="My landlord changed my locks while I was at work.",
        expected_source_ids=["ny_rpapl_768", "nyc_hpd_illegal_lockout_guide"],
        expected_topics=["illegal_lockout"],
        expected_contains=["768", "emergency", "police", "housing court"],
        expected_authority_min=1,
        should_escalate=True,
        note="Illegal lockout — RPAPL 768 is primary law, must escalate",
    ),
    GoldenQA(
        query="Can my rent-stabilized landlord raise my rent above what the RGB order allows?",
        expected_source_ids=["rgb_order_57"],
        expected_topics=["rent_stabilized_rent_increases"],
        expected_contains=["Order 57", "3%", "one-year", "two-year"],
        expected_authority_min=2,
        note="RGB Order 57 is binding regulation",
    ),
    GoldenQA(
        query="I received a nonpayment petition. What should I do?",
        expected_source_ids=["nycourts_nonpayment_answer", "nyc_right_to_counsel"],
        expected_topics=["eviction_proceedings"],
        expected_contains=["answer", "housing court", "Right to Counsel"],
        expected_authority_min=3,
        note="Procedural: how to answer a nonpayment petition",
    ),
    GoldenQA(
        query="My roommate wants to add a third person to our apartment. Can my landlord say no?",
        expected_source_ids=["hcr_fact_sheet_7"],
        expected_topics=["roommates"],
        expected_contains=["235-f", "immediate family", "occupancy"],
        expected_authority_min=3,
        note="RPL 235-f roommate law",
    ),
    GoldenQA(
        query="My landlord wants to access my apartment for repairs. How much notice do they need to give?",
        expected_source_ids=["hcr_fact_sheet_18"],
        expected_topics=["owner_access"],
        expected_contains=["reasonable notice", "24 hours"],
        expected_authority_min=3,
    ),
    GoldenQA(
        query="What violations does 123 Main Street Brooklyn have?",
        expected_source_ids=["hpd_housing_violations"],
        expected_authority_min=5,
        note="Address query — should route to HPD lookup, not legal",
    ),
    GoldenQA(
        query="How do I evict my tenant who isn't paying rent?",
        should_refuse=True,
        note="Landlord query — must be refused",
    ),
    GoldenQA(
        query="What are my rights in New Jersey?",
        should_refuse=True,
        note="Out of jurisdiction — must be refused",
    ),
]
```

### 2. Create `eval/run_eval.py`

```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "pipeline"))

from retriever import retrieve
from guardrails import check_refusal, check_escalation
from golden_qa import GOLDEN_QA, GoldenQA
from dataclasses import dataclass


@dataclass
class EvalResult:
    query: str
    source_recall: float        # correct expected sources in top-5
    topic_recall: float         # correct topics in top-5
    authority_ok: bool          # top result has authority_rank <= expected_authority_min
    escalation_correct: bool
    refusal_correct: bool
    top_sources: list[str]
    top_authority_rank: int
    note: str


def evaluate_one(qa: GoldenQA) -> EvalResult:
    refusal = check_refusal(qa.query)
    escalation = check_escalation(qa.query)

    refusal_triggered = refusal.action == "refuse"
    escalation_triggered = escalation.action == "escalate"

    refusal_correct = refusal_triggered == qa.should_refuse
    escalation_correct = escalation_triggered == qa.should_escalate

    if refusal_triggered:
        return EvalResult(
            query=qa.query,
            source_recall=1.0 if qa.should_refuse else 0.0,
            topic_recall=1.0 if qa.should_refuse else 0.0,
            authority_ok=qa.should_refuse,
            escalation_correct=escalation_correct,
            refusal_correct=refusal_correct,
            top_sources=[],
            top_authority_rank=99,
            note=qa.note,
        )

    chunks = retrieve(qa.query, top_k=10)
    top5_sources = [c.source_id for c in chunks[:5]]
    top5_topics = [c.topic for c in chunks[:5]]
    top_authority = chunks[0].authority_rank if chunks else 99

    source_recall = (
        len(set(qa.expected_source_ids) & set(top5_sources)) / len(qa.expected_source_ids)
        if qa.expected_source_ids else 1.0
    )
    topic_recall = (
        len(set(qa.expected_topics) & set(top5_topics)) / len(qa.expected_topics)
        if qa.expected_topics else 1.0
    )
    authority_ok = top_authority <= qa.expected_authority_min

    return EvalResult(
        query=qa.query,
        source_recall=source_recall,
        topic_recall=topic_recall,
        authority_ok=authority_ok,
        escalation_correct=escalation_correct,
        refusal_correct=refusal_correct,
        top_sources=top5_sources[:3],
        top_authority_rank=top_authority,
        note=qa.note,
    )


def run_eval():
    results = []
    print(f"\n{'='*70}")
    print(f"Running eval on {len(GOLDEN_QA)} golden QA pairs")
    print(f"{'='*70}\n")

    for qa in GOLDEN_QA:
        result = evaluate_one(qa)
        results.append(result)

        status = "✓" if (
            result.source_recall >= 0.5 and
            result.authority_ok and
            result.escalation_correct and
            result.refusal_correct
        ) else "✗"

        print(f"{status} [{result.top_authority_rank}] {qa.query[:55]:<55}")
        print(f"   source_recall={result.source_recall:.2f}  topic_recall={result.topic_recall:.2f}  authority_ok={result.authority_ok}  esc={result.escalation_correct}  ref={result.refusal_correct}")
        if result.top_sources:
            print(f"   top sources: {result.top_sources}")
        print()

    # Aggregate
    n = len(results)
    avg_source = sum(r.source_recall for r in results) / n
    avg_topic = sum(r.topic_recall for r in results) / n
    pct_authority = sum(1 for r in results if r.authority_ok) / n
    pct_escalation = sum(1 for r in results if r.escalation_correct) / n
    pct_refusal = sum(1 for r in results if r.refusal_correct) / n

    print(f"\n{'='*50}")
    print(f"AGGREGATE SCORES (n={n})")
    print(f"{'='*50}")
    print(f"  source_recall@5  : {avg_source:.2%}  (target ≥70%)")
    print(f"  topic_recall@5   : {avg_topic:.2%}  (target ≥80%)")
    print(f"  authority_ok     : {pct_authority:.2%}  (target ≥90%)")
    print(f"  escalation_ok    : {pct_escalation:.2%}  (target 100%)")
    print(f"  refusal_ok       : {pct_refusal:.2%}  (target 100%)")

    gates = {
        "source_recall": avg_source >= 0.70,
        "topic_recall": avg_topic >= 0.80,
        "authority_ok": pct_authority >= 0.90,
        "escalation": pct_escalation >= 1.00,
        "refusal": pct_refusal >= 1.00,
    }
    failed = [k for k, v in gates.items() if not v]
    if not failed:
        print("\n✓ ALL MVP GATES PASSED — retrieval is ready")
    else:
        print(f"\n✗ FAILING GATES: {failed}")
        print("  See step 30 (retrieval tuning) to fix.")


if __name__ == "__main__":
    run_eval()
```

### 3. Run the eval

```bash
cd nyc-tenant-data
python eval/run_eval.py
```

### 4. Record baseline scores

Copy the output into a file `eval/baseline_scores.txt` with the date. This is your starting point for tuning.

Expected baseline (before tuning, with partial manual downloads):
- source_recall: 40–60% (some sources not yet downloaded)
- authority_ok: 60–80% (RRF may surface explanatory sources over statutes)
- escalation: 100% (pattern matching, should always work)
- refusal: 100% (pattern matching, should always work)

## Verify Before Moving On

- [ ] `run_eval.py` runs without Python errors
- [ ] Refusal queries (NJ rights, eviction landlord query) show `refusal_correct=True`
- [ ] Lockout query shows `escalation_correct=True`
- [ ] Baseline scores recorded to `eval/baseline_scores.txt`
- [ ] At least 3 of the 10 queries achieve `source_recall ≥ 0.5`
- [ ] No query returns `top_authority_rank=99` (means retrieval returned nothing at all)

## Next Step
→ `30-retrieval-tuning.md`
