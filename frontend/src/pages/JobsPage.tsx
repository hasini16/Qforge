import { useEffect, useState } from "react";
import { api } from "../api/client";
import { JobDetailDrawer } from "../components/JobDetailDrawer";
import { StatusBadge } from "../components/StatusBadge";
import type { Job, JobStatus } from "../types";

export function JobsPage({ refreshKey }: { refreshKey: number }) {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [total, setTotal] = useState(0);
  const [statusFilter, setStatusFilter] = useState<JobStatus | "">("");
  const [selected, setSelected] = useState<Job | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = () => {
    setLoading(true);
    api
      .listJobs(statusFilter)
      .then((res) => {
        setJobs(res.items);
        setTotal(res.total);
        setError(null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load jobs."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [statusFilter, refreshKey]);

  const handleCancel = async (jobId: string) => {
    try {
      await api.cancelJob(jobId);
      load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to cancel job.");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">Jobs</h1>
          <p className="text-sm text-slate-400">{total} total records</p>
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value as JobStatus | "")}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm"
        >
          <option value="">All Statuses</option>
          <option value="PENDING">PENDING</option>
          <option value="PROCESSING">PROCESSING</option>
          <option value="SUCCEEDED">SUCCEEDED</option>
          <option value="DEAD">DEAD</option>
          <option value="CANCELLED">CANCELLED</option>
        </select>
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
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Target URL</th>
              <th className="px-4 py-3">Idempotency Key</th>
              <th className="px-4 py-3">Attempts</th>
              <th className="px-4 py-3">Priority</th>
              <th className="px-4 py-3">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800">
            {loading ? (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-slate-400">
                  Loading...
                </td>
              </tr>
            ) : jobs.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center text-slate-400">
                  No jobs match this filter.
                </td>
              </tr>
            ) : (
              jobs.map((job) => (
                <tr key={job.id} className="bg-slate-950/50 hover:bg-slate-900/60">
                  <td className="px-4 py-3">
                    <StatusBadge status={job.status} />
                  </td>
                  <td className="px-4 py-3 font-mono text-xs max-w-xs truncate">
                    {job.target_url}
                  </td>
                  <td className="px-4 py-3 font-mono text-xs">{job.idempotency_key}</td>
                  <td className="px-4 py-3 text-xs">
                    {job.attempt_count}/{job.max_attempts}
                  </td>
                  <td className="px-4 py-3 text-xs">{job.priority}</td>
                  <td className="px-4 py-3 space-x-2 whitespace-nowrap">
                    <button
                      onClick={() => setSelected(job)}
                      className="text-xs text-indigo-400 hover:text-indigo-300"
                    >
                      Inspect
                    </button>
                    {job.status === "PENDING" && (
                      <button
                        onClick={() => handleCancel(job.id)}
                        className="text-xs text-rose-400 hover:text-rose-300"
                      >
                        Cancel
                      </button>
                    )}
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
