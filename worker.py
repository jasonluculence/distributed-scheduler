"""Drain available integer batches. Run multiple independent processes."""

import os
import time
import uuid
from pathlib import Path
from statistics import median
from math import ceil
from scheduler import Queue, rpc


def calculate(payload):
    if isinstance(payload, list):
        return sum(int(x) ** 2 for x in payload)
    values = payload["values"]
    if payload["operation"] == "latency":
        ordered = sorted(values)
        budget = payload["budget"]
        missed = sum(v > budget for v in values)
        return dict(requests=len(values), p50_ms=median(ordered),
                    p95_ms=ordered[ceil(.95*len(values))-1],
                    p99_ms=ordered[ceil(.99*len(values))-1],
                    budget_ms=budget, over_budget=missed,
                    within_percent=round(100*(1-missed/len(values)),3))
    if payload["operation"] != "summary" or not values:
        raise ValueError("Unknown job")
    return dict(count=len(values), minimum=min(values), maximum=max(values),
                median=median(values), total=sum(values))


def process_batch(queue, name, size):
    jobs = queue.claim_many(name, size)
    if not jobs:
        return False
    completed = []
    for job in jobs:
        try:
            result = calculate(job.pop("payload"))
        except (KeyError, TypeError, ValueError, OverflowError):
            completed.append(dict(**job, action="fail"))
        else:
            completed.append(dict(**job, action="done", result=result))
    queue.finish_many(completed)
    return True


def process_one(queue, name):
    return process_batch(queue, name, 1)


def batch_size():
    size = int(os.getenv("QUEUE_BATCH", "8"))
    if not 1 <= size <= 32:
        raise ValueError("QUEUE_BATCH must be 1 to 32")
    return size


def watch():
    size = batch_size()
    path = Path(os.getenv("APP_DB", "queue.db"))
    path.parent.mkdir(parents=True, exist_ok=True)
    queue = Queue(str(path))
    name = "worker-" + uuid.uuid4().hex[:8]
    next_ping = 0
    while True:
        if time.monotonic() >= next_ping:
            queue.pulse(name)
            next_ping = time.monotonic() + 2
        if not process_batch(queue, name, size):
            time.sleep(0.5)



def drain(port=8771):
    while job := rpc("claim", port):
        payload = job.pop("payload")
        try:
            result = calculate(payload)
        except (KeyError, TypeError, ValueError, OverflowError):
            rpc("update", port, **job, action="fail")
        else:
            accepted = rpc("update", port, **job, action="done", result=result)
            print(job["id"], result, "accepted" if accepted else "stale")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--watch", action="store_true", help="Process the shared SQLite queue continuously")
    args = parser.parse_args()
    if args.watch:
        watch()
    else:
        drain()
