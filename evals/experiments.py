"""The experiments behind the RAG exercises. Try each one yourself before you run this file.

    python -m evals.experiments
"""
import statistics

import numpy as np

from askpg.db import connect
from askpg.models import embed
from askpg.search import BM25, Hit, bm25, dense

from .retrieval import first_right, questions


def score(name, lists, asked):
    ranks = [first_right(hits[:10], q["sections"]) for hits, q in zip(lists, asked)]
    hit5 = sum(r is not None and r <= 5 for r in ranks)
    print(f"{name:<34} hit@5 {hit5}/{len(asked)}   MRR {statistics.mean(1 / r if r else 0 for r in ranks):.2f}")


def weighted(rankings, weights, constant):
    points, hits = {}, {}
    for ranking, weight in zip(rankings, weights):
        for rank, hit in enumerate(ranking, 1):
            points[hit.id] = points.get(hit.id, 0) + weight / (constant + rank)
            hits[hit.id] = hit
    return [hits[i] for i in sorted(points, key=lambda i: (-points[i], i))]


with connect() as conn:
    asked = questions()
    vectors = [dense(conn, q["question"], 50) for q in asked]
    words = [bm25(conn, q["question"], 50) for q in asked]
    score("vectors", vectors, asked)
    score("BM25", words, asked)
    for constant in (1, 10, 60, 1000):
        score(f"fusion, constant {constant}", [weighted(p, (1, 1), constant) for p in zip(vectors, words)], asked)
    for weight in (2, 3):
        score(f"fusion, vectors count {weight} times",
              [weighted(p, (weight, 1), 60) for p in zip(vectors, words)], asked)

    wrong = []
    for q in asked:                     # the question gets the prompt meant for documents
        vector = np.array(embed([q["question"]])[0])
        wrong.append([Hit(*row) for row in conn.execute(
            "SELECT id, section, heading, body, 0 FROM chunks ORDER BY embedding <=> %s LIMIT 10", (vector,))])
    score("vectors, wrong prompt", wrong, asked)

    unstemmed = BM25.replace("to_tsvector('english'", "to_tsvector('simple'")
    score("BM25, question not stemmed", [
        [Hit(*row) for row in conn.execute(unstemmed, {"q": q["question"], "k": 10})] for q in asked], asked)

    # permissions: one page belongs to the group "dba", and a reader outside it must never get it
    with conn.transaction(force_rollback=True):      # leave the table as it was
        conn.execute("ALTER TABLE chunks ADD COLUMN groups text[] NOT NULL DEFAULT '{everyone}'")
        conn.execute("UPDATE chunks SET groups = '{dba}' WHERE section LIKE 'routine-vacuuming%%'")
        vector = np.array(embed(["When does autovacuum run?"], query=True)[0])
        for groups in (["everyone", "dba"], ["everyone"]):
            rows = conn.execute("SELECT section FROM chunks WHERE groups && %s ORDER BY embedding <=> %s LIMIT 5",
                                (groups, vector)).fetchall()
            print(groups, "sees the vacuuming page:", any(r[0].startswith("routine-vacuuming") for r in rows))
