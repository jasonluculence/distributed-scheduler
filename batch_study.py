"""Compare one and eight jobs per transaction for identical preloaded work."""
import json
import multiprocessing as mp
import os
import sqlite3
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
from scheduler import Queue
from worker import process_batch


def drain(path, size, barrier, index, results):
    q=Queue(path)
    barrier.wait(timeout=60)
    barrier.wait(timeout=60)
    while process_batch(q,str(index),size):
        pass
    results.put(time.monotonic())


def trial(workers,size):
    ctx=mp.get_context("spawn")
    barrier=ctx.Barrier(workers+1)
    results=ctx.Queue()
    with TemporaryDirectory() as temp:
        path=temp+"/queue.db"
        q=Queue(path)
        n=600
        for i in range(n):
            q.submit(str(i),[i,3,4],priority=i%3)
        processes=[ctx.Process(target=drain,args=(path,size,barrier,j,results))
                   for j in range(workers)]
        start=time.monotonic()
        try:
            for p in processes:
                p.start()
            barrier.wait(timeout=60)
            ready=time.monotonic()
            barrier.wait(timeout=60)
            end=max(results.get(timeout=90) for _ in processes)
            for p in processes:
                p.join(timeout=10)
                assert p.exitcode==0
        finally:
            for p in processes:
                if p.is_alive():
                    p.terminate()
                    p.join()
        with closing(sqlite3.connect(path)) as db:
            jobs=db.execute("SELECT id,result,attempts FROM jobs WHERE state='done'").fetchall()
            assert len(jobs)==n
            assert all(int(result)==int(key)**2+25 and attempts==1 for key,result,attempts in jobs)
            assert db.execute("SELECT count(*) FROM lifecycle WHERE action='done'").fetchone()[0]==n
            span=db.execute("SELECT max(at)-min(at) FROM lifecycle WHERE action!='submitted'").fetchone()[0]
        return dict(workers=workers,size=size,jobs=n,ready_seconds=ready-start,
                    drain_seconds=end-ready,elapsed_seconds=end-start,claim_to_completion_seconds=span)


if __name__ == "__main__":
    configs=[(1,1),(4,8),(4,1),(1,8)]
    rows=[]
    for turn in range(4):
        for workers,size in configs[turn:]+configs[:turn]:
            result=trial(workers,size)
            print(result,flush=True)
            rows.append(result)
    # Simulate a process leaving all leases outstanding, using real wall time.
    with TemporaryDirectory() as temp:
        queue=Queue(temp+"/recovery.db")
        for i in range(8):
            queue.submit(str(i),[i])
        started=time.monotonic()
        abandoned=queue.claim_many("failed",8)
        assert len(abandoned)==8
        while not process_batch(queue,"recovery",8):
            if time.monotonic()-started>50:
                raise TimeoutError()
            time.sleep(.05)
        recovery=time.monotonic()-started
        for job in abandoned:
            assert not queue.update(job["id"],job["token"],"done",-1)
            status=queue.status(job["id"])
            assert status["attempts"]==2 and int(status["result"])==int(job["id"])**2
    Path("measurement.json").write_text(json.dumps(dict(logical_cpus=os.cpu_count(),runs=rows,
        recovered=len(abandoned),recovery_seconds=recovery),indent=2)+"\n")
