"""Durable local queue control plane. Workers run in separate OS processes."""
import os
import asyncio
import sqlite3
import subprocess
import sys
import time
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Request
from pydantic import BaseModel, Field

from base import ROOT, app
from scheduler import Queue
from worker import batch_size


class Submission(BaseModel):
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    operation: Literal["squares", "summary", "latency"]
    priority: int = Field(default=0, strict=True, ge=0, le=2)
    budget: int = Field(default=1000, strict=True, ge=1,le=99999999)
    values: list[Annotated[int, Field(strict=True, ge=-99999999, le=99999999)]] = Field(min_length=1, max_length=10000)


@asynccontextmanager
async def lifespan(application):
    path = Path(os.getenv("APP_DB", "queue.db")).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    application.state.queue = Queue(str(path))
    application.state.batch = batch_size()
    count = int(os.getenv("QUEUE_WORKERS", "1"))
    if not 0 <= count <= 8:
        raise ValueError("QUEUE_WORKERS must be between 0 and 8")
    workers = application.state.workers = []
    application.state.restarts = 0

    def spawn():
        return subprocess.Popen(
            [sys.executable, str(ROOT / "worker.py"), "--watch"],
            env={**os.environ, "APP_DB": str(path)}
        )

    async def supervise():
        failures = [0] * count
        eligible = [0.0] * count
        started = [time.monotonic()] * count
        while True:
            await asyncio.sleep(0.5)
            now = time.monotonic()
            for index, proc in enumerate(workers):
                if proc.poll() is None or now < eligible[index]:
                    continue
                if now-started[index] > 60:
                    failures[index] = 0
                failures[index] += 1
                eligible[index] = now + min(30, 2 ** min(failures[index], 5))
                try:
                    workers[index] = spawn()
                except OSError:
                    continue
                started[index] = now
                application.state.restarts += 1

    task = None
    try:
        for _ in range(count):
            workers.append(spawn())
        task = asyncio.create_task(supervise())
        yield
    finally:
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        for proc in workers:
            if proc.poll() is None:
                proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


app.router.lifespan_context = lifespan


@app.post("/api/jobs")
def submit(data: Submission, request: Request):
    payload = data.values if data.operation == "squares" else dict(operation=data.operation,values=data.values)
    if data.operation == "latency":
        if min(data.values)<0:
            raise ValueError("Latencies must be nonnegative")
        payload["budget"]=data.budget
    return {"id": request.app.state.queue.submit(data.id, payload, data.priority)}


@app.get("/api/jobs")
def snapshot(request: Request):
    queue = request.app.state.queue
    with closing(sqlite3.connect(queue.path)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        now = time.time()
        def rows(statement, args=()):
            return [dict(row) for row in db.execute(statement, args)]
        return dict(
            now=now, batch_size=request.app.state.batch, restarts=request.app.state.restarts,
            jobs=rows("SELECT id,state,due,attempts,result,priority,submitted FROM jobs ORDER BY rowid DESC LIMIT 100"),
            totals={r["state"]: r["n"] for r in rows("SELECT state,count(*) AS n FROM jobs GROUP BY state")},
            workers=rows("SELECT name,seen FROM workers WHERE seen >= ? ORDER BY name", (now-8,)),
            events=rows("SELECT seq,at,job,action FROM lifecycle ORDER BY seq DESC LIMIT 80")
        )
