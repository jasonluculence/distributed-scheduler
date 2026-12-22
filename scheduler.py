"""Durable single-coordinator queue with remote workers on loopback."""

import json
import sqlite3
import time
import uuid
from contextlib import closing, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request, urlopen


class Queue:
    def __init__(self, path, clock=time.time):
        self.path, self.clock = path, clock
        with self.transaction() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS jobs(
                  id TEXT PRIMARY KEY, payload TEXT NOT NULL, state TEXT DEFAULT 'ready',
                  attempts INTEGER DEFAULT 0, due REAL DEFAULT 0, token TEXT, result TEXT
                );
                CREATE INDEX IF NOT EXISTS available ON jobs(state,due);
                CREATE TABLE IF NOT EXISTS lifecycle(
                  seq INTEGER PRIMARY KEY, at REAL, job TEXT, action TEXT
                );
                CREATE TABLE IF NOT EXISTS workers(
                  name TEXT PRIMARY KEY, seen REAL
                );
            """)

        # Serialize migrations with worker startup, including existing queue files.
        with self.transaction() as db:
            fields = {r["name"] for r in db.execute("PRAGMA table_info(jobs)")}
            if "priority" not in fields:
                db.execute("ALTER TABLE jobs ADD COLUMN priority INTEGER NOT NULL DEFAULT 0")
            if "submitted" not in fields:
                db.execute("ALTER TABLE jobs ADD COLUMN submitted REAL NOT NULL DEFAULT 0")

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE")
            yield db

    def submit(self, id, payload, priority=0):
        if type(priority) is not int or priority not in (0,1,2):
            raise ValueError("Priority must be 0, 1 or 2")
        data = json.dumps(payload, sort_keys=True)
        with self.transaction() as db:
            cur = db.execute(
                "INSERT OR IGNORE INTO jobs(id,payload,priority,submitted) VALUES (?,?,?,?)", (id, data,priority,self.clock())
            )
            if (
                tuple(db.execute("SELECT payload,priority FROM jobs WHERE id=?", (id,)).fetchone())
                != (data,priority)
            ):
                raise ValueError("Conflicting idempotency key")
            if cur.rowcount:
                self.record(db, id, "submitted")
        return id

    def record(self, db, key, action):
        db.execute("INSERT INTO lifecycle(at,job,action) VALUES (?,?,?)",
                   (self.clock(), key, action))

    def pulse(self, name):
        with self.transaction() as db:
            now = self.clock()
            db.execute("DELETE FROM workers WHERE seen < ?", (now - 60,))
            db.execute("INSERT INTO workers VALUES (?,?) ON CONFLICT(name) DO UPDATE SET seen=excluded.seen", (name,now))

    def claim(self, worker="worker"):
        jobs = self.claim_many(worker, 1)
        return jobs[0] if jobs else None

    def claim_many(self, worker, limit):
        if type(limit) is not int or not 1 <= limit <= 32:
            raise ValueError("Batch size must be 1 to 32")
        with self.transaction() as db:
            now = self.clock()
            expired = db.execute(
                """UPDATE jobs SET state='dead', token=NULL
                          WHERE state='leased' AND attempts>=3 AND due<=? RETURNING id""",
                (now,),
            )
            for item in expired.fetchall():
                self.record(db, item["id"], "dead after final lease expired")
            # Rank before reading payloads. A batch reserves at most 32 jobs.
            rows = db.execute(
                """SELECT id, attempts FROM jobs WHERE state IN ('ready','leased')
                   AND due<=? ORDER BY submitted - 30*priority, rowid LIMIT ?""",
                (now, limit),
            ).fetchall()
            claimed = []
            for row in rows:
                token = uuid.uuid4().hex
                payload = db.execute(
                    """UPDATE jobs SET state='leased', token=?, due=?, attempts=attempts+1
                       WHERE id=? RETURNING payload""",
                    (token, now + 30, row["id"]),
                ).fetchone()[0]
                self.record(db, row["id"], f"claimed by {worker} / attempt {row['attempts']+1}")
                claimed.append(dict(id=row["id"], payload=json.loads(payload), token=token))
            return claimed

    def update(self, id, token, action, result=None):
        with self.transaction() as db:
            return self._update(db, id, token, action, result)

    def finish_many(self, completions):
        if not 1 <= len(completions) <= 32:
            raise ValueError("Expected 1 to 32 completions")
        with self.transaction() as db:
            return [self._update(db, **item) for item in completions]

    def _update(self, db, id, token, action, result=None):
        now = self.clock()
        row = db.execute(
            """SELECT attempts FROM jobs WHERE id=? AND state='leased'
                            AND token=? AND due>?""",
            (id, token, now),
        ).fetchone()
        if not row:
            self.record(db, id, "stale update rejected")
            return False
        attempt = row[0]
        if action == "heartbeat":
            db.execute("UPDATE jobs SET due=? WHERE id=?", (now + 30, id))
            return True
        if action not in ("done", "fail"):
            raise ValueError("Unknown action")
        state = (
            "done" if action == "done" else ("dead" if attempt >= 3 else "ready")
        )
        db.execute(
            "UPDATE jobs SET state=?,due=?,token=NULL,result=? WHERE id=?",
            (state, now + 2**attempt, json.dumps(result), id),
        )
        self.record(db, id, "retry scheduled" if state == "ready" else state)
        return True

    def status(self, id):
        with self.transaction() as db:
            row = db.execute(
                "SELECT state,attempts,result FROM jobs WHERE id=?", (id,)
            ).fetchone()
            return dict(row) if row else None


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        routes = {
            "/" + key: getattr(self.server.queue, key)
            for key in ("submit", "claim", "update", "status")
        }
        if self.path not in routes:
            return self.send_error(404)
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 65536:
                return self.send_error(413)
            data = json.loads(self.rfile.read(length))
            body = json.dumps(routes[self.path](**data)).encode()
        except (TypeError, ValueError, KeyError):
            return self.send_error(400)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def server(path, port=8771):
    http = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    http.queue = Queue(path)
    return http


def rpc(route, port=8771, **kw):
    req = Request(f"http://127.0.0.1:{port}/{route}", data=json.dumps(kw).encode())
    with urlopen(req, timeout=15) as res:
        return json.load(res)


if __name__ == "__main__":
    with server("queue.db") as http:
        http.serve_forever()
