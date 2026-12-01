import { apiRequest, buildQuery } from "./client";
import type {
  DatasetMeta,
  ReportContent,
  ReportSummary,
  RetrievalMethod,
} from "./types";

export function fetchDatasets() {
  return apiRequest<{ items: DatasetMeta[] }>("/evaluations/datasets");
}

export function fetchDataset(
  name: string,
  offset = 0,
  limit = 20,
) {
  return apiRequest<{
    name: string;
    meta: DatasetMeta;
    items: {
      query_id: string;
      query: string;
      category: string | null;
      relevant_chunks: Record<string, number>;
    }[];
    total: number;
    offset: number;
    limit: number;
  }>(`/evaluations/datasets/${name}${buildQuery({ offset, limit })}`);
}

export function uploadDataset(name: string, content: unknown) {
  return apiRequest<{ name: string; question_count: number }>(
    "/evaluations/datasets",
    {
      method: "POST",
      body: JSON.stringify({ name, content }),
    },
  );
}

export function deleteDataset(name: string) {
  return apiRequest<{ name: string; deleted: boolean }>(
    `/evaluations/datasets/${name}`,
    { method: "DELETE" },
  );
}

export function runRetrievalEval(dataset: string, topK = 5) {
  return apiRequest<{ job_id: string; task_type: string }>(
    "/evaluations/retrieval/run",
    {
      method: "POST",
      body: JSON.stringify({ dataset, top_k: topK }),
    },
  );
}

export function runRetrievalCompare(
  dataset: string,
  options: {
    topK?: number;
    candidateK?: number;
    rrfK?: number;
  } = {},
) {
  return apiRequest<{ job_id: string; task_type: string }>(
    "/evaluations/retrieval/compare",
    {
      method: "POST",
      body: JSON.stringify({
        dataset,
        top_k: options.topK ?? 5,
        candidate_k: options.candidateK ?? 20,
        rrf_k: options.rrfK ?? 60,
      }),
    },
  );
}

export interface RagBatchOptions {
  methods: RetrievalMethod[];
  topK?: number;
  candidateK?: number;
  rrfK?: number;
  maxContextChars?: number;
  maxContextChunks?: number;
  llmModel?: string;
  baseUrl?: string | null;
  maxTokens?: number;
  skipFaithfulness?: boolean;
  skipAnswerRelevance?: boolean;
  evaluatorModel?: string | null;
  limit?: number | null;
}

export function runRagBatch(dataset: string, options: RagBatchOptions) {
  return apiRequest<{ job_id: string; task_type: string }>(
    "/evaluations/rag/batch",
    {
      method: "POST",
      body: JSON.stringify({
        dataset,
        methods: options.methods,
        top_k: options.topK ?? 5,
        candidate_k: options.candidateK ?? 20,
        rrf_k: options.rrfK ?? 60,
        max_context_chars: options.maxContextChars ?? 4000,
        max_context_chunks: options.maxContextChunks ?? 3,
        llm_model: options.llmModel ?? "deepseek-flash",
        base_url: options.baseUrl ?? null,
        max_tokens: options.maxTokens ?? 4096,
        skip_faithfulness: options.skipFaithfulness ?? false,
        skip_answer_relevance: options.skipAnswerRelevance ?? false,
        evaluator_model: options.evaluatorModel ?? null,
        limit: options.limit ?? null,
      }),
    },
  );
}

export function fetchReports() {
  return apiRequest<{ items: ReportSummary[] }>("/evaluations/reports");
}

export function fetchReport(
  reportId: string,
  options: {
    includeQueries?: boolean;
    offset?: number;
    limit?: number;
  } = {},
) {
  return apiRequest<ReportContent>(
    `/evaluations/reports/${reportId}${buildQuery({
      include_queries: options.includeQueries,
      offset: options.offset ?? 0,
      limit: options.limit ?? 20,
    })}`,
  );
}

/** 生成报告下载地址（携带访问令牌时走受控下载）。 */
export function reportDownloadUrl(reportId: string): string {
  return `/api/v1/evaluations/reports/${reportId}?download=1`;
}
