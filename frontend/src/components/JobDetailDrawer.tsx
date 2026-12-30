import { X } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { Job, JobAttempt } from "../types";
import { StatusBadge } from "./StatusBadge";

interface JobDetailDrawerProps {
  job: Job | null;
  onClose: () => void;
}

export function JobDetailDrawer({ job, onClose }: JobDetailDrawerProps) {
  const [attempts, setAttempts] = useState<JobAttempt[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!job) return;
    setLoading(true);
    api
      .getAttempts(job.id)
      .then(setAttempts)
      .catch(() => setAttempts([]))
      .finally(() => setLoading(false));
  }, [job]);

  if (!job) return null;

  return (
    <div className="fixed inset-0 z-50 bg-black/60 flex justify-end">
      <div className="w-full max-w-xl bg-slate-900 border-l border-slate-800 h-full overflow-y-auto p-6">
        <div className="flex items-start justify-between mb-6">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <StatusBadge status={job.status} />
              <span className="text-xs text-slate-400">Priority {job.priority}</span>
            </div>
            <h2 className="font-mono text-sm text-slate-200 break-all">{job.id}</h2>
          </div>
          <button onClick={onClose} className="text-slate-400 hover:text-white">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="space-y-4 text-sm">
          <div className="rounded-lg bg-slate-950 border border-slate-800 p-3 space-y-1">
            <div className="text-xs text-slate-400">Target</div>
            <div className="font-mono text-xs break-all">
              {job.http_method} {job.target_url}
            </div>
            <div className="text-xs text-slate-400 pt-2">Idempotency Key</div>
            <div className="font-mono text-xs">{job.idempotency_key}</div>
            {job.last_error && (
              <>
                <div className="text-xs text-rose-400 pt-2">Last Error</div>
                <div className="text-xs text-rose-300">{job.last_error}</div>
              </>
            )}
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-2">
              Payload
            </h3>
            <pre className="rounded-lg bg-slate-950 border border-slate-800 p-3 text-xs overflow-x-auto">
              {JSON.stringify(job.payload, null, 2)}
            </pre>
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-2">
              Attempt Timeline ({attempts.length})
            </h3>
            {loading ? (
              <p className="text-xs text-slate-400">Loading attempts...</p>
            ) : attempts.length === 0 ? (
              <p className="text-xs text-slate-500">No delivery attempts recorded yet.</p>
            ) : (
              <div className="space-y-2">
                {attempts.map((a) => (
                  <div
                    key={a.id}
                    className="rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs"
                  >
                    <div className="flex justify-between mb-1">
                      <span className="font-semibold">Attempt #{a.attempt_number}</span>
                      <span className="text-slate-400">{a.duration_ms} ms</span>
                    </div>
                    <div className="text-slate-400">
                      Worker: <span className="font-mono text-slate-300">{a.worker_id}</span>
                    </div>
                    <div className="text-slate-400">
                      HTTP Status:{" "}
                      <span className={a.http_status && a.http_status < 300 ? "text-emerald-400" : "text-rose-400"}>
                        {a.http_status ?? "NETWORK_ERROR"}
                      </span>
                    </div>
                    {a.error_message && <div className="text-rose-300 mt-1">{a.error_message}</div>}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
