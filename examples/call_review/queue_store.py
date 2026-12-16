"""SQLite state machine. Writes use short transactions and never hold locks over HTTP."""
from contextlib import closing, contextmanager
from pathlib import Path
import sqlite3
import time
import secrets


class Conflict(Exception):
    pass


def trace(db, key, now, event, attempt):
    db.execute('INSERT INTO history (job,stamp,event,attempt) VALUES(?,?,?,?)', (key,now,event,attempt))


class Queue:
    def __init__(self, filename: Path, clock=time.time):
        self.filename = str(filename)
        self.clock = clock
        with closing(self.connect()) as db:
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS jobs(
              id TEXT PRIMARY KEY, digest TEXT NOT NULL, tokens TEXT NOT NULL,
              state TEXT NOT NULL CHECK(state IN ('ready','leased','retry','done','dead')),
              due REAL NOT NULL, attempt INTEGER NOT NULL DEFAULT 0,
              owner TEXT, outcome TEXT
            );
            CREATE INDEX IF NOT EXISTS ready_jobs ON jobs(state,due);
            CREATE TABLE IF NOT EXISTS history(
              seq INTEGER PRIMARY KEY, job TEXT NOT NULL REFERENCES jobs(id), stamp REAL NOT NULL,
              event TEXT NOT NULL, attempt INTEGER NOT NULL
            );
            """)

    def connect(self):
        db = sqlite3.connect(self.filename, isolation_level=None, timeout=4)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA synchronous=FULL')
        return db

    @contextmanager
    def write(self):
        with closing(self.connect()) as db:
            db.execute('BEGIN IMMEDIATE')
            try:
                yield db
            except BaseException:
                db.rollback()
                raise
            else:
                db.commit()

    def enqueue(self, key: str, fingerprint: str, tokens: str):
        with self.write() as db:
            previous = db.execute('SELECT digest FROM jobs WHERE id=?', (key,)).fetchone()
            if previous:
                if previous['digest'] != fingerprint:
                    raise Conflict
                return False
            now = self.clock()
            db.execute("INSERT INTO jobs(id,digest,tokens,state,due) VALUES(?,?,?,'ready',?)",
                       (key, fingerprint, tokens, now))
            trace(db, key, now, 'received', 0)
            return True

    def claim(self, lease_seconds=8):
        with self.write() as db:
            now = self.clock()
            while True:
                row = db.execute("""SELECT * FROM jobs
                    WHERE state IN ('ready','retry','leased') AND due<=? ORDER BY due, id LIMIT 1""",
                    (now,)).fetchone()
                if row is None:
                    return None
                key = row['id']
                if row['state']=='leased':
                    trace(db,key,now,'lease expired',row['attempt'])
                    if row['attempt']>=3:
                        db.execute("UPDATE jobs SET state='dead',owner=NULL WHERE id=?", (key,))
                        trace(db,key,now,'exhausted',row['attempt'])
                        continue
                token = secrets.token_hex(16)
                attempt = row['attempt']+1
                db.execute("UPDATE jobs SET state='leased',due=?,owner=?,attempt=? WHERE id=?",
                           (now+lease_seconds, token, attempt, key))
                trace(db,key,now,'claimed',attempt)
                return {'id':key, 'tokens':row['tokens'], 'attempt':attempt, 'owner':token}

    def finish(self, claim, outcome=None):
        if outcome not in (None,'handoff','hours','clarify'):
            raise ValueError('Unsupported desk result')
        with self.write() as db:
            now = self.clock()
            key, attempt = claim['id'], claim['attempt']
            state = 'done' if outcome else 'dead' if attempt>=3 else 'retry'
            due = now + (2**(attempt-1) if state=='retry' else 0)
            changed=db.execute("""UPDATE jobs SET state=?,due=?,owner=NULL,outcome=?
              WHERE id=? AND state='leased' AND owner=? AND attempt=? AND due>?""",
              (state,due,outcome,key,claim['owner'],attempt,now)).rowcount
            if changed != 1:
                return False
            trace(db,key,now,state,attempt)
            return True

    def report(self):
        with closing(self.connect()) as db:
            db.execute('BEGIN')
            rows=[dict(r) for r in db.execute('SELECT id,state,attempt,outcome FROM jobs ORDER BY rowid DESC LIMIT 100')]
            lookup={r['id']:r for r in rows}
            for row in rows:
                row['events']=[]
            for r in db.execute("""SELECT job, event, attempt FROM history WHERE job IN
                (SELECT id FROM jobs ORDER BY rowid DESC LIMIT 100) ORDER BY seq"""):
                lookup[r['job']]['events'].append([r['event'],r['attempt']])
            return rows
