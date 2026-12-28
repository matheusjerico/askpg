"""Input that is malformed or too long. Needs the database from compose.yaml."""
from docs_mcp import auth

from tests.test_mcp_auth import call, client, token  # noqa: F401


async def test_a_header_with_bytes_that_are_not_text_reaches_the_server():
    reached = []

    async def app(scope, receive, send):
        reached.append(True)

    await auth.ToolScopes(app)({"type": "http", "auth": object(), "headers": [(b"mcp-name", b"\xff")]}, None, None)
    assert reached


def test_a_section_name_that_is_too_long_is_refused(client):
    reply = call(client, token(), arguments={"section": "a#" + "b" * 1000})
    assert reply.json()["result"]["isError"] is True
    assert "200" in reply.json()["result"]["content"][0]["text"]
