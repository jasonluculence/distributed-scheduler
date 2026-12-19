"""Deterministic lease tests with no real sleeps."""
import unittest
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

import threading
from scheduler import Queue


class Step(BaseModel):
    action: Literal["submit", "claim", "done", "fail", "heartbeat", "advance"]
    worker: Literal["A", "B"] = "A"
    job: str = Field(default="batch-1", pattern=r"^[a-zA-Z0-9_-]{1,40}$")
    values: list[int] = Field(default=[3, 4], min_length=1, max_length=32)
    seconds: int = Field(default=30, ge=1, le=3600)


class Lab:
    """One serialized simulation per server process. An experiment starts empty."""

    def __init__(self):
        import tempfile

        self.directory = tempfile.TemporaryDirectory()
        self.lock = threading.Lock()
        self.tick = 0
        self.events = []
        self.slots = {}
        self.queue = Queue(str(Path(self.directory.name) / "lab.db"), lambda: self.tick)

    def step(self, cmd):
        with self.lock:
            action = cmd.action
            worker = cmd.worker
            job = self.slots.get(worker)
            name = None
            success = True
            if action == "advance":
                self.tick += cmd.seconds
                detail = f"Clock advanced {cmd.seconds}s"
            elif action == "submit":
                with self.queue.transaction() as db:
                    if db.execute("SELECT count(*) FROM jobs").fetchone()[0] >= 200:
                        raise ValueError("Start a new session for more jobs")
                name = self.queue.submit(cmd.job, cmd.values)
                detail = "Submission acknowledged"
            elif action == "claim":
                if job:
                    raise ValueError("Finish or fail the current lease first")
                lease = self.queue.claim()
                if lease:
                    self.slots[worker] = lease
                    name = lease["id"]
                    detail = f"{worker} claimed a 30s lease"
                else:
                    detail = f"No work available for {worker}"
            else:
                if not job:
                    raise ValueError("Worker has no job")
                name = job["id"]
                result = (
                    sum(x * x for x in job["payload"]) if action == "done" else None
                )
                success = self.queue.update(name, job["token"], action, result)
                if action != "heartbeat" or not success:
                    del self.slots[worker]
                detail = f"{worker} / {action} / " + (
                    "accepted" if success else "rejected stale lease"
                )
            self.events.append(dict(at=self.tick, job=name, detail=detail, ok=success))
            self.events = self.events[-200:]
            return self.snapshot()

    def snapshot(self):
        with self.queue.transaction() as db:
            rows = [
                dict(r)
                for r in db.execute(
                    "SELECT id,state,attempts,due,result,payload FROM jobs ORDER BY rowid DESC"
                )
            ]
        return dict(
            now=self.tick,
            workers={w: j["id"] for w, j in self.slots.items()},
            events=self.events[::-1],
            jobs=rows,
        )




class Scenario(unittest.TestCase):
    def setUp(self):
        self.lab = Lab()
        self.addCleanup(self.lab.directory.cleanup)
        self.act("submit")

    def act(self, action, worker="A", **kw):
        return self.lab.step(Step(action=action, worker=worker, **kw))

    def test_late(self):
        self.act("claim")
        self.act("advance")
        self.act("claim", "B")
        self.assertFalse(self.act("done")["events"][0]["ok"])
        job = self.act("done", "B")["jobs"][0]
        self.assertEqual((job["attempts"], job["result"]), (2, "25"))

    def test_renewal(self):
        self.act("claim")
        self.act("advance", seconds=15)
        self.act("heartbeat")
        self.act("advance", seconds=15)
        self.assertNotIn("B", self.act("claim", "B")["workers"])

    def test_invalid(self):
        with self.assertRaises(ValueError):
            self.act("done")
        with self.assertRaises(ValueError):
            self.act("submit", values=[9])

