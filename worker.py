"""Drain available integer batches. Run multiple independent processes."""

from scheduler import rpc


def drain(port=8771):
    while job := rpc("claim", port):
        payload = job.pop("payload")
        try:
            result = sum(int(x) ** 2 for x in payload)
        except (TypeError, ValueError):
            rpc("update", port, **job, action="fail")
        else:
            accepted = rpc("update", port, **job, action="done", result=result)
            print(job["id"], result, "accepted" if accepted else "stale")


if __name__ == "__main__":
    drain()
