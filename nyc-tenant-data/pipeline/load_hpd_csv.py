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
    conn.execute("DELETE FROM hpd_violations")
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
                conn.executemany(
                    "INSERT OR IGNORE INTO hpd_violations VALUES (?,?,?,?,?,?,?,?,?,?,?)", batch)
                inserted += len(batch)
                batch = []
                if inserted % 50000 == 0:
                    print(f"  violations: {inserted:,} rows...")
                    conn.commit()

    if batch:
        conn.executemany(
            "INSERT OR IGNORE INTO hpd_violations VALUES (?,?,?,?,?,?,?,?,?,?,?)", batch)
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
            batch.append((
                row.get("complaint_id", ""),
                row.get("bbl", ""),
                row.get("house_number", "").strip().upper(),
                row.get("street_name", "").strip().upper(),
                row.get("post_code", ""),
                row.get("major_category", ""),
                row.get("minor_category", ""),
                row.get("status_description", ""),
                row.get("received_date", ""),
            ))
            if len(batch) >= BATCH_SIZE:
                conn.executemany(
                    "INSERT OR IGNORE INTO hpd_complaints VALUES (?,?,?,?,?,?,?,?,?)", batch)
                inserted += len(batch)
                batch = []
                if inserted % 50000 == 0:
                    print(f"  complaints: {inserted:,} rows...")
                    conn.commit()

    if batch:
        conn.executemany(
            "INSERT OR IGNORE INTO hpd_complaints VALUES (?,?,?,?,?,?,?,?,?)", batch)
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
                conn.executemany(
                    "INSERT OR IGNORE INTO hpd_registrations VALUES (?,?,?,?,?,?,?)", batch)
                inserted += len(batch)
                batch = []
                conn.commit()

    if batch:
        conn.executemany(
            "INSERT OR IGNORE INTO hpd_registrations VALUES (?,?,?,?,?,?,?)", batch)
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
