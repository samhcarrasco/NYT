# Step 03 — Populate Sources Table from sources.yml

## Goal
Read `sources.yml` and insert all source entries into the `sources` table, including computed `authority_rank` and metadata from any existing `.meta.yml` sidecar files.

## Prerequisites
- Step 02 complete (DB exists with schema)

## Instructions

### 1. Create `nyc-tenant-data/pipeline/populate_sources.py`

```python
import sqlite3
import yaml
from pathlib import Path
from datetime import datetime

DB_PATH = Path(__file__).parent.parent / "processed" / "tenant_rights.db"
SOURCES_YML = Path(__file__).parent.parent / "sources.yml"
RAW_DIR = Path(__file__).parent.parent / "raw"

AUTHORITY_RANK = {
    "primary_law":    1,
    "regulation":     2,
    "agency_guidance": 3,
    "explanatory":    4,
    "dataset":        5,
}

def load_meta(source_id: str, source_type: str) -> dict:
    """Load sidecar .meta.yml if it exists, else return empty dict."""
    meta_path = RAW_DIR / source_type / f"{source_id}.meta.yml"
    if meta_path.exists():
        with open(meta_path) as f:
            return yaml.safe_load(f) or {}
    return {}

def populate_sources():
    with open(SOURCES_YML) as f:
        sources = yaml.safe_load(f)

    conn = sqlite3.connect(DB_PATH)
    inserted = 0
    skipped = 0

    for src in sources:
        source_id = src["id"]
        source_type = src["type"]
        authority_level = src.get("authority_level", "explanatory")
        authority_rank = AUTHORITY_RANK.get(authority_level, 4)
        is_manual = 1 if src.get("manual") else 0

        meta = load_meta(source_id, source_type)

        try:
            conn.execute("""
                INSERT OR IGNORE INTO sources
                    (source_id, source_type, jurisdiction, topic, authority_level,
                     authority_rank, url, downloaded_at, sha256, bytes, is_manual)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                source_id,
                source_type,
                src.get("jurisdiction", ""),
                src.get("topic", ""),
                authority_level,
                authority_rank,
                src.get("url", ""),
                meta.get("downloaded_at"),
                meta.get("sha256"),
                meta.get("bytes"),
                is_manual,
            ))
            inserted += 1
        except Exception as e:
            print(f"ERROR inserting {source_id}: {e}")
            skipped += 1

    conn.commit()

    # Verify
    rows = conn.execute("""
        SELECT authority_level, authority_rank, count(*) as n
        FROM sources
        GROUP BY authority_level
        ORDER BY authority_rank
    """).fetchall()

    print(f"\nInserted: {inserted}  Skipped/errors: {skipped}")
    print("\nSources by authority level:")
    for row in rows:
        print(f"  rank {row[1]} | {row[0]:<20} | {row[2]} sources")

    manual_count = conn.execute("SELECT count(*) FROM sources WHERE is_manual=1").fetchone()[0]
    total = conn.execute("SELECT count(*) FROM sources").fetchone()[0]
    print(f"\nTotal: {total}  Manual: {manual_count}  Auto: {total - manual_count}")
    conn.close()

if __name__ == "__main__":
    populate_sources()
```

### 2. Run it

```bash
cd nyc-tenant-data/pipeline
python populate_sources.py
```

### 3. Spot-check in SQLite

```bash
sqlite3 ../processed/tenant_rights.db "SELECT source_id, authority_rank, is_manual FROM sources WHERE authority_level='primary_law' LIMIT 10"
```

## Verify Before Moving On

- [ ] Total source count = the number of entries in sources.yml (check with `SELECT count(*) FROM sources`)
- [ ] At least 1 row with `authority_rank=1` (primary_law)
- [ ] `is_manual=1` on sources that have `manual: true` in sources.yml
- [ ] `downloaded_at` is populated for sources that have `.meta.yml` sidecar files
- [ ] No Python errors during insert

## Next Step
→ `04-parse-pdf-documents.md`
