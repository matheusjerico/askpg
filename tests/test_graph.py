"""The order of the graph, tested with a fake model. No tokens, no database, a fraction of a second."""
import pytest
from google.adk.models import BaseLlm, LlmResponse
from google.adk.runners import InMemoryRunner
from google.genai import types

from docs_agent import graph
from docs_agent.agent import NOT_FOUND

SECTION = "runtime-config-autovacuum#guc-autovacuum-naptime"
GOOD = f"The default is 1min [{SECTION}]."
WRONG_NUMBER = f"The default is 5min [{SECTION}]."
WRONG_SECTION = "The default is 1min [made#up]."


class Scripted(BaseLlm):
    """Replies with the next line of a script."""
    model: str = "scripted"
    replies: list[str]

    async def generate_content_async(self, llm_request, stream=False):
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=self.replies.pop(0))]))


async def ask(monkeypatch, *replies):
    model = Scripted(replies=list(replies))
    monkeypatch.setattr(graph, "search_docs", lambda question: [
        {"section": SECTION, "heading": "autovacuum_naptime", "text": "The default is one minute (1min)."}])
    runner = InMemoryRunner(node=graph.assistant(model), app_name="test")
    session = await runner.session_service.create_session(app_name="test", user_id="u")
    answer = ""
    async for event in runner.run_async(user_id="u", session_id=session.id, new_message=types.UserContent("naptime?")):
        if event.author == "askpg_graph" and event.content:
            answer = event.content.parts[0].text
    return answer, len(model.replies)


@pytest.mark.parametrize("replies, answer, unused", [
    ([GOOD, "never used"], GOOD, 1),
    ([WRONG_NUMBER, GOOD], GOOD, 0),
    ([WRONG_SECTION, GOOD], GOOD, 0),
    ([WRONG_NUMBER, WRONG_NUMBER, "never used"], NOT_FOUND, 1),
    ([NOT_FOUND, "never used"], NOT_FOUND, 1),
])
async def test_every_draft_is_checked(monkeypatch, replies, answer, unused):
    assert await ask(monkeypatch, *replies) == (answer, unused)
