"""Is the second method really better, or did a few questions fall its way?

    python -m evals.compare dense reranked
"""
import json
import sys
from math import comb

from .retrieval import RESULTS


def sign_test(wins: int, losses: int) -> float:
    """Chance of a split at least this uneven if both methods were equally good."""
    n = wins + losses
    if n == 0:
        return 1.0
    tail = sum(comb(n, i) for i in range(max(wins, losses), n + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def main(before: str, after: str, k: int = 5) -> None:
    saved = json.loads(RESULTS.read_text())
    found = {name: {i for i, rank in saved[name].items() if rank and rank <= k} for name in (before, after)}
    gained, lost = found[after] - found[before], found[before] - found[after]
    print(f"{before} {len(found[before])}/{len(saved[before])}  ->  {after} {len(found[after])}/{len(saved[after])}"
          f"   (hit@{k})")
    print(f"gained {sorted(gained)}\nlost   {sorted(lost)}")
    print(f"sign test p = {sign_test(len(gained), len(lost)):.2f}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
