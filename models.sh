#!/usr/bin/env bash
# Download the three open models and set how they run. Run it again after the runner restarts:
# the settings live in its memory, the downloads do not.
set -euo pipefail
docker model pull ai/embeddinggemma:300M-Q8_0
docker model pull ai/qwen3-reranker:0.6B
docker model pull ai/gemma4:e2b-qat
# The default physical batch is 512 tokens. One longer chunk is enough to get a 500 error.
docker model configure --mode embedding --context-size 8192 ai/embeddinggemma:300M-Q8_0 -- --batch-size 2048 --ubatch-size 2048
docker model configure --mode reranking --context-size 8192 ai/qwen3-reranker:0.6B -- --batch-size 2048 --ubatch-size 2048
docker model configure --mode completion --context-size 16384 ai/gemma4:e2b-qat -- --parallel 1
