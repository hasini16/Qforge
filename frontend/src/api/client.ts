import type {
  AuthResponse,
  CircuitStatus,
  CreateJobPayload,
  Job,
  JobAttempt,
  JobListResponse,
  JobStatus,
  QueueStats,
  Tenant,
} from "../types";

const BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/+$/, "");
const TOKEN_KEY = "queueforge_jwt";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(init.headers);
  if (!headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${BASE_URL}${path}`, { ...init, headers });
  if (res.status === 401) {
    clearToken();
  }
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) detail = String(data.detail);
    } catch {
      // ignore non-JSON error body
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export const api = {
  register: (email: string, password: string) =>
    request<AuthResponse>("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  login: (email: string, password: string) =>
    request<AuthResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  me: () => request<Tenant>("/api/v1/auth/me"),
  stats: () => request<QueueStats>("/api/v1/ops/stats"),
  circuits: () => request<CircuitStatus[]>("/api/v1/ops/circuits"),
  listJobs: (status?: JobStatus | "", limit = 50, offset = 0) => {
    const params = new URLSearchParams({ limit: String(limit), offset: String(offset) });
    if (status) params.set("status", status);
    return request<JobListResponse>(`/api/v1/jobs?${params.toString()}`);
  },
  submitJob: (payload: CreateJobPayload) =>
    request<Job>("/api/v1/jobs", {
      method: "POST",
      headers: { "Idempotency-Key": payload.idempotency_key },
      body: JSON.stringify(payload),
    }),
  getAttempts: (jobId: string) => request<JobAttempt[]>(`/api/v1/jobs/${jobId}/attempts`),
  cancelJob: (jobId: string) =>
    request<Job>(`/api/v1/jobs/${jobId}/cancel`, { method: "POST" }),
  listDlq: (limit = 50, offset = 0) =>
    request<JobListResponse>(`/api/v1/dlq?limit=${limit}&offset=${offset}`),
  replayDlqJob: (jobId: string) =>
    request<Job>(`/api/v1/dlq/${jobId}/replay`, { method: "POST" }),
  replayDlqBatch: (jobIds: string[]) =>
    request<{ replayed_count: number; replayed_ids: string[]; skipped_ids: string[] }>(
      "/api/v1/dlq/replay-batch",
      {
        method: "POST",
        body: JSON.stringify({ job_ids: jobIds }),
      }
    ),
};
