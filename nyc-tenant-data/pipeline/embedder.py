import sqlite3
import numpy as np
from pathlib import Path

DLL_PATH = Path(__file__).parent / "vec0.dll"
DB_PATH = Path(__file__).parent.parent / "processed" / "tenant_rights.db"

MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
EMBED_DIM = 384
BATCH_SIZE = 64

_model = None


def _connect():
    conn = sqlite3.connect(DB_PATH)
    conn.enable_load_extension(True)
    conn.load_extension(str(DLL_PATH.resolve()))
    return conn


def _ensure_table(conn):
    conn.execute("""
        CREATE VIRTUAL TABLE IF NOT EXISTS chunk_embeddings USING vec0(
            chunk_id  INTEGER PRIMARY KEY,
            embedding FLOAT[384]
        )
    """)
    conn.commit()


def load_model(model_name: str = MODEL_NAME):
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        print(f"Loading model: {model_name} ...")
        _model = SentenceTransformer(model_name)
        print("Model ready.")
    return _model


def embed(texts: list[str], model_name: str = MODEL_NAME) -> np.ndarray:
    model = load_model(model_name)
    vecs = model.encode(texts, batch_size=BATCH_SIZE, show_progress_bar=len(texts) > 100)
    return vecs.astype(np.float32)


def embed_all_chunks():
    conn = _connect()
    _ensure_table(conn)

    rows = conn.execute("""
        SELECT chunk_id, chunk_text FROM chunks
        WHERE embedded_at IS NULL
        ORDER BY chunk_id
    """).fetchall()

    if not rows:
        total = conn.execute("SELECT count(*) FROM chunk_embeddings").fetchone()[0]
        print(f"All chunks already embedded ({total} total).")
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
            [cid, vec.tobytes()],
        )
        if (i + 1) % 200 == 0:
            conn.commit()
            print(f"  {i + 1}/{len(chunk_ids)}")

    conn.executemany(
        "UPDATE chunks SET embedded_at=datetime('now') WHERE chunk_id=?",
        [(cid,) for cid in chunk_ids],
    )
    conn.commit()

    total = conn.execute("SELECT count(*) FROM chunk_embeddings").fetchone()[0]
    conn.close()
    print(f"Done. chunk_embeddings rows: {total}")


if __name__ == "__main__":
    embed_all_chunks()
