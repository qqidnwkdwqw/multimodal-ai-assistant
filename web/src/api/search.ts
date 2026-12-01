import { apiRequest } from "./client";
import type {
  RagAskPayload,
  RetrievalMethod,
  SearchResponse,
} from "./types";

export interface SearchPayload {
  query: string;
  method: RetrievalMethod;
  top_k?: number;
  candidate_k?: number;
  rrf_k?: number;
  document_ids?: string[] | null;
}

export function search(payload: SearchPayload) {
  return apiRequest<SearchResponse>("/search", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function askRag(payload: RagAskPayload) {
  return apiRequest<{ job_id: string; task_type: string }>("/rag/ask", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function evaluateRagJob(
  jobId: string,
  kind: "faithfulness" | "answer_relevance" | "both",
) {
  return apiRequest<{ job_id: string; task_type: string }>(
    `/rag/jobs/${jobId}/evaluate`,
    {
      method: "POST",
      body: JSON.stringify({ kind }),
    },
  );
}
