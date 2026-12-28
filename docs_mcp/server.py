"""The project's tools, published as an MCP server.

    python -m docs_mcp.server        http://localhost:8080/mcp
"""
import os
from typing import Annotated

import uvicorn
from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import BaseModel, Field
from starlette.middleware import Middleware

from askpg.db import connect
from askpg.search import search

from .auth import EXTRA_SCOPE, FEEDBACK, ISSUER, READ, RESOURCE, ToolScopes, load_verifier
from .privacy import mask


class Passage(BaseModel):
    section: str
    heading: str
    text: str


def build(verifier) -> MCPServer:
    server = MCPServer(
        "askpg-docs",
        instructions="Search the PostgreSQL 16 manual. Cite the section of every passage you use.",
        token_verifier=verifier,
        auth=AuthSettings(issuer_url=ISSUER, resource_server_url=RESOURCE, required_scopes=[READ],
                          scopes_supported=[READ],
                          validate_token_resource=False))     # JwtVerifier checks the audience itself

    @server.tool()
    def search_docs(question: Annotated[str, Field(min_length=3, max_length=400)],
                    limit: Annotated[int, Field(ge=1, le=8)] = 5) -> list[Passage]:
        """Find the passages of the PostgreSQL 16 manual that best answer a question."""
        with connect() as conn:
            hits = search(conn, question, limit)
        return [Passage(section=h.section, heading=h.heading, text=h.body) for h in hits]

    @server.tool()
    def read_section(section: Annotated[str, Field(max_length=200, pattern=r"^[a-z0-9_.-]+#[a-z0-9_.-]+$")]) -> Passage:
        """Read one whole section of the manual, by the section name that search_docs returned."""
        with connect() as conn:
            rows = conn.execute("SELECT heading, body FROM chunks WHERE section = %s "
                                "ORDER BY split_part(id, '/', 2)::int", (section,)).fetchall()
        if not rows:
            raise ToolError(f"There is no section {section}. Use a name returned by search_docs.")
        return Passage(section=section, heading=rows[0][0], text="\n".join(r[1] for r in rows)[:12000])

    @server.tool()
    def report_gap(question: Annotated[str, Field(min_length=3, max_length=400)]) -> str:
        """Record a question that the manual does not answer, so that a person can review it."""
        token = get_access_token()
        if token is None or EXTRA_SCOPE["report_gap"] not in token.scopes:   # clients without Mcp-Name
            raise ToolError(f"This tool needs the {FEEDBACK} scope.")
        with connect() as conn:
            conn.execute("INSERT INTO gaps (client_id, question) VALUES (%s, %s)",
                         (token.client_id, mask(question)))
        return "Recorded."

    return server


def build_app(verifier):
    host = RESOURCE.split("/")[2]
    app = build(verifier).streamable_http_app(
        stateless_http=True, json_response=True,
        transport_security=TransportSecuritySettings(allowed_hosts=[host], allowed_origins=[]))
    app.user_middleware.append(Middleware(ToolScopes))      # last in, so it runs after authentication
    return app


if __name__ == "__main__":
    uvicorn.run(build_app(load_verifier()), host=os.environ.get("HOST", "127.0.0.1"),
                port=int(os.environ.get("PORT", "8080")))
