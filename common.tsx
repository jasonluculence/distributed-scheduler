import React from "react";
import { createRoot } from "react-dom/client";
import { AlertCircle, ArrowUpRight, Download } from "lucide-react";
import "./style.css";

export async function api<T>(path: string, data?: unknown): Promise<T> {
  const r = await fetch(
    "/api/" + path,
    data === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        },
  );
  if (!r.ok) {
    const detail = (await r.json().catch(() => ({}))).detail;
    throw new Error(
      typeof detail === "string"
        ? detail
        : "Check your input or retry (" + r.status + ")",
    );
  }
  return r.json();
}
export function save(name: string, body: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([body], { type: "text/plain" }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}
export function Shell({
  name,
  area,
  children,
  actions,
  icon,
  error,
}: {
  name: string;
  area: string;
  children: React.ReactNode;
  actions?: React.ReactNode;
  icon: React.ReactNode;
  error?: string;
}) {
  return (
    <>
      <header>
        <nav>
          <b>
            {icon}
            {name}
          </b>
          <span>{area}</span>
          <div className="end">{actions}</div>
        </nav>
      </header>
      <main>
        {error && (
          <p role="alert">
            <AlertCircle size={16} />
            {error}
          </p>
        )}
        {children}
      </main>
      <footer>
        Local workspace · Data stays on this machine{" "}
        <a href="/api/health" target="_blank" rel="noreferrer">
          Service status <ArrowUpRight size={14} />
        </a>
      </footer>
    </>
  );
}
export function Metric({
  label,
  value,
  sub,
}: {
  label: string;
  value: React.ReactNode;
  sub: React.ReactNode;
}) {
  return (
    <section className="metric">
      <small>{label}</small>
      <strong>{value}</strong>
      <span>{sub}</span>
    </section>
  );
}
export function start(App: React.ComponentType) {
  createRoot(document.getElementById("root")!).render(<App />);
}
export function Export({ file, data }: { file: string; data: unknown }) {
  return (
    <button onClick={() => save(file, JSON.stringify(data, null, 2))}>
      <Download size={15} /> Export JSON
    </button>
  );
}
export async function read(file: File) {
  if (file.size > 1800000) throw Error("Choose a file under 1.8 MB");
  return file.text();
}
