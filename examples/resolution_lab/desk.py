"""SQLite repository and policy for the synthetic resolution workflow."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from fixtures import ARTICLES, DEVICES, TICKETS, Operator


SCHEMA = """
CREATE TABLE IF NOT EXISTS ticket(
    tenant TEXT, id TEXT, agent TEXT, employee TEXT, title TEXT, issue TEXT,
    version INTEGER NOT NULL DEFAULT 1, queue TEXT,
    PRIMARY KEY(tenant, id)
);
CREATE TABLE IF NOT EXISTS device(
    tenant TEXT, employee TEXT, id TEXT, kind TEXT,
    PRIMARY KEY(tenant, employee)
);
CREATE VIRTUAL TABLE IF NOT EXISTS article USING fts5(
    tenant UNINDEXED, id UNINDEXED, title, details, queue UNINDEXED,
    tokenize='porter unicode61'
);
CREATE TABLE IF NOT EXISTS request(
    tenant TEXT, actor TEXT, event TEXT, fingerprint TEXT, ticket TEXT,
    version INTEGER, queue TEXT, article TEXT, state TEXT,
    PRIMARY KEY(tenant, actor, event)
);
CREATE TABLE IF NOT EXISTS audit(
    seq INTEGER PRIMARY KEY, tenant TEXT, actor TEXT, event TEXT, outcome TEXT
);
"""


def connect(path: str | Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, isolation_level=None, timeout=4)
    db.row_factory = sqlite3.Row
    return db


@contextmanager
def transaction(db: sqlite3.Connection):
    """Reserve the writer before reading state involved in a transition."""
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def initialise(db: sqlite3.Connection) -> None:
    db.executescript(SCHEMA)
    with transaction(db):
        db.executemany(
            "INSERT OR IGNORE INTO ticket(tenant,id,agent,employee,title,issue) VALUES(?,?,?,?,?,?)",
            TICKETS,
        )
        db.executemany("INSERT OR IGNORE INTO device VALUES(?,?,?,?)", DEVICES)
        if not db.execute("SELECT 1 FROM article LIMIT 1").fetchone():
            db.executemany("INSERT INTO article VALUES(?,?,?,?,?)", ARTICLES)


def fetch_ticket(db: sqlite3.Connection, actor: Operator, ticket_id: str) -> dict:
    row = db.execute(
        """SELECT t.id,t.title,t.issue,t.version,t.queue,d.id AS device,d.kind
           FROM ticket t LEFT JOIN device d
           ON t.tenant=d.tenant AND t.employee=d.employee
           WHERE t.tenant=? AND t.agent=? AND t.id=?""",
        (actor.tenant, actor.agent, ticket_id),
    ).fetchone()
    if row is None:
        raise LookupError("Ticket unavailable to this operator")
    return dict(row)


STOP_WORDS = frozenset("a an the me for with please i my could help to this is and".split())


def search(db: sqlite3.Connection, actor: Operator, question: str, limit: int = 3) -> list[dict]:
    if not 1 <= limit <= 5 or not 1 <= len(question.strip()) <= 250:
        raise ValueError("Expected a short query and a limit from 1 through 5")
    # Generate the query ourselves. No user-provided FTS operators reach MATCH.
    terms = dict.fromkeys(
        term for term in re.findall(r"[a-z0-9]+", question.lower())
        if len(term) >= 3 and term not in STOP_WORDS
    )
    if not terms:
        return []
    query = " OR ".join(f'"{term}"' for term in terms)
    rows = db.execute(
        """SELECT id,title,details,queue FROM article
           WHERE tenant=? AND article MATCH ?
           ORDER BY bm25(article,0,0,3,1,0), id LIMIT ?""",
        (actor.tenant, query, limit),
    )
    return [dict(row) for row in rows]


def diagnose(db: sqlite3.Connection, actor: Operator, ticket_id: str) -> dict:
    ticket = fetch_ticket(db, actor, ticket_id)
    matches = search(db, actor, ticket["issue"])
    queues = {item["queue"] for item in matches}
    # Keep competing or absent evidence out of the automatic proposal path.
    recommendation = matches[0] if len(queues) == 1 else None
    return {"ticket": ticket, "evidence": matches, "recommendation": recommendation}


def record(db: sqlite3.Connection, actor: Operator, event: str, outcome: str) -> None:
    db.execute(
        "INSERT INTO audit(tenant,actor,event,outcome) VALUES(?,?,?,?)",
        (actor.tenant, actor.agent, event, outcome),
    )


def propose(db: sqlite3.Connection, actor: Operator, ticket_id: str, event: str, version: int) -> dict:
    if not re.fullmatch(r"[a-zA-Z0-9-]{1,64}", event):
        raise ValueError("Invalid handoff event")
    key = (actor.tenant, actor.agent, event)
    body = json.dumps([ticket_id, version], separators=(",", ":")).encode()
    fingerprint = hashlib.sha256(body).hexdigest()
    with transaction(db):
        ticket = fetch_ticket(db, actor, ticket_id)
        prior = db.execute(
            "SELECT * FROM request WHERE tenant=? AND actor=? AND event=?", key
        ).fetchone()
        if prior:
            if prior["fingerprint"] != fingerprint:
                raise ValueError("Event key already bound to a different request")
            return {"event": event, "state": prior["state"], "queue": prior["queue"], "replay": True}
        if ticket["version"] != version or ticket["queue"] is not None:
            raise ValueError("Ticket has changed. Read it again.")
        match = diagnose(db, actor, ticket_id)["recommendation"]
        if match is None:
            db.execute(
                "INSERT INTO request VALUES(?,?,?,?,?,?,?,?,?)",
                (*key, fingerprint, ticket_id, version, None, None, "needs_context"),
            )
            record(db, actor, event, "abstained")
            return {"event": event, "state": "needs_context", "queue": None, "replay": False}
        db.execute(
            "INSERT INTO request VALUES(?,?,?,?,?,?,?,?,?)",
            (*key, fingerprint, ticket_id, version, match["queue"], match["id"], "pending"),
        )
        record(db, actor, event, "proposed")
        return {"event": event, "state": "pending", "queue": match["queue"], "replay": False}


def review(db: sqlite3.Connection, actor: Operator, event: str, approve: bool) -> str:
    """Separate reviewer path. Deliberately unavailable through the MCP tool surface."""
    key = (actor.tenant, actor.agent, event)
    with transaction(db):
        req = db.execute(
            "SELECT * FROM request WHERE tenant=? AND actor=? AND event=?", key
        ).fetchone()
        if not req:
            raise LookupError("Unknown review request")
        if req["state"] != "pending":
            return req["state"]
        state = "declined"
        if approve:
            updated = db.execute(
                """UPDATE ticket SET queue=?,version=version+1
                   WHERE tenant=? AND agent=? AND id=? AND version=? AND queue IS NULL""",
                (req["queue"], actor.tenant, actor.agent, req["ticket"], req["version"]),
            )
            state = "routed" if updated.rowcount == 1 else "stale"
        db.execute(
            "UPDATE request SET state=? WHERE tenant=? AND actor=? AND event=?", (state, *key)
        )
        record(db, actor, event, state)
        return state
