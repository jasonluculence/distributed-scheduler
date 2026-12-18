import React, { useState, useEffect } from "react";
import { Shell, api, Export, start } from "./common";
import { Boxes, Clock3, HardDrive, Plus, Play } from "lucide-react";
import "./queue.css";
type Job = {
  id: string;
  state: string;
  due: number;
  attempts: number;
  result: string | null;
  payload: string;
};
type Lab = {
  now: number;
  workers: Record<string, string>;
  jobs: Job[];
  events: { at: number; job: string; detail: string; ok: boolean }[];
};
function App() {
  const [lab, set] = useState<Lab>({
      now: 0,
      jobs: [],
      workers: {},
      events: [],
    }),
    [error, fail] = useState(""),
    [busy, lock] = useState(true);
  async function run(...steps: object[]) {
    lock(true);
    fail("");
    try {
      if (!steps.length) set(await api("lab"));
      for (const step of steps) set(await api("lab", step));
    } catch (e) {
      fail(String(e));
    } finally {
      lock(false);
    }
  }
  useEffect(() => {
    void run();
  }, []);
  const { workers, jobs, events, now } = lab;
  const act = (action: string, worker: string) => run({ action, worker });
  const empty = !jobs.length;
  function replay() {
    void run(
      { action: "submit" },
      { action: "claim" },
      { action: "advance", seconds: 30 },
      { action: "claim", worker: "B" },
      { action: "done" },
    );
  }
  return (
    <Shell
      name="Leaseboard"
      area="Queue simulator"
      icon={<Boxes />}
      error={error}
      actions={
        <>
          <button onClick={() => run()} disabled={busy}>
            Refresh
          </button>
          <Export file="experiment.json" data={lab} />
        </>
      }
    >
      <div className="row">
        <div>
          <small>Experiment / Single coordinator</small>
          <h1>Lease recovery</h1>
          <p>
            Control two workers and a simulated clock. Each claim lasts 30
            seconds.
          </p>
        </div>
        <div className="end clock">
          <Clock3 size={19} />
          <b className="mono">T + {now}s</b>
          {[2, 5, 30].map((seconds) => (
            <button
              disabled={busy}
              key={seconds}
              onClick={() => run({ action: "advance", seconds })}
            >
              +{seconds}s
            </button>
          ))}
        </div>
      </div>
      <section className="row hint">
        {empty ? (
          <>
            <p>See what happens when A finishes after B takes over.</p>
            <button className="primary end" disabled={busy} onClick={replay}>
              <Play size={15} />
              Run late worker demo
            </button>
          </>
        ) : (
          <>
            <b>
              {jobs.filter((j) => j.state === "done").length} / {jobs.length}{" "}
              completed
            </b>
            <p>
              {events[0]?.ok === false
                ? "Stale result rejected. The current lease is unaffected."
                : "Expired leases are reassigned on the next claim."}
            </p>
          </>
        )}
      </section>
      <div className="split">
        <div className="stack">
          <div className="pair">
            {["A", "B"].map((w) => (
              <section key={w} className="stack" aria-label={"Worker " + w}>
                <div className="row">
                  <HardDrive size={20} />
                  <h2>Worker {w}</h2>
                  <span className={"tag end " + (workers[w] ? "ok" : "")}>
                    {workers[w] ? "Holding token" : "Idle"}
                  </span>
                </div>
                <code>{workers[w] || "Waiting for a claim"}</code>
                {workers[w] ? (
                  <div className="row">
                    {["done", "heartbeat", "fail"].map((a, i) => (
                      <button
                        key={a}
                        disabled={busy}
                        onClick={() => act(a, w)}
                        className={!i ? "primary" : ""}
                      >
                        {["Complete", "Renew", "Fail"][i]}
                      </button>
                    ))}
                  </div>
                ) : (
                  <button
                    onClick={() => act("claim", w)}
                    disabled={busy || empty}
                  >
                    Claim job
                  </button>
                )}
              </section>
            ))}
          </div>
          <article>
            <div className="row pad">
              <h2>Job queue</h2>
              <small className="end">3 attempts max</small>
            </div>
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    {["ID", "State", "Attempts", "Due in", "Result"].map(
                      (c) => (
                        <th key={c}>{c}</th>
                      ),
                    )}
                  </tr>
                </thead>
                <tbody>
                  {jobs.map((j) => (
                    <tr key={j.id}>
                      <td title={j.payload}>{j.id}</td>
                      <td>
                        <span
                          className={
                            "tag " +
                            (j.state === "dead"
                              ? "bad"
                              : j.state === "done"
                                ? "ok"
                                : "")
                          }
                        >
                          {j.state === "leased" && j.due <= now
                            ? "expired"
                            : j.state}
                        </span>
                      </td>
                      <td>{j.attempts}</td>
                      <td>
                        {["dead", "done"].includes(j.state)
                          ? "—"
                          : Math.max(0, j.due - now) + "s"}
                      </td>
                      <td>{j.state === "done" ? j.result : "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {empty && (
              <p className="pad">Submit an integer batch or run the example.</p>
            )}
          </article>
          <section>
            <h2>Submit a batch</h2>
            <p>Workload · Sum of squares</p>
            <form
              style={{ marginTop: 14 }}
              key={jobs.length}
              onSubmit={(e) => {
                e.preventDefault();
                const f = new FormData(e.currentTarget);
                const values = String(f.get("values"))
                  .split(",")
                  .map((s) => s.trim());
                if (!values.every((v) => /^-?\d{1,8}$/.test(v)))
                  return fail(
                    "Enter comma-separated integers, up to eight digits each.",
                  );
                void run({
                  action: "submit",
                  job: f.get("job"),
                  values: values.map(Number),
                });
              }}
            >
              <div className="pair">
                <label>
                  Job ID
                  <input
                    name="job"
                    defaultValue={"batch-" + (jobs.length + 1)}
                    required
                  />
                </label>
                <label>
                  Integers
                  <input name="values" required defaultValue="3, 4" />
                </label>
              </div>
              <button disabled={busy} className="primary">
                <Plus size={15} />
                Submit
              </button>
            </form>
          </section>
        </div>
        <article>
          <div className="pad row">
            <h2>Event log</h2>
            <small className="end">Newest first</small>
          </div>
          <div className="scroll" style={{ maxHeight: 570 }}>
            {events.map((e, i) => (
              <div className="line" key={i}>
                <div className="row">
                  <small>T + {e.at}s</small>
                  <code className="end">{e.job}</code>
                </div>
                <b className={!e.ok ? "bad" : ""}>{e.detail}</b>
              </div>
            ))}
          </div>
          {!events.length && (
            <p className="line">Your experiment will appear here.</p>
          )}
        </article>
      </div>
    </Shell>
  );
}
start(App);
