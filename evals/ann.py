"""What does an HNSW index cost in accuracy, and what happens when you filter?

    python -m evals.ann
"""
import statistics
import time

import numpy as np

from askpg.db import connect
from askpg.models import embed

from .retrieval import questions


def run(conn, sql, vector):
    started = time.perf_counter()
    ids = [row[0] for row in conn.execute(sql, (vector,))]
    return ids, (time.perf_counter() - started) * 1000


def main() -> None:
    vectors = [np.array(v) for v in embed([q["question"] for q in questions()], query=True)]
    with connect() as conn:
        conn.execute("CREATE TEMP TABLE ann AS SELECT id, section, embedding FROM chunks")
        exact = [run(conn, "SELECT id FROM ann ORDER BY embedding <=> %s LIMIT 20", v) for v in vectors]
        print(f"exact scan        recall 1.000   median {statistics.median(ms for _, ms in exact):.1f} ms")
        conn.execute("CREATE INDEX ON ann USING hnsw (embedding vector_cosine_ops)")
        conn.execute("SET enable_seqscan = off")
        for ef in (20, 40, 100):
            conn.execute(f"SET hnsw.ef_search = {ef}")
            found = [run(conn, "SELECT id FROM ann ORDER BY embedding <=> %s LIMIT 20", v) for v in vectors]
            recall = statistics.mean(len(set(a) & set(b)) / 20 for (a, _), (b, _) in zip(found, exact))
            print(f"ef_search = {ef:<4}  recall {recall:.3f}   median {statistics.median(ms for _, ms in found):.1f} ms")
        conn.execute("SET hnsw.ef_search = 40")
        for mode in ("off", "strict_order"):
            conn.execute(f"SET hnsw.iterative_scan = {mode}")
            counts = [len(run(conn, "SELECT id FROM ann WHERE section LIKE 'runtime-config-wal%%' "
                                    "ORDER BY embedding <=> %s LIMIT 10", v)[0]) for v in vectors]
            print(f"filtered, iterative_scan = {mode:<12}  asked for 10 rows, "
                  f"got {statistics.median(counts):.0f} (median), {min(counts)} (worst)")


if __name__ == "__main__":
    main()
