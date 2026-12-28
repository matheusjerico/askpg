"""Solutions to the ADK exercises that need code. Try them first.

    pytest exercises/test_adk_solutions.py
"""
from google.adk import Context, Event, Workflow
from google.adk.events.request_input import RequestInput

LIMIT = 2


def at_most_two_searches(tool, args, tool_context):
    """Exercise 5. A before_tool_callback: returning a value replaces the call."""
    if tool.name != "search_docs":
        return None
    used = tool_context.state.get("temp:searches", 0)
    if used == LIMIT:
        return {"error": f"You already searched {LIMIT} times. Answer with what you have."}
    tool_context.state["temp:searches"] = used + 1
    return None


RISKY = ("DROP ", "TRUNCATE", "VACUUM FULL")


def risk(ctx: Context, node_input: str) -> Event:
    """Exercise 7. Does the answer recommend something that locks or destroys a table?"""
    route = "ASK" if any(word in node_input for word in RISKY) else "SEND"
    return Event(output=node_input, route=route, state={"draft": node_input})


def ask_a_person(node_input: str):
    yield RequestInput(message=f"Send this answer? {node_input}")


def after_the_person(ctx: Context, node_input) -> Event:
    approved = str(node_input).strip().lower() in ("yes", "y")
    return Event(message=ctx.state["draft"] if approved else "A person will answer this one.")


def send(node_input: str) -> Event:
    return Event(message=node_input)


def with_approval(writer) -> Workflow:
    return Workflow(name="careful", edges=[
        ("START", writer, risk),
        (risk, {"ASK": ask_a_person, "SEND": send}),
        (ask_a_person, after_the_person)])
