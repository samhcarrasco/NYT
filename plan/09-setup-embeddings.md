# Step 09 — Set Up Embeddings (sentence-transformers + sqlite-vec)

## Goal
Install `sentence-transformers`, test that `sqlite-vec` loads correctly on Windows, embed all chunks, and populate the `chunk_embeddings` virtual table.

## Prerequisites
- Step 08 complete (all chunks in DB, 700–1000 total expected)
- Python environment with pip

## ⚠️ Critical: Test sqlite-vec FIRST

Before writing any embedding code, confirm sqlite-vec loads on your machine. If it fails, the fallback is chromadb (see bottom of this file).

### 1. Download sqlite-vec for Windows

Go to: https://github.com/asg017/sqlite-vec/releases

Download the latest release asset for Windows x64. It will be named something like:
`sqlite-vec-0.x.x-loadable-windows-x86_64.zip`

Extract the `vec0.dll` file. Place it at:
```
nyc-tenant-data/pipeline/vec0.dll
```

### 2. Test the extension loads

```python
# Run this in a Python REPL before writing anything else
import sqlite3
from pathlib import Path

dll = Path("nyc-tenant-data/pipeline/vec0.dll")
conn = sqlite3.connect(":memory:")
conn.enable_load_extension(True)
conn.load_extension(str(dll.resolve()))

# Should not raise an exception
result = conn.execute("SELECT vec_version()").fetchone()
print("sqlite-vec version:", result[0])
conn.close()
```

If this prints a version number: proceed. If it raises: go to the Fallback section at the bottom.

### 3. Create the embeddings table

Add to `create_db.py` or run manually:

```python
import sqlite3
from pathlib import Path

DB_PATH = Path("nyc-tenant-data/processed/tenant_rights.db")
DLL_PATH = Path("nyc-tenant-data/pipeline/vec0.dll")

conn = sqlite3.connect(DB_PATH)
conn.enable_load_extension(True)
conn.load_extension(str(DLL_PATH.resolve()))

conn.execute("""
    CREATE VIRTUAL TABLE IF NOT EXISTS chunk_embeddings USING vec0(
        chunk_id  INTEGER PRIMARY KEY,
        embedding FLOAT[384]
    )
""")
conn.commit()
conn.close()
print("chunk_embeddings table created")
```

### 4. Install sentence-transformers

```bash
pip install sentence-transformers
```

This will also install torch. On CPU it takes a few minutes to download.

### 5. Create `nyc-tenant-data/pipeline/embedder.py`

```python
import sqlite3
import numpy as np
from pathlib import Path
from typing import Optional

DLL_PATH = Path(__file__).parent / "vec0.dll"
DB_PATH = Path(__file__).parent.parent / "processed" / "tenant_rights.db"

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EMBED_DIM = 384
BATCH_SIZE = 64

_model = None

def load_model(model_name: str = MODEL_NAME):
    """Load and cache the embedding model (3-8s on first call)."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        print(f"Loading embedding model: {model_name}...")
        _model = SentenceTransformer(model_name)
        print("Model loaded.")
    return _model

def embed(texts: list[str], model_name: str = MODEL_NAME) -> np.ndarray:
    """Embed a list of texts. Returns float32 array of shape (N, EMBED_DIM)."""
    model = load_model(model_name)
    vectors = model.encode(texts, batch_size=BATCH_SIZE, show_progress_bar=len(texts) > 100)
    return vectors.astype(np.float32)

def embed_all_chunks():
    """Embed all chunks that haven't been embedded yet and insert into chunk_embeddings."""
    conn = sqlite3.connect(DB_PATH)
    conn.enable_load_extension(True)
    conn.load_extension(str(DLL_PATH.resolve()))

    # Get unembedded chunks
    rows = conn.execute("""
        SELECT chunk_id, chunk_text FROM chunks
        WHERE embedded_at IS NULL
        ORDER BY chunk_id
    """).fetchall()

    if not rows:
        print("All chunks already embedded.")
        conn.close()
        return

    chunk_ids = [r[0] for r in rows]
    texts = [r[1] for r in rows]
    print(f"Embedding {len(texts)} chunks...")

    vectors = embed(texts)

    print("Inserting into chunk_embeddings...")
    for i, (cid, vec) in enumerate(zip(chunk_ids, vectors)):
        conn.execute(
            "INSERT OR REPLACE INTO chunk_embeddings(chunk_id, embedding) VALUES (?, ?)",
            [cid, vec.tobytes()]
        )
        if (i + 1) % 100 == 0:
            conn.commit()
            print(f"  {i+1}/{len(chunk_ids)}")

    # Mark as embedded
    conn.executemany(
        "UPDATE chunks SET embedded_at=datetime('now') WHERE chunk_id=?",
        [(cid,) for cid in chunk_ids]
    )
    conn.commit()

    total = conn.execute("SELECT count(*) FROM chunk_embeddings").fetchone()[0]
    conn.close()
    print(f"Done. chunk_embeddings total: {total}")

if __name__ == "__main__":
    embed_all_chunks()
```

### 6. Run the embedder

```bash
cd nyc-tenant-data/pipeline
python embedder.py
```

This will take 2–10 minutes on CPU for ~800 chunks.

### 7. Verify a vector search works

```python
import sqlite3, numpy as np
from pathlib import Path
from embedder import embed, DLL_PATH, DB_PATH

conn = sqlite3.connect(DB_PATH)
conn.enable_load_extension(True)
conn.load_extension(str(DLL_PATH.resolve()))

q = "landlord must return security deposit"
vec = embed([q])[0]

results = conn.execute("""
    SELECT c.source_id, c.heading_path, c.chunk_text,
           vec_distance_cosine(e.embedding, ?) AS dist
    FROM chunk_embeddings e
    JOIN chunks c ON c.chunk_id = e.chunk_id
    ORDER BY dist ASC
    LIMIT 5
""", [vec.tobytes()]).fetchall()

for r in results:
    print(f"dist={r[3]:.4f} | {r[0]} | {r[1]}")
    print(f"  {r[2][:100]}...")
    print()

conn.close()
```

---

## Fallback: chromadb instead of sqlite-vec

If `vec0.dll` fails to load on your Windows machine, use chromadb:

```bash
pip install chromadb
```

Create a `VectorStore` wrapper in `embedder.py`:

```python
import chromadb
CHROMA_PATH = Path(__file__).parent.parent / "processed" / "chroma"

def get_chroma():
    client = chromadb.PersistentClient(path=str(CHROMA_PATH))
    return client.get_or_create_collection("chunks", metadata={"hnsw:space": "cosine"})
```

The retrieval queries in step 10 will need to call `collection.query()` instead of the sqlite-vec SQL. The rest of the schema (chunks, FTS5, etc.) is unchanged.

---

## Verify Before Moving On

- [ ] `sqlite3.connect(...); conn.load_extension("vec0.dll")` does NOT raise an error
- [ ] `SELECT vec_version()` returns a version string
- [ ] `chunk_embeddings` table exists: `sqlite3 processed/tenant_rights.db ".tables"` shows it
- [ ] `embedder.py` completes without errors
- [ ] `SELECT count(*) FROM chunk_embeddings` equals `SELECT count(*) FROM chunks WHERE embedded_at IS NOT NULL`
- [ ] Manual vector search (step 7 above) returns results where the top result is clearly relevant to "security deposit"

## Next Step
→ `10-retriever-vector-and-fts.md`
