# Leaseboard

Submit integer workloads, monitor worker heartbeats and inspect stored results. The coordinator uses durable SQLite transactions and real wall-clock leases. FastAPI starts an independent worker process by default. No job runs until you submit one.

Choose **Summary statistics** for count, total, min, max and median, or **Sum of squares** for an exact integer result. Paste up to 10,000 integers with up to eight digits each. For safe retries supply the same job ID and payload. A reused ID with different data is rejected. Leave the ID blank for a new job each time.

The visible dashboard polls every two seconds. It shows 100 recent jobs and 80 recent lifecycle records. Counts cover the complete queue. The JSON snapshot excludes payloads and lease tokens. Job IDs and results are included.

## Latency reports and scheduling

Paste a batch of whole-millisecond timings from an application log and choose **Latency budget**. The worker calculates median, nearest-rank p95 and p99, over-budget count and compliance percentage. Values equal to the budget pass. The API accepts operation `latency`, nonnegative integer `values` and a positive integer `budget` in milliseconds.

Priority 0, 1 or 2 gives a job a 0, 30 or 60 second head start. Eligible jobs sort by submission time minus that head start, then insertion order. A new urgent arrival cannot overtake normal work older than a minute. Retries retain their original rank after backoff. Replaying an ID requires the same priority and effective payload. Pre-upgrade jobs retain precedence with submission time zero. Stop old processes and back up the database before upgrading.

The coordinator monitors its children every half second. It replaces an exited worker and backs off repeated failures up to 30 seconds. A replacement waits for lease expiry before reclaiming abandoned work. The dashboard reports replacement counts since startup. Hung processes still need operator intervention. The service test terminates a managed child and requires the replacement to complete a report.

## Operations

- Set `APP_DB` to a persistent SQLite path (default `queue.db`). Keep one coordinator on one trusted host. Use SQLite 3.35 or newer.
- Set `QUEUE_WORKERS` to 0–8 before launch. Each process sends a heartbeat every two seconds while polling. Additional consumers can join with `python worker.py --watch` and the same database path. Workers absent for eight seconds drop from the online list.
- POST JSON to `/api/jobs` with `id`, `operation` (summary, latency or squares) and `values`. GET the same path for a dashboard snapshot. If a worker exits mid-job the lease expires after 30 seconds. A running consumer can then recover it. Independently launched workers need external supervision.
- There is no arbitrary command execution, automatic data retention policy, multi-host replication or exactly-once guarantee. Keep the service on loopback. The deterministic clock is confined to tests.

![Completed worker job in the browser test](preview.png)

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

The optional standalone HTTP coordinator below supports the original one-shot command-line workflow. Use a separate working directory for an isolated queue. It shares the default queue.db file if started in the same directory as the dashboard. Stop dashboard workers first to run the one-shot example.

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
