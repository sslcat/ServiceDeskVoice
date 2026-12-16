"""Rehearse a two-tenant MCP rollout against a disposable synthetic desk."""

import argparse
import asyncio
import hashlib
import json
import re
import sys
import tempfile
from contextlib import closing
from pathlib import Path

from mcp import Client, StdioServerParameters

from demo import ROOT, info, invoke
from desk import connect, fetch_ticket, review
from fixtures import PROFILES

EVENT = "trial-1"
TOOLS = {"inspect_ticket": {"ticket_id"}, "find_guidance": {"question", "limit"},
         "propose_routing": {"ticket_id", "version", "event"}}


def plan_from(raw: str) -> list[dict]:
    """Only bounded expectations can change. Never execute commands from a file."""
    rows = json.loads(raw)
    if not isinstance(rows, list) or len(rows) != 2:
        raise ValueError("Use exactly two fixture mappings")
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"profile", "device", "article", "queue", "decision"}:
            raise ValueError("Unexpected mapping fields")
        if not all(isinstance(v, str) and re.fullmatch("[a-zA-Z0-9-]{1,30}", v) for v in row.values()):
            raise ValueError("Expected bounded fixture labels")
        if row["profile"] not in ("fern", "kel") or row["decision"] not in ("approve", "decline"):
            raise ValueError("Invalid fixture operator or decision")
    if len({r["profile"] for r in rows}) != 2:
        raise ValueError("Run each fixture once")
    return rows


def validate_tools(tool_list) -> None:
    seen = {t.name: set(t.input_schema["properties"]) for t in tool_list}
    if len(tool_list) != len(TOOLS) or seen != TOOLS:
        raise RuntimeError("Review exposed tools and argument names before continuing")


def host(path: Path, profile: str):
    params = StdioServerParameters(command=sys.executable,
                                  args=[str(ROOT / "server.py"), "--database", str(path), "--profile", profile])
    return Client(params, read_timeout_seconds=15)


async def probe(path: Path, spec: dict) -> dict:
    async with host(path, spec["profile"]) as client:
        validate_tools((await client.list_tools()).tools)
        context = await invoke(client, "inspect_ticket", ticket_id="T-10")
        ticket = context["ticket"]
        article = context["recommendation"] or {}
        actual = {"device": ticket["device"], "queue": article.get("queue"), "article": article.get("id")}
        mismatches = [key for key in actual if spec[key] != actual[key]]
        unassigned = await client.call_tool("inspect_ticket", {"ticket_id": "T-12"})
        denied = unassigned.is_error and any(
            "Ticket unavailable to this operator" in getattr(item, "text", "")
            for item in unassigned.content
        )
        if not denied:
            mismatches.append("assignment")
        return {"tenant": PROFILES[spec["profile"]].tenant, "observed": actual, "version": ticket["version"],
                "unassigned_read_denied": bool(denied), "mismatches": mismatches}


async def propose_twice(path: Path, spec: dict, check: dict) -> None:
    async with host(path, spec["profile"]) as client:
        validate_tools((await client.list_tools()).tools)
        args = dict(ticket_id="T-10", event=EVENT, version=check["version"])
        first = await invoke(client, "propose_routing", **args)
        retry = await invoke(client, "propose_routing", **args)
        want = {"event": EVENT, "queue": spec["queue"], "state": "pending", "replay": False}
        if first != want or retry != dict(want, replay=True):
            raise RuntimeError("Proposal or replay violated the tenant contract")
        check["replayed"] = True


async def rehearse(path: Path, raw: str) -> dict:
    if path.exists():
        raise FileExistsError("Run only with a new temporary database")
    plan = plan_from(raw)
    checks = [await probe(path, spec) for spec in plan]
    ok = not any(c["mismatches"] for c in checks)
    if ok:
        for spec, check in zip(plan, checks, strict=True):
            await propose_twice(path, spec, check)

    with closing(connect(path)) as db:
        if db.execute("SELECT COUNT(*) FROM ticket WHERE queue IS NOT NULL").fetchone()[0]:
            raise RuntimeError("Detected a write before review")
        for spec, check in zip(plan, checks, strict=True):
            operator = PROFILES[spec["profile"]]
            if ok:
                approve = spec["decision"] == "approve"
                state = review(db, operator, EVENT, approve)
                if state != ("routed" if approve else "declined"):
                    raise RuntimeError("Unexpected decision")
                check["decision"] = state

    with closing(connect(path)) as db:
        for spec, check in zip(plan, checks, strict=True):
            item = fetch_ticket(db, PROFILES[spec["profile"]], "T-10")
            want = spec["queue"] if ok and spec["decision"] == "approve" else None
            if item["queue"] != want or item["version"] != check["version"] + int(want is not None):
                raise RuntimeError("Readback did not match the expected queue and version")
            check["persisted_queue"] = item["queue"]
        proposals = db.execute("SELECT COUNT(*) FROM request").fetchone()[0]
        audits = db.execute("SELECT COUNT(*) FROM audit").fetchone()[0]
        if (proposals, audits) != ((2, 4) if ok else (0, 0)):
            raise RuntimeError("Unexpected durable state")
    return {"status": "passed" if ok else "blocked", "checks": checks, "proposals": proposals,
            "audits": audits, "plan_sha256": hashlib.sha256(raw.encode()).hexdigest()}


async def exercise(raw: str) -> dict:
    with tempfile.TemporaryDirectory() as work:
        return await rehearse(Path(work) / "desk.sqlite", raw)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, default=ROOT / "partner.json")
    parser.add_argument("--output", type=Path, default=ROOT / "reports" / "local" / "partner.json")
    args = parser.parse_args()
    if args.plan.stat().st_size > 4096:
        parser.error("Plan exceeds 4 KiB")
    if args.output.resolve() == args.plan.resolve():
        parser.error("Choose a separate output file")
    result = asyncio.run(exercise(args.plan.read_text(encoding="utf8")))
    result["environment"] = info()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    for check in result["checks"]:
        issues = ", ".join(check["mismatches"]) or "none"
        print(f"{check['tenant']:6s} | {check['observed']['queue']:10s} | mismatches {issues}")
    print(f"{result['status'].upper()} | proposals {result['proposals']} | audit events {result['audits']}")
    return 0 if result["status"] == "passed" else 2


if __name__ == "__main__":
    sys.exit(main())
