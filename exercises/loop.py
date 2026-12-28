"""Exercise 8. An agent without a framework: the loop, one tool, one limit.

    python -m exercises.loop "How often does autovacuum wake up by default?"
"""
import json
import sys

import httpx

from docs_agent.agent import search_docs

URL = "http://localhost:12434/engines/llama.cpp/v1/chat/completions"
TOOLS = {"search_docs": search_docs}
DESCRIBED = [{"type": "function", "function": {
    "name": "search_docs", "description": search_docs.__doc__,
    "parameters": {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}}}]


def agent(question: str, max_steps: int = 5) -> str:
    history = [{"role": "system", "content": "Answer from the PostgreSQL manual. Search before you answer. "
                                             "Cite the section in square brackets."},
               {"role": "user", "content": question}]
    for step in range(max_steps):
        reply = httpx.post(URL, timeout=600, json={
            "model": "ai/gemma4:e2b-qat", "messages": history, "tools": DESCRIBED}).raise_for_status().json()
        message = reply["choices"][0]["message"]
        history.append(message)
        if not message.get("tool_calls"):
            return message["content"]
        for call in message["tool_calls"]:
            name = call["function"]["name"]
            print(f"step {step + 1}: {name} {call['function']['arguments']}", file=sys.stderr)
            try:                                   # the model may invent a tool or send bad arguments
                result = TOOLS[name](**json.loads(call["function"]["arguments"]))
            except (KeyError, TypeError, json.JSONDecodeError) as error:
                result = f"That call failed: {error!r}. The tools are {list(TOOLS)}."
            history.append({"role": "tool", "tool_call_id": call["id"], "content": json.dumps(result)})
    return "I stopped after too many steps."


if __name__ == "__main__":
    print(agent(sys.argv[1]))
