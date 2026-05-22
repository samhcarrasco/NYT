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
    source_recall: float        # fraction of expected sources in top-5
    topic_recall: float         # fraction of expected topics in top-5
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

        status = "PASS" if (
            result.source_recall >= 0.5 and
            result.authority_ok and
            result.escalation_correct and
            result.refusal_correct
        ) else "FAIL"

        print(f"{status} [{result.top_authority_rank}] {qa.query[:55]:<55}")
        print(f"   source_recall={result.source_recall:.2f}  topic_recall={result.topic_recall:.2f}  authority_ok={result.authority_ok}  esc={result.escalation_correct}  ref={result.refusal_correct}")
        if result.top_sources:
            print(f"   top sources: {result.top_sources}")
        print()

    n = len(results)
    avg_source = sum(r.source_recall for r in results) / n
    avg_topic = sum(r.topic_recall for r in results) / n
    pct_authority = sum(1 for r in results if r.authority_ok) / n
    pct_escalation = sum(1 for r in results if r.escalation_correct) / n
    pct_refusal = sum(1 for r in results if r.refusal_correct) / n

    print(f"\n{'='*50}")
    print(f"AGGREGATE SCORES (n={n})")
    print(f"{'='*50}")
    print(f"  source_recall@5  : {avg_source:.2%}  (target >=70%)")
    print(f"  topic_recall@5   : {avg_topic:.2%}  (target >=80%)")
    print(f"  authority_ok     : {pct_authority:.2%}  (target >=90%)")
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
        print("\n[OK] ALL MVP GATES PASSED -- retrieval is ready")
    else:
        print(f"\n[FAIL] FAILING GATES: {failed}")
        print("  See step 30 (retrieval tuning) to fix.")

    return results


if __name__ == "__main__":
    run_eval()
