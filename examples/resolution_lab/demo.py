"""Run the real local handoff and collect synthetic, sequential MCP measurements."""

import argparse
import asyncio
import hashlib
import json
import math
import platform
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

from mcp import Client, StdioServerParameters

from desk import connect, fetch_ticket, review
from fixtures import PROFILES


ROOT = Path(__file__).resolve().parent
# Queries and expectations written independently of the ranking code.
CASES = [
    ("Replacement headset", "K-01"),
    ("Headsets", "K-01"),
    ("My expense report", "K-02"),
    ("upload travel receipt", "K-02"),
    ("design license", "K-03"),
    ("Software owner", "K-03"),
    ("External display", "K-04"),
    ("faulty display", "K-04"),
    ("Door badge", None),
    ("I have a question", None),
    ("Printer offline", None),
    ("Meeting room", None),
]


def percentile(samples: list[float], fraction: float) -> float:
    """Nearest rank. Keep individual observations in the report."""
    if not samples or not 0 < fraction <= 1:
        raise ValueError("Expected samples and a percentile in (0, 1]")
    return sorted(samples)[math.ceil(fraction * len(samples)) - 1]


def info() -> dict:
    cpu = platform.processor() or platform.machine()
    if sys.platform == "win32":
        import winreg
        # Read only the model, never a machine identifier.
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                cpu = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    return {
        "cpu": cpu, "os": platform.system() + " " + platform.release(),
        "python": platform.python_version(), "sqlite": sqlite3.sqlite_version,
        "mcp": version("mcp"), "node": subprocess.check_output(
            ["node", "--version"], text=True, timeout=5
        ).strip(),
    }


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


async def invoke(client: Client, name: str, **arguments) -> dict:
    result = await client.call_tool(name, arguments)
    if result.is_error or result.structured_content is None:
        raise RuntimeError(f"Expected structured success for {name}")
    return result.structured_content


async def evaluate(path: Path, rounds: int, approve: bool) -> dict:
    data = subprocess.check_output(["node", str(ROOT / "handoff.mjs")], timeout=12)
    turn = json.loads(data)
    expect(turn["intent"] == "handoff", "No handoff event")
    # The demonstration host maps this single invented event to an existing ticket.
    linked = {"demo-voice-17": "T-10"}[turn["event"]]
    params = StdioServerParameters(
        command=sys.executable,
        args=[str(ROOT / "server.py"), "--database", str(path), "--profile", "fern"],
    )
    start = time.perf_counter_ns()
    async with Client(params, read_timeout_seconds=15) as client:
        tools = sorted(tool.name for tool in (await client.list_tools()).tools)
        startup = (time.perf_counter_ns() - start) / 1e6
        expect(tools == ["find_guidance", "inspect_ticket", "propose_routing"], "Tool contract drift")
        context = await invoke(client, "inspect_ticket", ticket_id=linked)
        request = dict(ticket_id=linked, event=turn["event"], version=context["ticket"]["version"])
        initial = await invoke(client, "propose_routing", **request)
        retry = await invoke(client, "propose_routing", **request)
        expect(initial["state"] == "pending" and retry["replay"], "Retry lost its proposal")
        with closing(connect(path)) as db:
            expect(fetch_ticket(db, PROFILES["fern"], linked)["queue"] is None, "Premature write")

        cases = []
        for question, expected in CASES:
            rows = (await invoke(client, "find_guidance", question=question))["articles"]
            actual = rows[0]["id"] if rows else None
            cases.append(dict(query=question, expected=expected, actual=actual, passed=actual == expected))
        samples = []
        for _ in range(rounds):
            for question, expected in CASES:
                before = time.perf_counter_ns()
                rows = (await invoke(client, "find_guidance", question=question))["articles"]
                elapsed = (time.perf_counter_ns() - before) / 1e6
                expect((rows[0]["id"] if rows else None) == expected, f"Unexpected match for {question}")
                samples.append(round(elapsed, 4))

    # Host review runs after process shutdown. A deterministic fixture chooses the decision.
    with closing(connect(path)) as db:
        decision = review(db, PROFILES["fern"], turn["event"], approve)
        expect(decision == ("routed" if approve else "declined"), "Unexpected review outcome")
    with closing(connect(path)) as db:
        final = fetch_ticket(db, PROFILES["fern"], linked)
        events = [dict(row) for row in db.execute("SELECT seq,event,outcome FROM audit ORDER BY seq")]
        expect(len(events) == 2, "A replay produced an extra audit record")
        expect(final["queue"] == ("equipment" if approve else None), "Wrong persisted queue")
    expect(all(c["passed"] for c in cases), "Warm-up failed")
    return dict(
        recorded=datetime.now(UTC).isoformat(timespec="seconds"),
        platform=info(), tools=tools, handoff=turn, context=context, initial=initial,
        retry=retry, events=events, final=final, cases=cases,
        query_digest=hashlib.sha256(json.dumps(CASES).encode()).hexdigest(),
        timing_ms=dict(start_and_list=round(startup, 2), p50=percentile(samples, .50),
                       p95=percentile(samples, .95), samples=samples),
    )


def render(report: dict) -> str:
    # Keep values inert in an inline data block. All field rendering uses textContent.
    values = json.dumps(report, ensure_ascii=True).replace("<", r"\u003c")
    return (ROOT / "report.html").read_text(encoding="utf8").replace("__RECORD__", values)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rounds", type=int, default=10, choices=range(1, 101), metavar="1..100")
    parser.add_argument("--decision", choices=["approve", "decline"], required=True)
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "local")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as work:
        result = asyncio.run(evaluate(Path(work) / "sample.sqlite", args.rounds, args.decision == "approve"))
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "results.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    (args.output / "index.html").write_text(render(result), encoding="utf8")
    timing = result["timing_ms"]
    print(f"{len(result['cases'])} fixture checks passed. Outcome {result['events'][-1]['outcome']}.")
    print(f"{len(timing['samples'])} calls. p50 {timing['p50']:.3f} ms, p95 {timing['p95']:.3f} ms.")
    print(args.output / "index.html")
