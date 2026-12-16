"""Guard and meter a synthetic proposal in the same SQLite transaction."""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import sqlite3

from lab import Operator, diagnose, initialise, transaction

VERSION = "routing-1"
DDL = """
CREATE TABLE IF NOT EXISTS relay(
  org TEXT, agent TEXT, action TEXT,
  payload TEXT NOT NULL, evidence TEXT NOT NULL,
  item TEXT NOT NULL, suggested TEXT NOT NULL, reference TEXT NOT NULL,
  PRIMARY KEY(org, agent, action)
);
CREATE TABLE IF NOT EXISTS unit(
  org TEXT, agent TEXT, action TEXT,
  amount INTEGER NOT NULL CHECK (amount = 1),
  PRIMARY KEY(org, agent, action)
);
"""


def setup(db: sqlite3.Connection) -> None:
    initialise(db)
    db.executescript(DDL)


def sha(parts: object) -> str:
    data = json.dumps(parts, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode("utf8")).hexdigest()


def inspect_case(db: sqlite3.Connection, actor: Operator, item: str) -> dict:
    if not re.fullmatch("T-[0-9]{1,6}", item):
        raise ValueError("Unexpected case identifier")
    state = diagnose(db, actor, item)
    ticket = state["ticket"]
    if ticket["queue"] is not None:
        raise LookupError("Case already routed")
    cards = [
        dict(id=r["id"], queue=r["queue"], title=r["title"], details=r["details"])
        for r in state["evidence"]
    ]
    return dict(
        item=item,
        issue=ticket["issue"],
        version=ticket["version"],
        articles=cards,
        snapshot=sha([VERSION, actor.tenant, actor.agent, ticket, cards]),
    )


def submit(
    db: sqlite3.Connection,
    actor: Operator,
    action: str,
    item: str,
    snapshot: str,
    choice: str,
) -> dict:
    """Queue an evidence-linked review. No function in this module routes a ticket."""
    if not re.fullmatch("[a-z0-9-]{1,48}", action) or not re.fullmatch("[a-f0-9]{64}", snapshot):
        raise ValueError("Invalid operation key or snapshot")
    if not re.fullmatch("T-[0-9]{1,6}", item) or not re.fullmatch("[a-z]{1,24}", choice):
        raise ValueError("Invalid ticket or suggestion")
    key = (actor.tenant, actor.agent, action)
    stamp = sha([item, snapshot, choice])

    def outcome(state: str, replay=False, ref=None) -> dict:
        return dict(
            action=action,
            status=state,
            replayed=replay,
            reference=ref,
            units=int(state == "pending" and not replay),
        )

    with transaction(db):
        prior = db.execute(
            "SELECT * FROM relay WHERE org=? AND agent=? AND action=?", key
        ).fetchone()
        if prior:
            if not hmac.compare_digest(stamp, prior["payload"]):
                return outcome("conflict")
            return outcome("pending", True, prior["reference"])
        view = inspect_case(db, actor, item)
        if not hmac.compare_digest(snapshot, view["snapshot"]):
            return outcome("stale")
        choices = {card["queue"] for card in view["articles"]}
        if choice == "ask" or len(choices) != 1:
            return outcome("clarify")
        if choices != {choice}:
            return outcome("unsupported")
        ref = view["articles"][0]["id"]
        db.execute(
            "INSERT INTO relay VALUES (?,?,?,?,?,?,?,?)",
            (*key, stamp, snapshot, item, choice, ref),
        )
        db.execute("INSERT INTO unit VALUES (?,?,?,1)", key)
        return outcome("pending", False, ref)


def usage(db: sqlite3.Connection, actor: Operator) -> dict:
    row = db.execute(
        """SELECT count(*) AS proposals,coalesce(sum(u.amount),0) AS units
            FROM relay r LEFT JOIN unit u USING(org,agent,action)
            WHERE r.org=? AND r.agent=?""",
        (actor.tenant, actor.agent),
    ).fetchone()
    return dict(row)
