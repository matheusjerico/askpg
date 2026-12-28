# askpg

An assistant that answers questions about PostgreSQL 16 from its manual, and a test for every part of it.
Three articles go with this code: RAG (askpg/, evals/), agents in ADK (docs_agent/, evals/) and MCP (docs_mcp/).

    git clone https://github.com/matheusjerico/askpg.git && cd askpg
    python3.13 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    docker compose up -d
    ./models.sh                                # Docker Model Runner, about 5 GB of models
    python -m askpg.ingest                     # vectors for data/corpus.jsonl
    python -m evals.retrieval dense ts_rank bm25 hybrid_ts hybrid
    export PYTHONPATH=.                        # so that the adk command finds these packages
    adk web .
    python -m evals.answers --agent solo --every 2      # also: --agent graph, or no --agent for the team
    python -m evals.checker
    python -m docs_mcp.dev_token keys
    pytest

`data/corpus.jsonl` comes from the PostgreSQL manual (see data/LICENSE-PostgreSQL.txt). To rebuild it from
the HTML pages: `python -m askpg.build_corpus path/to/postgresql/html`.

`exercises/` holds the solutions that need code, with their tests. Try the exercises first.

`deploy.sh` and `cleanup.sh` use Google Cloud and cost money. Their author has not run them.
Never commit `.dev/`: it holds the signing key that stands in for an authorization server.
