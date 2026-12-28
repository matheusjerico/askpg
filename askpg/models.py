"""The two model calls that search needs: embed() and rerank().

ASKPG_BACKEND=local   open models served by Docker Model Runner (default)
ASKPG_BACKEND=google  gemini-embedding-2 and the ranking API on Google Cloud (not run by the author)
"""
import os
from concurrent.futures import ThreadPoolExecutor

import httpx

BACKEND = os.environ.get("ASKPG_BACKEND", "local")
LOCAL_URL = os.environ.get("ASKPG_LOCAL_URL", "http://localhost:12434/engines/llama.cpp")
LOCAL_EMBED = "ai/embeddinggemma:300M-Q8_0"
LOCAL_RERANK = "ai/qwen3-reranker:0.6B"
GOOGLE_EMBED = "gemini-embedding-2"
GOOGLE_RERANK = "semantic-ranker-default-005"
EMBED_MODEL = GOOGLE_EMBED if BACKEND == "google" else LOCAL_EMBED

_http = httpx.Client(timeout=300)


def embed(texts: list[str], *, query: bool = False, titles: list[str] | None = None) -> list[list[float]]:
    """Return one 768-number vector per text. Queries and documents are written differently.

    EmbeddingGemma and gemini-embedding-2 document the same two prompt formats, so one path serves both.
    """
    if query:
        inputs = [f"task: search result | query: {t}" for t in texts]
    else:
        inputs = [f"title: {title} | text: {t}" for title, t in zip(titles or ["none"] * len(texts), texts)]
    if BACKEND == "google":
        return _embed_google(inputs)
    reply = _http.post(f"{LOCAL_URL}/v1/embeddings", json={"model": LOCAL_EMBED, "input": inputs})
    reply.raise_for_status()
    return [row["embedding"] for row in sorted(reply.json()["data"], key=lambda r: r["index"])]


def rerank(query: str, documents: list[str]) -> list[float]:
    """Return one relevance score per document, in the order given."""
    if BACKEND == "google":
        return _rerank_google(query, documents)
    reply = _http.post(f"{LOCAL_URL}/rerank",
                       json={"model": LOCAL_RERANK, "query": query, "documents": documents})
    reply.raise_for_status()
    scores = [0.0] * len(documents)
    for row in reply.json()["results"]:
        scores[row["index"]] = row["relevance_score"]
    return scores


def _embed_google(inputs: list[str]) -> list[list[float]]:
    from google import genai
    from google.genai import types

    client = genai.Client(vertexai=True, project=os.environ["GOOGLE_CLOUD_PROJECT"],
                          location=os.environ.get("GOOGLE_CLOUD_LOCATION", "global"))
    config = types.EmbedContentConfig(output_dimensionality=768)

    def one(text: str) -> list[float]:      # several parts in one request would become one vector
        return client.models.embed_content(model=GOOGLE_EMBED, contents=text, config=config).embeddings[0].values

    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(one, inputs))


def _rerank_google(query, documents):
    import google.auth
    from google.auth.transport.requests import AuthorizedSession

    project = os.environ["GOOGLE_CLOUD_PROJECT"]
    credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    reply = AuthorizedSession(credentials).post(
        f"https://discoveryengine.googleapis.com/v1/projects/{project}/locations/global/"
        "rankingConfigs/default_ranking_config:rank",
        headers={"X-Goog-User-Project": project},
        json={"model": GOOGLE_RERANK, "query": query,
              "records": [{"id": str(i), "content": d} for i, d in enumerate(documents)]})
    reply.raise_for_status()
    scores = [0.0] * len(documents)
    for row in reply.json()["records"]:
        scores[int(row["id"])] = row["score"]
    return scores
