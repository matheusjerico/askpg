import pytest
from google.adk.agents import LlmAgent
from google.adk.runners import InMemoryRunner
from google.genai import types

from .adk_solutions import at_most_two_searches, with_approval
from .fake import Scripted


async def test_the_third_search_is_refused():
    ran = []

    def search_docs(question: str) -> str:
        ran.append(question)
        return "nothing useful"

    model = Scripted(replies=[("search_docs", {"question": q}) for q in "abc"] + ["done"])
    agent = LlmAgent(name="a", model=model, tools=[search_docs], before_tool_callback=at_most_two_searches)
    runner = InMemoryRunner(agent=agent, app_name="t")
    session = await runner.session_service.create_session(app_name="t", user_id="u")
    results = []
    async for event in runner.run_async(user_id="u", session_id=session.id, new_message=types.UserContent("?")):
        results += [r.response for r in event.get_function_responses()]
    assert ran == ["a", "b"]
    assert "already searched" in results[2]["error"]


@pytest.mark.parametrize("reply, expected", [("yes", "Run VACUUM FULL."), ("no", "A person will answer this one.")])
async def test_a_risky_answer_waits_for_a_person(reply, expected):
    writer = LlmAgent(name="writer", model=Scripted(replies=["Run VACUUM FULL."]), mode="single_turn", instruction="x")
    runner = InMemoryRunner(node=with_approval(writer), app_name="t")
    session = await runner.session_service.create_session(app_name="t", user_id="u")

    async def turn(message):
        said, waiting = [], None
        async for event in runner.run_async(user_id="u", session_id=session.id, new_message=message):
            for call in event.get_function_calls():
                waiting = call
            if event.author == "careful" and event.content and event.content.parts[0].text:
                said.append(event.content.parts[0].text)
        return said, waiting

    said, waiting = await turn(types.UserContent("how do I shrink my table?"))
    assert said == [] and waiting is not None            # nothing was sent yet
    answer = types.Part(function_response=types.FunctionResponse(
        id=waiting.id, name=waiting.name, response={"result": reply}))
    said, _ = await turn(types.Content(role="user", parts=[answer]))
    assert said == [expected]
