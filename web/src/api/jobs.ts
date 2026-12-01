import { apiRequest, buildQuery } from "./client";
import type {
  JobDetail,
  JobListResponse,
  StageEvent,
} from "./types";

export interface JobQuery {
  task_type?: string;
  status?: string;
  from?: string;
  to?: string;
  q?: string;
  offset?: number;
  limit?: number;
}

export function fetchJobs(query: JobQuery = {}) {
  return apiRequest<JobListResponse>(
    `/jobs${buildQuery({
      task_type: query.task_type,
      status: query.status,
      from: query.from,
      to: query.to,
      q: query.q,
      offset: query.offset ?? 0,
      limit: query.limit ?? 20,
    })}`,
  );
}

export function fetchJob(jobId: string) {
  return apiRequest<JobDetail>(`/jobs/${jobId}`);
}

export function fetchJobEvents(jobId: string, after = 0) {
  return apiRequest<{ job_id: string; items: StageEvent[]; after: number }>(
    `/jobs/${jobId}/events?after=${after}`,
  );
}

export function fetchJobArtifact(
  jobId: string,
  refId: string,
): Promise<{
  job_id: string;
  ref_id: string;
  filename: string;
  size_bytes: number;
  content: unknown;
}> {
  return apiRequest(`/jobs/${jobId}/artifacts/${refId}`);
}

export function fetchRagResult(jobId: string) {
  return fetchJobArtifact(jobId, "rag_result");
}
