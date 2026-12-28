"""Score every search method on the answerable questions.

    python -m evals.retrieval                 all four methods
    python -m evals.retrieval dense hybrid    only these

hit@k   share of questions with a right section among the first k chunks
MRR     1 / position of the first right chunk, averaged over the questions (0 past 10)
"""
import json
import statistics
import sys
import time
from pathlib import Path

from askpg.db import connect
from askpg.search import METHODS

DEPTH = 10
RESULTS = Path("data/retrieval_results.json")


def questions() -> list[dict]:
    rows = [json.loads(line) for line in Path("data/questions.jsonl").open()]
    return [r for r in rows if r["sections"]]


def first_right(hits, gold: list[str]) -> int | None:
    """Position of the first chunk that comes from a right section, counting from 1."""
    return next((n for n, hit in enumerate(hits, 1) if hit.section in gold), None)


def main(names: list[str]) -> None:
    results, asked = {}, questions()
    with connect() as conn:
        for name in names:
            METHODS[name](conn, "warm up", DEPTH)       # do not time the model being loaded
            for q in asked:
                started = time.perf_counter()
                hits = METHODS[name](conn, q["question"], DEPTH)
                results[name, q["id"]] = (first_right(hits, q["sections"]), time.perf_counter() - started)

    print(f"{'method':<10} {'hit@1':>6} {'hit@5':>6} {'hit@10':>6} {'MRR':>6} {'p50 ms':>8} {'p95 ms':>8}")
    for name in names:
        ranks = [results[name, q["id"]][0] for q in asked]
        times = sorted(results[name, q["id"]][1] * 1000 for q in asked)
        hit = [sum(r is not None and r <= k for r in ranks) / len(ranks) for k in (1, 5, 10)]
        mrr = statistics.mean(1 / r if r else 0 for r in ranks)
        print(f"{name:<10} {hit[0]:>6.0%} {hit[1]:>6.0%} {hit[2]:>6.0%} {mrr:>6.2f} "
              f"{statistics.median(times):>8.0f} {times[int(len(times) * 0.95)]:>8.0f}")

    print("\nposition of the first right chunk, question by question ('-' = not in the first 10)")
    print("id    " + " ".join(f"{name:>9}" for name in names))
    for q in asked:
        print(f"{q['id']:<5} " + " ".join(f"{results[name, q['id']][0] or '-':>9}" for name in names)
              + f"  {q['question'][:70]}")
    saved = json.loads(RESULTS.read_text()) if RESULTS.exists() else {}
    for name in names:
        saved[name] = {q["id"]: results[name, q["id"]][0] for q in asked}
    RESULTS.write_text(json.dumps(saved, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:] or list(METHODS))
