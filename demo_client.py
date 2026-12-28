"""Call the MCP server the way any client would.

    ASKPG_TOKEN=$(python -m docs_mcp.dev_token docs:read) python demo_client.py
"""
import asyncio
import os

import httpx2
from mcp import Client

from docs_mcp.auth import RESOURCE


class Tokens(httpx2.Auth):
    def auth_flow(self, request):
        request.headers["Authorization"] = f"Bearer {os.environ['ASKPG_TOKEN']}"
        if "ASKPG_ID_TOKEN" in os.environ:      # only on Cloud Run
            request.headers["X-Serverless-Authorization"] = f"Bearer {os.environ['ASKPG_ID_TOKEN']}"
        yield request


async def main() -> None:
    async with Client(RESOURCE, auth=Tokens()) as client:
        print("protocol", client.protocol_version)
        print("tools   ", [tool.name for tool in (await client.list_tools()).tools])
        found = await client.call_tool("search_docs", {"question": "What does autovacuum_naptime do?", "limit": 2})
        print("search  ", [p["section"] for p in found.structured_content["result"]])
        try:
            print("report  ", await client.call_tool("report_gap", {"question": "Which pool_mode suits PgBouncer?"}))
        except Exception as error:
            print("report   refused:", type(error).__name__, error)


if __name__ == "__main__":
    asyncio.run(main())
