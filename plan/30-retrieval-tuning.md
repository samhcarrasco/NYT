# Step 30 — Retrieval Tuning

## Goal
Use the eval suite from step 29 to tune RRF k, authority multipliers, and embedding model. Reach all MVP gate targets before building distribution.

## Prerequisites
- Step 29 complete (eval suite running, baseline scores recorded)

## Instructions

### 1. Tune RRF k parameter

The `RRF_K = 60` constant controls how sensitive RRF is to top-rank results. Lower k = more sensitive to top results; higher k = flatter weighting.

Create `eval/tune_rrf_k.py`:

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "pipeline"))

import retriever
from golden_qa import GOLDEN_QA
from run_eval import evaluate_one

K_VALUES = [20, 40, 60, 80, 120]

for k in K_VALUES:
    retriever.RRF_K = k
    results = [evaluate_one(qa) for qa in GOLDEN_QA]
    n = len(results)
    avg_source = sum(r.source_recall for r in results) / n
    avg_topic = sum(r.topic_recall for r in results) / n
    pct_authority = sum(1 for r in results if r.authority_ok) / n
    print(f"k={k:3d}  source_recall={avg_source:.2%}  topic_recall={avg_topic:.2%}  authority_ok={pct_authority:.2%}")
```

```bash
python eval/tune_rrf_k.py
```

Pick the k that maximizes `authority_ok` without dropping `source_recall`. Update `RRF_K` in `retriever.py`.

### 2. Tune authority multipliers

Create `eval/tune_authority.py`:

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "pipeline"))

import retriever
from golden_qa import GOLDEN_QA
from run_eval import evaluate_one

# Try different boost levels for primary_law
PRIMARY_LAW_BOOSTS = [1.10, 1.25, 1.40, 1.60]

for boost in PRIMARY_LAW_BOOSTS:
    retriever.AUTHORITY_MULTIPLIER[1] = boost
    results = [evaluate_one(qa) for qa in GOLDEN_QA]
    n = len(results)
    pct_authority = sum(1 for r in results if r.authority_ok) / n
    avg_source = sum(r.source_recall for r in results) / n
    print(f"primary_law_boost={boost:.2f}  authority_ok={pct_authority:.2%}  source_recall={avg_source:.2%}")

# Reset
retriever.AUTHORITY_MULTIPLIER[1] = 1.25
```

```bash
python eval/tune_authority.py
```

### 3. Try a better embedding model

`all-MiniLM-L6-v2` is fast but not the best at legal domain text. Try `nomic-embed-text-v1.5` (same 384 dimensions, better performance on long texts):

```bash
pip install nomic
```

Create `eval/compare_models.py`:

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / "pipeline"))

import embedder
from golden_qa import GOLDEN_QA
from run_eval import evaluate_one

MODELS = [
    "sentence-transformers/all-MiniLM-L6-v2",
    "nomic-ai/nomic-embed-text-v1.5",
    "sentence-transformers/all-mpnet-base-v2",  # 768-dim, will need schema change
]

# Only test same-dimension models to avoid schema change
for model in MODELS[:2]:
    print(f"\nModel: {model}")
    embedder._model = None  # reset cached model
    # Re-embed all chunks (this takes time!)
    # embedder.embed_all_chunks() — uncomment to actually re-embed

    # For quick comparison: just test query embedding quality
    from retriever import retrieve_vector
    import retriever
    retriever._embed_model_name = model

    results = [evaluate_one(qa) for qa in GOLDEN_QA if not qa.should_refuse]
    n = len(results)
    avg_source = sum(r.source_recall for r in results) / n
    print(f"  source_recall@5: {avg_source:.2%}")
```

**Note:** Switching embedding models requires re-embedding all chunks (`python embedder.py` after clearing `embedded_at`). Only do this if `all-MiniLM-L6-v2` scores are clearly below target.

To re-embed with new model:
```python
# In a Python REPL:
import sqlite3
conn = sqlite3.connect("processed/tenant_rights.db")
conn.execute("UPDATE chunks SET embedded_at=NULL")
conn.execute("DELETE FROM chunk_embeddings")
conn.commit()
conn.close()
# Then run: python pipeline/embedder.py
```

### 4. Check for missing sources causing failures

For each failing query, check if the expected source is actually in the DB:

```python
import sqlite3
conn = sqlite3.connect("processed/tenant_rights.db")

missing_sources = ["ny_rpl_235b", "ny_gol_7_108", "ny_rpapl_768", "ny_rpapl_article_7",
                   "nyc_hpd_heat_hot_water", "nycourts_nonpayment_answer"]

for sid in missing_sources:
    count = conn.execute("SELECT count(*) FROM chunks WHERE source_id=?", [sid]).fetchone()[0]
    print(f"{sid}: {count} chunks")
```

If a source has 0 chunks but the file exists, re-run `ingest_all.py --force` targeting that source. If the file doesn't exist, it needs to be downloaded (step 08).

### 5. Run final eval after all tuning

```bash
python eval/run_eval.py
```

Record final scores to `eval/tuned_scores.txt`.

## MVP Gate Targets (must pass all before step 31)

| Metric | Target |
|---|---|
| source_recall@5 | ≥ 70% |
| topic_recall@5 | ≥ 80% |
| authority_ok | ≥ 90% |
| escalation_correct | 100% |
| refusal_correct | 100% |

If you can't reach 70% source_recall: the expected sources aren't downloaded yet. Download them (step 08) then re-run.

If authority_ok < 90%: increase `AUTHORITY_MULTIPLIER[1]` (primary_law boost) in `retriever.py`.

If escalation_correct < 100%: a pattern isn't matching. Test `check_escalation("My landlord changed my locks")` in a REPL, debug the regex.

## Verify Before Moving On

- [ ] `tune_rrf_k.py` output saved — optimal k identified and updated in `retriever.py`
- [ ] `tune_authority.py` output saved — optimal primary_law boost updated
- [ ] Final `run_eval.py` passes all 5 MVP gates
- [ ] `eval/tuned_scores.txt` exists with final numbers and date
- [ ] Escalation patterns match all 3 trigger types manually tested in REPL
- [ ] Refusal patterns match both landlord query and NJ query

## Next Step
→ `31-first-run-experience.md`
