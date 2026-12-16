"""Minimal MCP provider for the relay SDK. Identity is chosen by the demo host."""

from __future__ import annotations

import argparse
from contextlib import closing, contextmanager
from pathlib import Path
from typing import TypedDict

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

import engine
from lab import PROFILES, connect, transaction


class Reading(TypedDict):
    item: str
    issue: str
    version: int
    articles: list[dict[str, str]]
    snapshot: str


class Result(TypedDict):
    action: str
    status: str
    replayed: bool
    reference: str | None
    units: int


class Totals(TypedDict):
    proposals: int
    units: int


def serve(path: Path, profile: str) -> MCPServer:
    actor = PROFILES[profile]
    app = MCPServer("Resolution Lab | Relay")
    with closing(connect(path)) as db:
        engine.setup(db)

    @contextmanager
    def local():
        try:
            with closing(connect(path)) as db:
                yield db
        except (ValueError, LookupError) as exc:
            raise ToolError(str(exc)) from None

    @app.tool(structured_output=True)
    def read_case(item: str) -> Reading:
        """Get the current ticket and evidence for this synthetic operator."""
        with local() as db, transaction(db):
            return engine.inspect_case(db, actor, item)

    @app.tool(structured_output=True)
    def submit_proposal(action: str, item: str, snapshot: str, choice: str) -> Result:
        """Save a single queue suggestion for review. Replay the exact request on timeout."""
        with local() as db:
            return engine.submit(db, actor, action, item, snapshot, choice)

    @app.tool(structured_output=True)
    def get_usage() -> Totals:
        """Read this operator's committed proposals and synthetic units."""
        with local() as db:
            return engine.usage(db, actor)

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, required=True)
    parser.add_argument("--profile", choices=PROFILES, required=True)
    opts = parser.parse_args()
    serve(opts.database, opts.profile).run(transport="stdio")
