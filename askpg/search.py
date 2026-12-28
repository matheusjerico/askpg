"""Six ways to search the same table, from one ranking to the full pipeline."""
import os
from dataclasses import dataclass

import numpy as np
import psycopg

from .models import embed, rerank

POOL = 50           # how deep each first-stage search looks
RERANK_TOP = 20     # how many fused candidates the reranker reads
RRF_K = 60          # how much a first place is worth over a tenth place


@dataclass(frozen=True)
class Hit:
    id: str
    section: str
    heading: str
    body: str
    score: float


def dense(conn: psycopg.Connection, query: str, k: int = 5) -> list[Hit]:
    """Nearest vectors by cosine distance. No vector index yet, so this is exact."""
    vector = np.array(embed([query], query=True)[0])
    rows = conn.execute(
        "SELECT id, section, heading, body, 1 - (embedding <=> %(v)s) "
        "FROM chunks ORDER BY embedding <=> %(v)s LIMIT %(k)s", {"v": vector, "k": k})
    return [Hit(*row) for row in rows]


def ts_rank(conn: psycopg.Connection, query: str, k: int = 5) -> list[Hit]:
    """PostgreSQL's own ranking: counts matching words, and treats rare and common words alike."""
    rows = conn.execute(
        "WITH q AS (SELECT replace(plainto_tsquery('english', %(q)s)::text, '&', '|')::tsquery AS any_word) "
        "SELECT id, section, heading, body, ts_rank(fts, any_word, 1) AS score "
        "FROM chunks, q WHERE fts @@ any_word ORDER BY score DESC, id LIMIT %(k)s", {"q": query, "k": k})
    return [Hit(*row) for row in rows]


BM25 = """
WITH n AS (SELECT count(*)::float AS chunks, avg(length(fts))::float AS avg_words FROM chunks),
scored AS (
    SELECT p.id, sum(
        ln(1 + (n.chunks - p.chunks_with_word + 0.5) / (p.chunks_with_word + 0.5))    -- rare words weigh more
        * p.times * 2.2 / (p.times + 1.2 * (0.25 + 0.75 * p.chunk_words / n.avg_words))  -- repeats help less and less
    ) AS score
    FROM postings p, n
    WHERE p.lexeme = ANY (tsvector_to_array(to_tsvector('english', %(q)s)))
    GROUP BY p.id ORDER BY score DESC, p.id LIMIT %(k)s)
SELECT c.id, c.section, c.heading, c.body, s.score
FROM scored s JOIN chunks c USING (id) ORDER BY s.score DESC, c.id"""


def bm25(conn: psycopg.Connection, query: str, k: int = 5) -> list[Hit]:
    """The usual keyword ranking (k1 = 1.2, b = 0.75), written in SQL so you can read every part."""
    return [Hit(*row) for row in conn.execute(BM25, {"q": query, "k": k})]


def fuse(rankings: list[list[Hit]], k: int) -> list[Hit]:
    """Reciprocal rank fusion: add 1 / (60 + rank) for every list a chunk appears in."""
    points: dict[str, float] = {}
    hits: dict[str, Hit] = {}
    for ranking in rankings:
        for rank, hit in enumerate(ranking, start=1):
            points[hit.id] = points.get(hit.id, 0.0) + 1 / (RRF_K + rank)
            hits[hit.id] = hit
    best = sorted(points, key=lambda i: (-points[i], i))[:k]
    return [Hit(**{**hits[i].__dict__, "score": points[i]}) for i in best]


def hybrid_ts(conn: psycopg.Connection, query: str, k: int = 5) -> list[Hit]:
    """The first version of hybrid, kept so that you can see what a weak second list does."""
    return fuse([dense(conn, query, POOL), ts_rank(conn, query, POOL)], k)


def hybrid(conn: psycopg.Connection, query: str, k: int = 5) -> list[Hit]:
    return fuse([dense(conn, query, POOL), bm25(conn, query, POOL)], k)


def reranked(conn: psycopg.Connection, query: str, k: int = 5) -> list[Hit]:
    """Let a cross-encoder read the question next to each of the best fused candidates."""
    candidates = hybrid(conn, query, RERANK_TOP)
    scores = rerank(query, [f"{h.heading}\n{h.body}" for h in candidates])
    order = sorted(zip(candidates, scores), key=lambda pair: -pair[1])[:k]
    return [Hit(**{**hit.__dict__, "score": score}) for hit, score in order]


METHODS = {"dense": dense, "ts_rank": ts_rank, "bm25": bm25, "hybrid_ts": hybrid_ts,
           "hybrid": hybrid, "reranked": reranked}


def search(conn: psycopg.Connection, query: str, k: int = 5) -> list[Hit]:
    """What the agent and the MCP server call. Change ASKPG_SEARCH once your numbers justify it."""
    return METHODS[os.environ.get("ASKPG_SEARCH", "hybrid")](conn, query, k)
