"""Local MCP tools. The host selects a demo identity before the session begins."""

import argparse
from contextlib import closing, contextmanager
from typing import TypedDict
from pathlib import Path

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from desk import connect, diagnose, initialise, propose, search
from fixtures import PROFILES


class TicketContext(TypedDict):
    ticket: dict[str, object]
    evidence: list[dict[str, str]]
    recommendation: dict[str, str] | None


class Guidance(TypedDict):
    articles: list[dict[str, str]]


class Proposal(TypedDict):
    event: str
    state: str
    queue: str | None
    replay: bool


@contextmanager
def session(path: Path):
    try:
        with closing(connect(path)) as db:
            yield db
    except (ValueError, LookupError) as error:
        # Only the policy's deliberately bounded, non-sensitive errors go back.
        raise ToolError(str(error)) from None


def make_server(database: Path, profile: str) -> MCPServer:
    actor = PROFILES[profile]
    with closing(connect(database)) as db:
        initialise(db)
    app = MCPServer("Service Desk Voice | Resolution Lab")

    @app.tool(structured_output=True)
    def inspect_ticket(ticket_id: str) -> TicketContext:
        """Read an assigned synthetic ticket with device context and cited articles."""
        with session(database) as db:
            return diagnose(db, actor, ticket_id)

    @app.tool(structured_output=True)
    def find_guidance(question: str, limit: int = 3) -> Guidance:
        """Rank the operator's synthetic knowledge articles using SQLite FTS5."""
        with session(database) as db:
            return {"articles": search(db, actor, question, limit)}

    @app.tool(structured_output=True)
    def propose_routing(ticket_id: str, event: str, version: int) -> Proposal:
        """Queue a review for an assigned ticket. Only the separate reviewer can route it."""
        with session(database) as db:
            return propose(db, actor, ticket_id, event, version)

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--profile", choices=PROFILES, required=True)
    options = parser.parse_args()
    make_server(options.database, options.profile).run(transport="stdio")
