import pytest
from starlette.testclient import TestClient

from docs_mcp import auth, server
from exercises import mcp_solutions
from tests.test_mcp_auth import PUBLIC, call, token


@pytest.fixture()
def client(monkeypatch):
    original = server.build

    def build(verifier):
        built = original(verifier)
        mcp_solutions.add_to(built)
        return built

    monkeypatch.setattr(server, "build", build)
    mcp_solutions.calls.clear()
    with TestClient(server.build_app(auth.JwtVerifier({"keys": [PUBLIC]})), base_url="http://localhost:8080") as c:
        yield c


def result(reply):
    return reply.json()["result"]


def test_a_handle_works_only_for_its_owner(client):
    ana, bruno = token(sub="ana"), token(sub="bruno")
    handle = result(call(client, ana, "new_reading_list", {"x": 1}))["structuredContent"]["result"]
    arguments = {"list_id": handle, "section": "mvcc-intro#mvcc-intro"}
    assert result(call(client, ana, "add_to_reading_list", arguments))["structuredContent"]["result"] == [
        "mvcc-intro#mvcc-intro"]
    stolen = result(call(client, bruno, "add_to_reading_list", arguments))
    assert stolen["isError"] and "no reading list" in stolen["content"][0]["text"]


def test_the_fourth_call_in_a_minute_is_refused_for_that_caller_only(client):
    ana, bruno = token(sub="ana"), token(sub="bruno")
    arguments = {"list_id": "nope", "section": "a#b"}
    texts = [result(call(client, ana, "add_to_reading_list", arguments))["content"][0]["text"] for _ in range(4)]
    assert "Limit" not in texts[2] and "Limit" in texts[3]
    assert "Limit" not in result(call(client, bruno, "add_to_reading_list", arguments))["content"][0]["text"]
