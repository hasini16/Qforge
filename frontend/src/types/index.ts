export type JobStatus = "PENDING" | "PROCESSING" | "SUCCEEDED" | "DEAD" | "CANCELLED";

export interface Tenant {
  id: string;
  email: string;
  api_key_prefix: string | null;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  tenant: Tenant;
  webhook_secret?: string | null;
}

export interface Job {
  id: string;
  tenant_id: string;
  idempotency_key: string;
  target_url: string;
  http_method: string;
  payload: Record<string, unknown>;
  headers: Record<string, string>;
  status: JobStatus;
  priority: number;
  max_attempts: number;
  attempt_count: number;
  scheduled_at: string;
  locked_by: string | null;
  locked_at: string | null;
  lease_expires_at: string | null;
  last_error: string | null;
  last_http_status: number | null;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface JobAttempt {
  id: string;
  job_id: string;
  attempt_number: number;
  worker_id: string;
  http_status: number | null;
  duration_ms: number;
  response_snippet: string | null;
  error_message: string | null;
  created_at: string;
}

export interface JobListResponse {
  items: Job[];
  total: number;
  limit: number;
  offset: number;
}

export interface QueueStats {
  pending: number;
  processing: number;
  succeeded: number;
  dead: number;
  cancelled: number;
  total: number;
}

export interface CircuitStatus {
  host: string;
  state: "CLOSED" | "OPEN" | "HALF_OPEN";
  failure_count: number;
  opened_at: number | null;
  recovery_timeout_sec: number;
}

export interface CreateJobPayload {
  target_url: string;
  http_method: "POST" | "PUT" | "PATCH";
  payload: Record<string, unknown>;
  idempotency_key: string;
  priority: number;
  max_attempts: number;
  delay_seconds?: number;
}
