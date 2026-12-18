"""Compare local queue contention with independent SQLite connections."""

import json
import platform
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

from scheduler import Queue


def trial(workers, count=100):
    with tempfile.TemporaryDirectory() as folder:
        queue = Queue(folder + "/test.db")
        for i in range(count):
            queue.submit(str(i), [i])

        def drain(_):
            ids = []
            while job := queue.claim():
                key = job["id"]
                if not queue.update(key, job["token"], "done", int(key) ** 2):
                    raise RuntimeError("Lost lease")
                ids.append(key)
            return ids

        start = time.perf_counter()
        with ThreadPoolExecutor(workers) as pool:
            ids = [key for batch in pool.map(drain, range(workers)) for key in batch]
        elapsed = time.perf_counter() - start
        if len(ids) != count or len(set(ids)) != count:
            raise RuntimeError("Missing or duplicate result")
        return dict(
            workers=workers,
            jobs=count,
            seconds=elapsed,
            jobs_per_second=count / elapsed,
        )


if __name__ == "__main__":
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "os": platform.system(),
                "trials": [trial(n) for n in (1, 4, 4, 1)],
            },
            indent=2,
        )
    )
