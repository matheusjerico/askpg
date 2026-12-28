"""Make the chunks table match data/corpus.jsonl. Safe to stop and run again.

Only new or changed chunks are embedded, and chunks that left the file are deleted.

    python -m askpg.ingest
"""
import json
import time
from pathlib import Path

import numpy as np

from .db import connect
from .models import EMBED_MODEL, embed

BATCH = 32


def main() -> None:
    chunks = [json.loads(line) for line in Path("data/corpus.jsonl").open()]
    with connect() as conn:
        others = conn.execute("SELECT DISTINCT embedded_by FROM chunks WHERE embedded_by <> %s",
                              (EMBED_MODEL,)).fetchall()
        if others:
            raise SystemExit(f"The table holds vectors from {others[0][0]}. Vectors from two models "
                             "cannot be compared. TRUNCATE chunks before you switch.")
        loaded = {row[0]: row[1:] for row in conn.execute("SELECT id, heading, body FROM chunks")}
        todo = [c for c in chunks if loaded.get(c["id"]) != (c["heading"], c["text"])]
        gone = list(loaded.keys() - {c["id"] for c in chunks})
        conn.execute("DELETE FROM chunks WHERE id = ANY(%s)", (gone,))
        print(f"{len(chunks) - len(todo)} up to date, {len(gone)} deleted, "
              f"{len(todo)} to embed with {EMBED_MODEL}")
        started = time.time()
        for start in range(0, len(todo), BATCH):
            batch = todo[start:start + BATCH]
            vectors = embed([c["text"] for c in batch], titles=[c["heading"] for c in batch])
            with conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO chunks (id, section, heading, body, embedded_by, embedding) "
                    "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (id) DO UPDATE SET "
                    "heading = excluded.heading, body = excluded.body, embedding = excluded.embedding",
                    [(c["id"], c["section"], c["heading"], c["text"], EMBED_MODEL, np.array(v))
                     for c, v in zip(batch, vectors)])
            print(f"\r{start + len(batch)}/{len(todo)}  {time.time() - started:.0f}s", end="", flush=True)
        print()
        conn.execute("REFRESH MATERIALIZED VIEW postings")
        conn.execute("ANALYZE")


if __name__ == "__main__":
    main()
