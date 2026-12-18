# Leaseboard

Reproduce an expired job lease without sleeping or killing a process. The web simulator drives the same SQLite queue as the HTTP worker using two simulated workers and a manually advanced clock.

**Try it.** Click **Run late worker demo**. Worker A claims the batch, its 30-second lease expires and B reclaims it. A tries to complete the work. Check the rejected response, then click **Complete** on B. The stored result is 25. Submit another job and try renewing its lease before the deadline.

The web experiment lives in a temporary database per process. Restart the web server to reset it. One operator, one server process, 200 jobs and the latest 200 events. Only explicit actions advance simulated time. An expired row becomes eligible immediately and is reassigned or retired on the next claim. The export omits lease tokens.

For real process boundaries use the separate worker and coordinator below. They use wall time and a persistent database. These are local experiments, with no distributed consensus, cloud broker or exactly-once guarantee.

![Desktop view using example data](preview.png)

## Run locally

Use Python 3.14 and Node 24. Run these commands from the repository root in an activated virtual environment.

~~~sh
python -m pip install -r requirements.txt
npm ci
npm run build
python -m uvicorn server:app --host 127.0.0.1 --port 8000
~~~

Open [the workspace](http://127.0.0.1:8000). The web UI is for one trusted local operator. Keep it bound to loopback. There is no login or tenant isolation. Use synthetic or redacted inputs. Exports may contain everything you imported.

## Verify

~~~sh
python -m unittest discover -v
npx playwright install chromium
npm test
~~~

CI builds the TypeScript client, runs API and domain tests and exercises the browser flow against a separate local server. The CLI below can also run with the Python standard library alone.

## Under the hood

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
