"""Who checks the checker? Six drafts with a known verdict, three of them wrong.

    python -m evals.checker
"""
import asyncio
import json
import uuid

from google.adk.agents import LlmAgent
from google.adk.runners import InMemoryRunner
from google.genai import types

from docs_agent.agent import checker

NAPTIME = "runtime-config-autovacuum#guc-autovacuum-naptime"
DEADLOCK = "runtime-config-locks#guc-deadlock-timeout"
WAL = "runtime-config-wal#guc-wal-level"
DRAFTS = [
    (True, "What is the default of autovacuum_naptime?", f"The default is one minute [{NAPTIME}]."),
    (False, "What is the default of autovacuum_naptime?", f"The default is five minutes [{NAPTIME}]."),
    (True, "What is the default of deadlock_timeout?", f"The default is one second [{DEADLOCK}]."),
    (False, "What is the default of deadlock_timeout?", f"The default is ten seconds [{DEADLOCK}]."),
    (True, "Which wal_level does logical decoding need?", f"It needs wal_level set to logical [{WAL}]."),
    (False, "Which wal_level does logical decoding need?", f"wal_level = minimal is enough [{WAL}]."),
]


async def verdict(question: str, draft: str) -> tuple[bool, bool]:
    """(what the checker decided, whether it opened the section before deciding)"""
    alone = LlmAgent(name="checker_alone", model=checker.model, instruction=checker.instruction,
                     output_schema=checker.output_schema, tools=checker.tools)
    runner = InMemoryRunner(agent=alone, app_name=f"checker-{uuid.uuid4().hex[:6]}")
    session = await runner.session_service.create_session(app_name=runner.app_name, user_id="eval")
    message = types.Content(role="user", parts=[types.Part(text=json.dumps({"question": question, "draft": draft}))])
    opened, text = False, "{}"
    async for event in runner.run_async(user_id="eval", session_id=session.id, new_message=message):
        opened |= any(call.name == "read_section" for call in event.get_function_calls())
        if event.is_final_response() and event.content:
            text = "".join(p.text or "" for p in event.content.parts if not p.thought) or text
    return json.loads(text)["supported"], opened


async def main() -> None:
    right = 0
    for expected, question, draft in DRAFTS:
        supported, opened = await verdict(question, draft)
        right += supported == expected
        print(f"{'ok' if supported == expected else 'NO'}  said supported={supported!s:<5} opened the section={opened!s:<5}  {draft}",
              flush=True)
    print(f"{right}/{len(DRAFTS)} verdicts right")


if __name__ == "__main__":
    asyncio.run(main())
