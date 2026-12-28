"""Solutions to the MCP exercises that need code. Try them first.

    pytest exercises/test_mcp_solutions.py
"""
import secrets
import time

from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.mcpserver.exceptions import ToolError

PER_MINUTE = 3
calls: dict[str, list[float]] = {}             # one process only: with several copies, keep this in the database
lists: dict[tuple[str, str], list[str]] = {}


def caller() -> str:
    """Who is calling, from the verified token and never from an argument."""
    return get_access_token().subject


def check_rate() -> None:
    now, mine = time.monotonic(), calls.setdefault(caller(), [])
    mine[:] = [moment for moment in mine if now - moment < 60]
    if len(mine) >= PER_MINUTE:
        raise ToolError(f"Limit of {PER_MINUTE} calls a minute. Try again in {60 - int(now - mine[0])} seconds.")
    mine.append(now)


def add_to(server) -> None:
    @server.tool()
    def new_reading_list() -> str:
        """Start an empty reading list. Returns its ID, which add_to_reading_list needs."""
        handle = secrets.token_urlsafe(16)
        lists[caller(), handle] = []
        return handle

    @server.tool()
    def add_to_reading_list(list_id: str, section: str) -> list[str]:
        """Add a section of the manual to one of your reading lists and return the whole list."""
        check_rate()
        mine = lists.get((caller(), list_id))
        if mine is None:                       # the same answer for a wrong ID and for someone else's
            raise ToolError("You have no reading list with that ID.")
        mine.append(section)
        return mine
