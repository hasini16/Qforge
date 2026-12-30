import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { CircuitStatus, QueueStats } from "../types";

export function DashboardPage({ refreshKey }: { refreshKey: number }) {
  const [stats, setStats] = useState<QueueStats | null>(null);
  const [circuits, setCircuits] = useState<CircuitStatus[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const load = () => {
      Promise.all([api.stats(), api.circuits()])
        .then(([s, c]) => {
          setStats(s);
          setCircuits(c);
          setError(null);
        })
        .catch((err) => setError(err instanceof Error ? err.message : "Failed to load stats."));
    };
    load();
    const id = setInterval(load, 5000);
    return () => clearInterval(id);
  }, [refreshKey]);

  const cards = [
    { label: "Total Jobs", value: stats?.total ?? "-", accent: "text-white" },
    { label: "Pending", value: stats?.pending ?? "-", accent: "text-amber-300" },
    { label: "Processing", value: stats?.processing ?? "-", accent: "text-sky-300" },
    { label: "Succeeded", value: stats?.succeeded ?? "-", accent: "text-emerald-300" },
    { label: "Dead (DLQ)", value: stats?.dead ?? "-", accent: "text-rose-300" },
  ];

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold">Queue Overview</h1>
        <p className="text-sm text-slate-400">Live counts refresh every 5 seconds.</p>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
        {cards.map((card) => (
          <div
            key={card.label}
            className="rounded-xl border border-slate-800 bg-slate-900/70 p-4"
          >
            <div className="text-xs text-slate-400">{card.label}</div>
            <div className={`text-3xl font-bold mt-2 ${card.accent}`}>{card.value}</div>
          </div>
        ))}
      </div>

      <section>
        <h2 className="text-lg font-semibold mb-3">Host Circuit Breakers</h2>
        {circuits.length === 0 ? (
          <div className="rounded-xl border border-slate-800 bg-slate-900/40 p-6 text-sm text-slate-400">
            No host circuit events tracked yet.
          </div>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-slate-800">
            <table className="w-full text-sm text-left">
              <thead className="bg-slate-900 text-xs uppercase text-slate-400">
                <tr>
                  <th className="px-4 py-3">Host</th>
                  <th className="px-4 py-3">State</th>
                  <th className="px-4 py-3">Failures</th>
                  <th className="px-4 py-3">Recovery Timeout</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800">
                {circuits.map((c) => (
                  <tr key={c.host} className="bg-slate-950/60">
                    <td className="px-4 py-3 font-mono text-xs">{c.host}</td>
                    <td className="px-4 py-3">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                          c.state === "OPEN"
                            ? "bg-rose-500/20 text-rose-300"
                            : c.state === "HALF_OPEN"
                            ? "bg-amber-500/20 text-amber-300"
                            : "bg-emerald-500/20 text-emerald-300"
                        }`}
                      >
                        {c.state}
                      </span>
                    </td>
                    <td className="px-4 py-3">{c.failure_count}</td>
                    <td className="px-4 py-3">{c.recovery_timeout_sec}s</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
