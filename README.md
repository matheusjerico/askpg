# askpg

An assistant that answers questions about PostgreSQL 16 from its manual, with a test for every part of it.

It is the project behind three articles. You can use each part without the others, as long as the database is loaded.

| Part | What it does | Code |
|---|---|---|
| Search (RAG) | Finds passages of the manual with vectors, BM25, both fused, and a reranker | `askpg/`, `evals/` |
| Agents (ADK) | Answers with one agent, with a team of three, or with a graph that always checks the answer | `docs_agent/`, `evals/` |
| Server (MCP) | Publishes the search to other applications, with signed tokens and a permission per tool | `docs_mcp/` |

- [What you need](#what-you-need)
- [Set up](#set-up)
- [Search](#search)
- [Agents](#agents)
- [MCP server](#mcp-server)
- [Tests](#tests)
- [Settings](#settings)
- [Folders](#folders)
- [Google Cloud](#google-cloud)
- [Security](#security)
- [The manual](#the-manual)

## What you need

- Python 3.13
- Docker with [Model Runner](https://docs.docker.com/ai/model-runner/)
- About 10 GB of disk. The models take 5 of them

Everything runs on your machine with open models. You don't need an API key.

## Set up

```bash
git clone https://github.com/matheusjerico/askpg.git && cd askpg
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
docker compose up -d
docker desktop enable model-runner --tcp 12434    # Docker Desktop only
./models.sh                                       # downloads and configures the three models
python -m askpg.ingest                            # makes a vector for each passage of the manual
```

`askpg.ingest` skips what is already loaded, so you can stop it and run it again. Run `./models.sh` again whenever Model Runner restarts, because its settings are kept in memory.

## Search

```bash
python -m evals.retrieval dense ts_rank bm25 hybrid_ts hybrid    # score each method on 30 questions
python -m evals.retrieval reranked                               # slow without a GPU
python -m evals.compare dense hybrid                             # questions gained and lost
python -m evals.ann                                              # what a vector index costs in accuracy
```

## Agents

```bash
export PYTHONPATH=.                                  # so that the adk command finds these packages
adk run docs_agent "How often does autovacuum wake up by default?"
adk web .                                            # the same agent, with every call on screen
```

Score the three designs on the same questions:

```bash
python -m evals.answers --agent solo --every 2       # one agent
python -m evals.answers --every 2                    # the team of three
python -m evals.answers --agent graph --every 2      # the graph
python -m evals.checker                              # test the checker by itself
```

## MCP server

Create the database user of the server, which can read the manual and add a row to one table. Then make a pair of development keys and start it:

```bash
docker compose exec -T db psql -U askpg askpg -v server_password=local-only -f - < roles.sql
python -m docs_mcp.dev_token keys
export ASKPG_DSN=postgresql://askpg_server:local-only@localhost:5433/askpg
python -m docs_mcp.server                            # http://localhost:8080/mcp
```

Call it from a second terminal:

```bash
source .venv/bin/activate
ASKPG_TOKEN=$(python -m docs_mcp.dev_token docs:read) python demo_client.py
```

| Tool | Scopes it needs |
|---|---|
| `search_docs` | `docs:read` |
| `read_section` | `docs:read` |
| `report_gap` | `docs:read` and `docs:feedback` |

## Tests

| Command | Needs |
|---|---|
| `pytest tests/test_units.py` | Nothing running |
| `pytest tests/test_graph.py` | Nothing running. A fake model answers |
| `pytest tests/test_mcp_auth.py` | The database, loaded |
| `pytest tests/test_mcp_input.py` | The database, loaded |
| `pytest exercises/test_adk_solutions.py` | Nothing running. A fake model answers |
| `pytest exercises/test_mcp_solutions.py` | Nothing running |

`pytest` alone runs the four files in `tests/`. Run the tests in a terminal where `ASKPG_DSN` is not set, because one of them deletes the row it wrote and the server's user is not allowed to.

## Settings

All of them are environment variables. The defaults work on your machine.

| Variable | What it changes | Default |
|---|---|---|
| `ASKPG_DSN` | Database address | The database in `compose.yaml` |
| `ASKPG_SEARCH` | Search used by the agents and the server | `hybrid` |
| `ASKPG_BACKEND` | `local` or `google` models | `local` |
| `ASKPG_MODEL` | Model that the agents use | `ai/gemma4:e2b-qat` |
| `ASKPG_LOCAL_URL` | Address of Model Runner, for the search models | `http://localhost:12434/engines/llama.cpp` |
| `ASKPG_MCP_URL` | Makes the agents get their tools from an MCP server | Not set |
| `ASKPG_TOKEN` | Token that the agents and `demo_client.py` send to that server | Not set |
| `ASKPG_RESOURCE` | Public address of the MCP server, checked in every token | `http://localhost:8080/mcp` |
| `ASKPG_ISSUER` | Who has to have issued the token | `http://localhost:9000` |
| `ASKPG_JWKS` | File with the public keys of the issuer | `.dev/jwks.json` |

## Folders

```text
askpg/        database, models, search methods and the script that loads the manual
docs_agent/   the team (agent.py), the single agent (solo.py) and the graph (graph.py)
docs_mcp/     the MCP server, its token checks and the masking of personal data
evals/        the scripts that score the search and the answers
exercises/    solutions to the exercises that need code, with their tests
tests/        unit tests, the graph with a fake model, and access to the server
data/         the manual in passages, and the test questions
```

Try the exercises before you open `exercises/`.

## Google Cloud

`deploy.sh` puts the server on Cloud Run and `cleanup.sh` deletes what it made. They cost money and have not been run yet, so read each one and paste it block by block, in a project made only for this.

## Security

- `.dev/` holds the private key that signs the development tokens. Git ignores it. Never commit it or copy it to a server.
- `docs_mcp/dev_token.py` stands in for an authorization server on your laptop. Use a real one for anything other people can reach.
- `local-only` is the password of the local database, which listens only on `127.0.0.1`. Choose another before you expose it.
- `report_gap` masks emails, CPF numbers, IP addresses and phone numbers before it stores a question. It misses names and street addresses.
- The server has no limit of calls per user. `exercises/mcp_solutions.py` has a simple one.

## The manual

`data/corpus.jsonl` comes from the PostgreSQL 16 documentation, used under the [PostgreSQL License](data/LICENSE-PostgreSQL.txt). To rebuild it from the HTML pages:

```bash
python -m askpg.build_corpus path/to/postgresql/html
```
