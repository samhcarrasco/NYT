# Step 07 — Ingest All Documents + Load HPD CSV Data

## Goal
Write the `ingest_all.py` orchestrator that runs parse + chunk for all document types. Also load the HPD CSV datasets into SQLite lookup tables (not into the vector index).

## Prerequisites
- Steps 04–06 complete (parsers and chunker working)
- Step 03 complete (sources table populated)

## Instructions

### 1. Create `nyc-tenant-data/pipeline/ingest_all.py`

```python
import sqlite3
from pathlib import Path
from detect import detect_file_type
from parser_pdf import parse_pdf
from parser_html import parse_html
from chunker import chunk_parse_result, insert_chunks

RAW_DIR = Path(__file__).parent.parent / "raw"
DB_PATH = Path(__file__).parent.parent / "processed" / "tenant_rights.db"

def get_source_meta(conn, source_id):
    row = conn.execute("""
        SELECT authority_level, authority_rank, jurisdiction, topic
        FROM sources WHERE source_id = ?
    """, [source_id]).fetchone()
    if not row:
        return None
    return {"authority_level": row[0], "authority_rank": row[1],
            "jurisdiction": row[2], "topic": row[3]}

def ingest_all(force=False):
    conn = sqlite3.connect(DB_PATH)
    summary = {"ok": [], "skip": [], "error": []}

    all_files = (
        list((RAW_DIR / "html").iterdir()) +
        list((RAW_DIR / "pdf").iterdir())
    )

    for f in sorted(all_files):
        if f.suffix == ".yml" or not f.is_file():
            continue

        source_id = f.stem
        actual_type = detect_file_type(f)

        # Skip CSV files here (handled separately)
        if actual_type == "csv":
            continue

        meta = get_source_meta(conn, source_id)
        if not meta:
            summary["skip"].append(source_id)
            continue

        # Check if already ingested
        if not force:
            existing = conn.execute(
                "SELECT count(*) FROM chunks WHERE source_id=?", [source_id]
            ).fetchone()[0]
            if existing > 0:
                print(f"  -- {source_id} ({existing} chunks, skipping)")
                summary["skip"].append(source_id)
                continue

        try:
            if actual_type == "pdf":
                result = parse_pdf(source_id, f)
            else:
                result = parse_html(source_id, f)

            chunks = chunk_parse_result(result, meta)
            n = insert_chunks(chunks, meta)

            conn.execute("""
                UPDATE sources SET parse_status='ok', parsed_at=datetime('now') WHERE source_id=?
            """, [source_id])
            conn.commit()

            print(f"  OK  [{actual_type}] {source_id}: {n} chunks")
            summary["ok"].append(source_id)
        except Exception as e:
            conn.execute("""
                UPDATE sources SET parse_status='error', parse_error=? WHERE source_id=?
            """, [str(e), source_id])
            conn.commit()
            print(f"  ERR {source_id}: {e}")
            summary["error"].append(source_id)

    total = conn.execute("SELECT count(*) FROM chunks").fetchone()[0]
    conn.close()

    print(f"\n{'='*50}")
    print(f"Ingested: {len(summary['ok'])}  Skipped: {len(summary['skip'])}  Errors: {len(summary['error'])}")
    print(f"Total chunks in DB: {total}")
    if summary["error"]:
        print(f"Error sources: {summary['error']}")
    return total

if __name__ == "__main__":
    import sys
    force = "--force" in sys.argv
    ingest_all(force=force)
```

### 2. Create `nyc-tenant-data/pipeline/load_hpd_csv.py`

This loads the 3 HPD CSV files into SQLite lookup tables. Uses chunked inserts to handle the large file sizes (30MB+).

```python
import csv
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "processed" / "tenant_rights.db"
RAW_CSV = Path(__file__).parent.parent / "raw" / "csv"

BATCH_SIZE = 5000

def load_violations():
    path = RAW_CSV / "hpd_housing_violations.csv"
    if not path.exists():
        print(f"SKIP: {path} not found")
        return 0

    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM hpd_violations")  # replace on reload
    conn.commit()

    inserted = 0
    batch = []

    with open(path, encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for row in reader:
            batch.append((
                row.get("violationid", ""),
                row.get("bbl", ""),
                row.get("housenumber", "").strip().upper(),
                row.get("streetname", "").strip().upper(),
                row.get("zip", ""),
                row.get("apartment", ""),
                row.get("class", ""),
                row.get("inspectiondate", ""),
                row.get("novdescription", ""),
                row.get("currentstatus", ""),
                row.get("rentimpairing", ""),
            ))
            if len(batch) >= BATCH_SIZE:
                conn.executemany("""
                    INSERT OR IGNORE INTO hpd_violations VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """, batch)
                inserted += len(batch)
                batch = []
                if inserted % 50000 == 0:
                    print(f"  violations: {inserted:,} rows...")
                    conn.commit()

    if batch:
        conn.executemany("INSERT OR IGNORE INTO hpd_violations VALUES (?,?,?,?,?,?,?,?,?,?,?)", batch)
        inserted += len(batch)

    conn.commit()
    conn.close()
    print(f"  violations: {inserted:,} total rows loaded")
    return inserted

def load_complaints():
    path = RAW_CSV / "hpd_complaints_problems.csv"
    if not path.exists():
        print(f"SKIP: {path} not found")
        return 0

    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM hpd_complaints")
    conn.commit()

    inserted = 0
    batch = []

    with open(path, encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for row in reader:
            cid = row.get("complaint_id") or row.get("complaintid", "")
            batch.append((
                cid,
                row.get("bbl", ""),
                row.get("house_number", row.get("housenumber", "")).strip().upper(),
                row.get("street_name", row.get("streetname", "")).strip().upper(),
                row.get("post_code", row.get("zip", "")),
                row.get("major_category", ""),
                row.get("minor_category", ""),
                row.get("status_description", ""),
                row.get("received_date", ""),
            ))
            if len(batch) >= BATCH_SIZE:
                conn.executemany("""
                    INSERT OR IGNORE INTO hpd_complaints VALUES (?,?,?,?,?,?,?,?,?)
                """, batch)
                inserted += len(batch)
                batch = []
                if inserted % 50000 == 0:
                    print(f"  complaints: {inserted:,} rows...")
                    conn.commit()

    if batch:
        conn.executemany("INSERT OR IGNORE INTO hpd_complaints VALUES (?,?,?,?,?,?,?,?,?)", batch)
        inserted += len(batch)

    conn.commit()
    conn.close()
    print(f"  complaints: {inserted:,} total rows loaded")
    return inserted

def load_registrations():
    path = RAW_CSV / "hpd_multiple_dwelling_registrations.csv"
    if not path.exists():
        print(f"SKIP: {path} not found")
        return 0

    conn = sqlite3.connect(DB_PATH)
    conn.execute("DELETE FROM hpd_registrations")
    conn.commit()

    inserted = 0
    batch = []

    with open(path, encoding="utf-8", errors="replace") as f:
        reader = csv.DictReader(f)
        for row in reader:
            batch.append((
                row.get("registrationid", ""),
                row.get("bbl", ""),
                row.get("housenumber", "").strip().upper(),
                row.get("streetname", "").strip().upper(),
                row.get("zip", ""),
                row.get("lastregistrationdate", ""),
                row.get("registrationenddate", ""),
            ))
            if len(batch) >= BATCH_SIZE:
                conn.executemany("""
                    INSERT OR IGNORE INTO hpd_registrations VALUES (?,?,?,?,?,?,?)
                """, batch)
                inserted += len(batch)
                batch = []
                conn.commit()

    if batch:
        conn.executemany("INSERT OR IGNORE INTO hpd_registrations VALUES (?,?,?,?,?,?,?)", batch)
        inserted += len(batch)

    conn.commit()
    conn.close()
    print(f"  registrations: {inserted:,} total rows loaded")
    return inserted

if __name__ == "__main__":
    print("Loading HPD violations...")
    load_violations()
    print("Loading HPD complaints...")
    load_complaints()
    print("Loading HPD registrations...")
    load_registrations()
    print("Done.")
```

### 3. Run both scripts

```bash
cd nyc-tenant-data/pipeline
python ingest_all.py
python load_hpd_csv.py   # this will take a few minutes for the large CSVs
```

### 4. Check CSV column names match

The CSV column names may differ slightly from what's in `load_hpd_csv.py`. Before running, check:
```bash
head -1 ../raw/csv/hpd_housing_violations.csv
head -1 ../raw/csv/hpd_complaints_problems.csv
head -1 ../raw/csv/hpd_multiple_dwelling_registrations.csv
```
Adjust the `row.get()` keys in `load_hpd_csv.py` to match the actual headers.

## Verify Before Moving On

- [ ] `ingest_all.py` shows 0 errors (or explains why)
- [ ] `SELECT count(*) FROM chunks` is 600–900+
- [ ] `SELECT parse_status, count(*) FROM sources GROUP BY parse_status` shows mostly 'ok'
- [ ] `load_hpd_csv.py` loads violations, complaints, registrations without Python errors
- [ ] `SELECT count(*) FROM hpd_violations` > 10,000 rows
- [ ] `SELECT count(*) FROM hpd_complaints` > 10,000 rows
- [ ] Quick address test: `SELECT novdescription, class FROM hpd_violations WHERE streetname LIKE 'MAIN%' LIMIT 5` returns rows

## Next Step
→ `08-manual-downloads.md`
