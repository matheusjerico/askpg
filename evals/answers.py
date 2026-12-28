"""Ask the whole assistant and score its answers without another model as the judge.

    python -m evals.answers                      the coordinator and its two subagents, all 36 questions
    python -m evals.answers --agent solo         one agent without subagents
    python -m evals.answers --agent graph        the order and the check written in code
    python -m evals.answers --every 2            every second question
    python -m evals.answers p02 x01              only these

correct   every required fact appears in the answer (a regular expression per fact)
cited     at least one citation points at a right section
invented  a cited section that does not exist in the manual
checked   the draft was compared with the manual before it became the answer
refused   the fixed sentence, on the questions the manual cannot answer
"""
import argparse
import asyncio
import json
import re
import statistics
import time
import uuid
from pathlib import Path

from google.adk.runners import InMemoryRunner
from google.genai import types

from askpg.db import connect
from docs_agent.agent import NOT_FOUND, root_agent
from docs_agent.graph import CITATION, graph_agent
from docs_agent.solo import solo_agent

AGENTS = {"team": root_agent, "solo": solo_agent, "graph": graph_agent}
# US dollars per million tokens: input, output. Vertex AI list prices, global endpoint.
PRICES = {"gemini-3.5-flash-lite": (0.30, 2.50), "gemini-3.8-flash (2027)": (1.50, 7.50)}


async def ask(runner: InMemoryRunner, name: str, question: str) -> dict:
    session = await runner.session_service.create_session(app_name=runner.app_name, user_id="eval")
    run = {"answer": "", "calls": [], "tokens_in": 0, "tokens_out": 0, "model_calls": 0}
    started = time.perf_counter()
    message = types.Content(role="user", parts=[types.Part(text=question)])
    async for event in runner.run_async(user_id="eval", session_id=session.id, new_message=message):
        run["calls"] += [call.name for call in event.get_function_calls()]
        if event.node_info and "/verify@" in event.node_info.path:
            run["calls"].append("verify")
        if event.usage_metadata:
            run["model_calls"] += 1
            run["tokens_in"] += event.usage_metadata.prompt_token_count or 0
            run["tokens_out"] += (event.usage_metadata.candidates_token_count or 0) + (
                event.usage_metadata.thoughts_token_count or 0)
        if event.author == name and event.is_final_response() and event.content:
            run["answer"] = "".join(p.text or "" for p in event.content.parts if not p.thought).strip()
    run["seconds"] = round(time.perf_counter() - started, 1)
    return run


def grade(question: dict, run: dict, real_sections: set[str]) -> dict:
    cited = set(CITATION.findall(run["answer"]))
    refused = NOT_FOUND.lower().rstrip(".") in run["answer"].lower()
    return {
        "refused": refused,
        "correct": refused if not question["sections"] else not refused and all(
            re.search(fact, run["answer"], re.IGNORECASE) for fact in question["facts"]),
        "cited": bool(cited & set(question["sections"])),
        "invented": sorted(cited - real_sections),
        "checked": bool({"checker", "verify"} & set(run["calls"])),
    }


def report(rows: list[dict]) -> None:
    known = [r for r in rows if r["kind"] != "unanswerable"]
    unknown = [r for r in rows if r["kind"] == "unanswerable"]
    share = lambda items, key: f"{sum(bool(r[key]) for r in items)}/{len(items)}"
    print(f"\nanswerable     correct {share(known, 'correct')}   right section cited {share(known, 'cited')}"
          f"   wrongly refused {share(known, 'refused')}   checked {share(known, 'checked')}")
    print(f"unanswerable   refused {share(unknown, 'refused')}")
    print(f"answers with an invented section: {sum(bool(r['invented']) for r in rows)}")
    middle = lambda key: statistics.median(r[key] for r in rows)
    print(f"per question (median): {middle('model_calls'):.0f} model calls, {middle('tokens_in'):.0f} tokens in, "
          f"{middle('tokens_out'):.0f} out, {middle('seconds'):.0f} s")
    for model, (price_in, price_out) in PRICES.items():
        cost = statistics.mean(r["tokens_in"] * price_in + r["tokens_out"] * price_out for r in rows) / 1e6
        print(f"the same tokens at {model} prices: ${cost * 1000:.2f} per 1,000 questions")


async def main(args: argparse.Namespace) -> None:
    questions = [json.loads(line) for line in Path("data/questions.jsonl").open()][::args.every]
    questions = [q for q in questions if not args.ids or q["id"] in args.ids]
    results = Path(f"data/answers_{args.agent}_results.json")
    with connect() as conn:
        real_sections = {row[0] for row in conn.execute("SELECT DISTINCT section FROM chunks")}
    agent = AGENTS[args.agent]
    kind = "node" if args.agent == "graph" else "agent"
    runner = InMemoryRunner(**{kind: agent}, app_name=f"eval-{uuid.uuid4().hex[:6]}")
    rows = []
    for q in questions:
        try:
            run = await ask(runner, agent.name, q["question"])
        except Exception as error:          # one crash should not lose the other 35 results
            run = {"answer": f"ERROR {type(error).__name__}: {error}", "calls": [], "tokens_in": 0,
                   "tokens_out": 0, "model_calls": 0, "seconds": 0}
        rows.append({"id": q["id"], "kind": q["kind"], **run, **grade(q, run, real_sections)})
        r = rows[-1]
        print(f"{r['id']} {'ok ' if r['correct'] else 'NO '} cited={r['cited']!s:<5} {r['seconds']:>5}s "
              f"{'>'.join(r['calls'])}\n     {r['answer'][:160]!r}", flush=True)
        results.write_text(json.dumps(rows, indent=1))
    report(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--agent", choices=AGENTS, default="team")
    parser.add_argument("--every", type=int, default=1)
    asyncio.run(main(parser.parse_args()))
