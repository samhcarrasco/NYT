import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "processed" / "tenant_rights.db"
SCHEMA_PATH = Path(__file__).parent / "schema.sql"


def create_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA_PATH.read_text())
    conn.execute("INSERT OR IGNORE INTO schema_version VALUES (1, datetime('now'))")
    conn.commit()
    conn.close()
    print(f"DB created at {DB_PATH}")

    conn = sqlite3.connect(DB_PATH)
    tables = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
    ).fetchall()
    print("Tables:", [t[0] for t in tables])
    conn.close()


if __name__ == "__main__":
    create_db()
