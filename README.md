# Distributed scheduler | Lease and retry lab

Run independent worker processes against one loopback coordinator. SQLite holds job state across restarts. The sample worker computes the sum of squares.

## Run

Start `python scheduler.py` in one terminal. In another, run the commands below.

~~~sh
python -c "from scheduler import rpc; print(rpc('submit', id='demo', payload=[3,4]))"
python worker.py
python -c "from scheduler import rpc; print(rpc('status', id='demo'))"
~~~

Expect done, one attempt and a JSON-encoded result of 25. A worker exits when nothing is immediately eligible. Run it again after a retry delay. For an offline contention experiment run `python load_test.py`.

~~~mermaid
stateDiagram-v2
 [*] --> Ready
 Ready --> Leased: claim
 Leased --> Leased: heartbeat or expired reassignment
 Leased --> Done: current token
 Leased --> Ready: failure with backoff
 Leased --> Dead: third failure or final expiry
~~~

## Why the late worker loses

A claim takes an immediate write transaction before reading the clock and selecting a job. A fresh token supersedes the previous attempt. Acknowledgements and heartbeats require an unexpired matching token. Expiry is inclusive at 30 seconds. Explicit failures back off for 2 then 4 seconds. The next claim reaps exhausted leases. A repeated submit must match the existing payload.

The coordinator accepts one completion per job. A worker can still crash between writing to an external service and acknowledging. Make the external operation idempotent using the job ID. Only pure computation is demonstrated here.

## Measurements and failure modes

[Four local trials](example.json) drained 100 jobs each with no missing or duplicate IDs. One thread achieved 35–129 jobs/s and four achieved 32–85. Variance is too large to claim speedup. Each operation opens a connection and writes serialize. These timings exclude enqueue and HTTP. Compare longer trials with realistic work before changing storage.

Single coordinator, wall-clock leases, no authentication or replication. Keep this on a trusted machine. The worker assumes small integer lists and does not automatically renew long tasks. The heartbeat API is exercised separately. Network integration requires loopback sockets.

## Verification

Use Python 3.12–3.14 and the standard library. From the repository root run `python -m unittest discover -v`. The GitHub Actions workflow targets Python 3.12 and 3.14 on Ubuntu.
