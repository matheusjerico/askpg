"""Who gets in, and what they may call. Needs the database from compose.yaml."""
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from starlette.testclient import TestClient

from askpg.db import connect
from docs_mcp import auth
from docs_mcp.server import build_app

KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PUBLIC = {**jwt.algorithms.RSAAlgorithm.to_jwk(KEY.public_key(), as_dict=True), "kid": "t", "alg": "RS256"}


def token(scope="docs:read", key=KEY, **changes):
    claims = {"iss": auth.ISSUER, "aud": auth.RESOURCE, "sub": "tester", "scope": scope,
              "exp": int(time.time()) + 60} | changes
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "t"})


@pytest.fixture()
def client():
    app = build_app(auth.JwtVerifier({"keys": [PUBLIC]}))
    with TestClient(app, base_url="http://localhost:8080") as c:
        yield c


def call(client, bearer, tool="read_section", arguments=None, modern=True):
    arguments = arguments or {"section": "runtime-config-autovacuum#guc-autovacuum-naptime"}
    params = {"name": tool, "arguments": arguments}
    headers = {"accept": "application/json, text/event-stream"}
    if bearer:
        headers["authorization"] = f"Bearer {bearer}"
    if modern:
        params["_meta"] = {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
                           "io.modelcontextprotocol/clientCapabilities": {}}
        headers |= {"mcp-protocol-version": "2026-07-28", "mcp-method": "tools/call", "mcp-name": tool}
    else:
        headers["mcp-protocol-version"] = "2025-11-25"
    return client.post("/mcp", headers=headers,
                       json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params})


def test_a_good_token_reads_a_section(client):
    reply = call(client, token())
    assert reply.status_code == 200
    assert "one minute" in reply.json()["result"]["structuredContent"]["text"]


@pytest.mark.parametrize("bearer", [
    None,
    "not-a-token",
    token(exp=int(time.time()) - 10),
    token(aud="https://other.example/mcp"),
    token(iss="https://evil.example"),
    token(key=rsa.generate_private_key(public_exponent=65537, key_size=2048)),
], ids=["missing", "garbage", "expired", "for another server", "wrong issuer", "forged signature"])
def test_bad_tokens_get_401_and_a_pointer_to_the_metadata(client, bearer):
    reply = call(client, bearer)
    assert reply.status_code == 401
    assert "/.well-known/oauth-protected-resource/mcp" in reply.headers["www-authenticate"]


def test_a_token_without_the_base_scope_gets_403(client):
    assert call(client, token(scope="something:else")).status_code == 403


def test_reporting_a_gap_asks_for_one_more_scope(client):
    reply = call(client, token(), "report_gap", {"question": "How do I size PgBouncer?"})
    assert reply.status_code == 403
    assert 'scope="docs:feedback"' in reply.headers["www-authenticate"]


def test_an_older_client_cannot_skip_the_scope_check(client):
    reply = call(client, token(), "report_gap", {"question": "How do I size PgBouncer?"}, modern=False)
    assert reply.json()["result"]["isError"] is True


def test_a_header_that_names_another_tool_is_rejected(client):
    reply = client.post("/mcp", headers={
        "authorization": f"Bearer {token()}", "accept": "application/json, text/event-stream",
        "mcp-protocol-version": "2026-07-28", "mcp-method": "tools/call", "mcp-name": "read_section"},
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "report_gap", "arguments": {"question": "sneaky"},
            "_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28",
                      "io.modelcontextprotocol/clientCapabilities": {}}}})
    assert reply.status_code == 400
    assert reply.json()["error"]["code"] == -32020


def test_the_stored_question_is_masked(client):
    question = "Why can ana@example.com not log in?"
    reply = call(client, token("docs:read docs:feedback"), "report_gap", {"question": question})
    assert reply.status_code == 200
    with connect() as conn:
        stored = conn.execute("DELETE FROM gaps WHERE client_id = 'tester' RETURNING question").fetchall()
    assert stored == [("Why can [EMAIL] not log in?",)]
