import { RotateCcw } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../api/client";
import { JobDetailDrawer } from "../components/JobDetailDrawer";
import type { Job } from "../types";

export function DlqPage({ refreshKey }: { refreshKey: number }) {
  const [items, setItems] = useState<Job[]>([]);
  const [selected, setSelected] = useState<Job | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = () => {
    setLoading(true);
    api
      .listDlq()
      .then((res) => {
        setItems(res.items);
        setError(null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load DLQ."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [refreshKey]);

  const handleReplay = async (jobId: string) => {
    try {
      await api.replayDlqJob(jobId);
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Replay failed.");
    }
  };

  const handleReplayAll = async () => {
    if (items.length === 0) return;
    try {
      await api.replayDlqBatch(items.map((j) => j.id));
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Batch replay failed.");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold">Dead-Letter Queue</h1>
          <p className="text-sm text-slate-400">
            Jobs that exhausted retries or returned non-retryable 4xx errors.
          </p>
        </div>
        <button
          disabled={items.length === 0}
          onClick={handleReplayAll}
          className="flex items-center gap-2 rounded-lg bg-indigo-600 px-3 py-2 text-sm font-medium hover:bg-indigo-500 disabled:opacity-40"
        >
          <RotateCcw className="h-4 w-4" /> Replay All ({items.length})
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      <div className="overflow-x-auto rounded-xl border border-slate-800">
        <table className="w-full text-sm text-left">
          <thead className="bg-slate-900 text-xs uppercase text-slate-400">
            <tr>
              <th className="px-4 py-3">Target URL</th>
              <th className="px-4 py-3">Last Error</th>
              <th className="px-4 py-3">HTTP</th>
              <th className="px-4 py-3">Attempts</th>
              <th className="px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800">
            {loading ? (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-slate-400">
                  Loading...
                </td>
              </tr>
            ) : items.length === 0 ? (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-emerald-400">
                  DLQ is clean — zero dead jobs.
                </td>
              </tr>
            ) : (
              items.map((job) => (
                <tr key={job.id} className="bg-slate-950/50">
                  <td className="px-4 py-3 font-mono text-xs max-w-xs truncate">
                    {job.target_url}
                  </td>
                  <td className="px-4 py-3 text-xs text-rose-300 max-w-md truncate">
                    {job.last_error ?? "Unknown error"}
                  </td>
                  <td className="px-4 py-3 text-xs">{job.last_http_status ?? "-"}</td>
                  <td className="px-4 py-3 text-xs">{job.attempt_count}</td>
                  <td className="px-4 py-3 space-x-3 whitespace-nowrap">
                    <button
                      onClick={() => setSelected(job)}
                      className="text-xs text-indigo-400 hover:text-indigo-300"
                    >
                      Inspect
                    </button>
                    <button
                      onClick={() => handleReplay(job.id)}
                      className="text-xs text-emerald-400 hover:text-emerald-300"
                    >
                      Replay
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <JobDetailDrawer job={selected} onClose={() => setSelected(null)} />
    </div>
  );
}
