import React, { useEffect, useState, useRef } from "react";
import { Boxes, Plus, Activity } from "lucide-react";
import { Shell, Metric, api, Export, start } from "./common";
import "./queue.css";

type Snapshot = {
  now: number;
  restarts: number;
  batch_size: number;
  totals: Record<string, number>;
  events: { seq: number; at: number; job: string; action: string }[];
  jobs: {
    id: string;
    priority: number;
    state: string;
    due: number;
    attempts: number;
    result: string | null;
  }[];
  workers: { name: string; seen: number }[];
};

function App() {
  const [operation, change] = useState("summary");
  const [data, set] = useState<Snapshot>();
  const [busy, lock] = useState(false);
  const [error, fail] = useState("");
  const [offline, disconnect] = useState(false);
  const [message, info] = useState("");
  const request = useRef(0);

  async function refresh() {
    const id = ++request.current;
    try {
      const next = await api<Snapshot>("jobs");
      if (id === request.current) {
        set(next);
        disconnect(false);
      }
    } catch {
      if (id === request.current) disconnect(true);
    }
  }

  useEffect(() => {
    let stopped = false,
      timer: number;
    async function tick() {
      if (!document.hidden) await refresh();
      if (!stopped) timer = window.setTimeout(tick, 2000);
    }
    void tick();
    return () => {
      stopped = true;
      window.clearTimeout(timer);
    };
  }, []);

  async function submit(form: HTMLFormElement) {
    const f = new FormData(form);
    const id = String(f.get("id")).trim() || crypto.randomUUID();
    const parts = String(f.get("values"))
      .trim()
      .split(/[,\s]+/);
    fail("");
    info("");
    if (parts.length > 10000 || !parts.every((v) => /^-?\d{1,8}$/.test(v))) {
      fail("Enter 1 to 10,000 integers of up to eight digits each.");
      return;
    }
    lock(true);
    try {
      await api("jobs", {
        id,
        operation,
        priority: Number(f.get("priority")),
        budget: Number(f.get("budget") || 1000),
        values: parts.map(Number),
      });
      form.reset();
      change("summary");
      info("Acknowledged · " + id);
      await refresh();
    } catch (e) {
      fail(String(e));
    } finally {
      lock(false);
    }
  }

  const totals = data?.totals || {};
  return (
    <Shell
      name="Leaseboard"
      icon={<Boxes />}
      area="Job operations"
      error={
        offline
          ? "Connection lost. Showing the last snapshot and retrying."
          : error
      }
      actions={
        <>
          <button onClick={() => refresh()}>Refresh</button>
          {data && <Export file="queue.json" data={data} />}
        </>
      }
    >
      <div className="row">
        <div>
          <small>SQLite / Local coordinator</small>
          <h1>Job queue</h1>
          <p>Submit a workload and track its execution across workers.</p>
        </div>
        <div className="end">
          <Activity size={16} />
          {offline
            ? "Offline"
            : data
              ? "Updated " + new Date(data.now * 1000).toLocaleTimeString()
              : "Connecting"}
        </div>
      </div>
      <div className="grid">
        <Metric
          label="Online workers"
          value={data?.workers.length ?? "–"}
          sub={(data?.restarts ?? 0) + " restarts · batch " + (data?.batch_size ?? "–")}
        />
        <Metric
          label="Outstanding"
          value={(totals.ready || 0) + (totals.leased || 0)}
          sub={(totals.leased || 0) + " leased"}
        />
        <Metric
          label="Completed"
          value={totals.done || 0}
          sub="Stored results"
        />
        <Metric
          label="Dead letters"
          value={totals.dead || 0}
          sub="Retry budget exhausted"
        />
      </div>
      {data && !data.workers.length && (
        <p className="box">
          No worker heartbeat. Start python worker.py --watch with the same
          APP_DB path. Pending jobs stay on disk.
        </p>
      )}
      <div className="split">
        <div className="stack">
          <section>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void submit(e.currentTarget);
              }}
            >
              <div className="pair">
                <label>
                  Operation
                  <select
                    name="operation"
                    value={operation}
                    onChange={(e) => change(e.target.value)}
                  >
                    <option value="latency">Latency budget</option>
                    <option value="summary">Summary statistics</option>
                    <option value="squares">Sum of squares</option>
                  </select>
                </label>
                <label>
                  Job ID (optional)
                  <input
                    name="id"
                    placeholder="Generate a unique ID"
                    maxLength={64}
                  />
                </label>
              </div>
              <div className="pair">
                <label>
                  Priority
                  <select name="priority">
                    <option value="0">Normal</option>
                    <option value="1">Elevated</option>
                    <option value="2">Urgent</option>
                  </select>
                </label>
                {operation === "latency" && (
                  <label>
                    Budget (ms)
                    <input
                      name="budget"
                      type="number"
                      min={1}
                      max={99999999}
                      defaultValue={1000}
                      required
                    />
                  </label>
                )}
              </div>
              <label>
                {operation === "latency"
                  ? "Request latencies (ms)"
                  : "Integers"}
                <textarea
                  name="values"
                  required
                  placeholder="Paste comma or whitespace separated values"
                />
              </label>
              <div className="row">
                <button className="primary" disabled={busy || offline}>
                  <Plus size={16} />
                  Submit job
                </button>
                <span role="status">{message}</span>
              </div>
            </form>
          </section>
          <article>
            <div className="pad row">
              <h2>Recent jobs</h2>
              <small className="end">Newest 100</small>
            </div>
            {(data?.jobs || []).map((j) => (
              <div className="line" key={j.id}>
                <div className="row">
                  <code>{j.id}</code>
                  <span
                    className={
                      "end tag " +
                      (j.state === "done"
                        ? "ok"
                        : j.state === "dead"
                          ? "bad"
                          : "")
                    }
                  >
                    {j.state}
                  </span>
                </div>
                <p>
                  {["Normal", "Elevated", "Urgent"][j.priority]} · Attempts ·{" "}
                  {j.attempts} / 3{" "}
                  {j.state === "leased" || (j.state === "ready" && j.due > 0)
                    ? " · " +
                      Math.max(0, Math.ceil(j.due - data!.now)) +
                      " s until eligible"
                    : ""}
                </p>
                {j.state === "done" && <pre>{j.result}</pre>}
              </div>
            ))}
            {data && !data.jobs.length && (
              <p className="line">No jobs submitted.</p>
            )}
          </article>
        </div>
        <article>
          <div className="pad stack">
            <h2>Worker activity</h2>
            {data?.workers.map((w) => (
              <div className="row" key={w.name}>
                <span className="tag ok">Online</span>
                <code>{w.name}</code>
              </div>
            ))}
          </div>
          <div className="scroll" style={{ maxHeight: 540 }}>
            {data?.events.map((e) => (
              <div key={e.seq} className="line">
                <small>{new Date(e.at * 1000).toLocaleString()}</small>
                <h3>{e.action}</h3>
                <code>{e.job}</code>
              </div>
            ))}
            {data && !data.events.length && (
              <p className="line">Waiting for activity.</p>
            )}
          </div>
        </article>
      </div>
    </Shell>
  );
}
start(App);
