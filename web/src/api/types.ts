/** 与后端 Pydantic Schema 对齐的 TypeScript 类型。 */

export interface ErrorDetail {
  code: string;
  message: string;
  detail?: unknown;
}

export interface ErrorEnvelope {
  error: ErrorDetail;
  request_id?: string | null;
}

export type JobStatus =
  | "queued"
  | "running"
  | "completed"
  | "failed"
  | "cancelled"
  | "interrupted";

export type RetrievalMethod = "bge" | "bm25" | "hybrid_rrf";

export interface JobSummary {
  job_id: string;
  task_type: string;
  status: JobStatus;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  input_summary: Record<string, unknown> | null;
  result_summary: Record<string, unknown> | null;
  error: { type: string; message: string } | null;
  trace_count: number;
}

export interface JobListResponse {
  items: JobSummary[];
  total: number;
  offset: number;
  limit: number;
}

export interface StageEvent {
  sequence: number;
  event_id: string;
  job_id: string;
  trace_id: string;
  stage_name: string;
  event_type: "started" | "progress" | "completed" | "failed" | "skipped";
  status: string;
  stage_instance_id: string | null;
  parent_stage_instance_id: string | null;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  input_summary: Record<string, unknown> | null;
  output_summary: Record<string, unknown> | null;
  metrics: Record<string, unknown> | null;
  artifact_refs: unknown[] | null;
  error: Record<string, unknown> | null;
  created_at: string;
}

export interface JobDetail extends JobSummary {
  traces: {
    trace_id: string;
    attempt_no: number;
    status: string;
    started_at: string | null;
    finished_at: string | null;
    duration_ms: number | null;
    event_count: number;
  }[];
  artifact_refs: {
    ref_id: string;
    kind: string;
    filename: string;
    description?: string;
  }[];
}

export interface DocumentSummary {
  document_id: string;
  original_filename: string;
  stored_filename: string;
  sha256: string;
  imported_at: string;
  status: string;
  page_count: number;
  chunk_count: number;
  settings: Record<string, unknown>;
}

export interface DocumentListResponse {
  items: DocumentSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface ChunkItem {
  chunk_id: string;
  document_id: string | null;
  document_filename: string;
  page_number: number | null;
  chunk_index: number;
  char_count: number;
  text: string;
}

export interface ChunkListResponse {
  document_id: string;
  items: ChunkItem[];
  total: number;
  offset: number;
  limit: number;
}

export interface SearchResultItem {
  rank: number;
  chunk_id: string;
  document_id: string | null;
  document_filename: string | null;
  page_number: number | null;
  text: string;
  score: number;
  retrieval_method: string;
  score_type: string | null;
  similarity?: number;
  bm25_score?: number;
  rrf_score?: number;
  dense_rank?: number | null;
  bm25_rank?: number | null;
}

export interface SearchResponse {
  results: SearchResultItem[];
  method: string;
  top_k: number;
  elapsed_ms: number;
  job_id: string;
}

export interface RagEvaluateOptions {
  faithfulness?: boolean;
  answer_relevance?: boolean;
}

export interface RagAskPayload {
  query: string;
  method: RetrievalMethod;
  top_k?: number;
  candidate_k?: number;
  rrf_k?: number;
  max_context_chars?: number;
  max_context_chunks?: number;
  min_overlap?: number;
  document_ids?: string[] | null;
  temperature?: number | null;
  max_tokens?: number | null;
  llm_model?: string;
  base_url?: string | null;
  evaluate?: RagEvaluateOptions;
  session_id?: string | null;
}

export interface EvidenceItem {
  evidence_id: string;
  chunk_id: string;
  document_id?: string;
  document_filename: string;
  page_number: number | null;
  text: string;
  retrieval_rank?: number;
  retrieval_method?: string;
  score?: number;
  is_truncated?: boolean;
}

export interface RagResult {
  status: string;
  answer?: string;
  query?: string;
  retrieval_method?: string;
  retrieval_results?: SearchResultItem[];
  evidences?: EvidenceItem[];
  available_evidence_ids?: string[];
  context_used_chars?: number;
  context_truncated?: boolean;
  citation_check?: Record<string, unknown> | null;
  faithfulness_evaluation?: Record<string, unknown>;
  answer_relevance_evaluation?: Record<string, unknown>;
  model?: string | null;
  usage?: Record<string, unknown> | null;
}

export interface SessionSummary {
  session_id: string;
  title: string;
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface SessionMessage {
  message_id: string;
  role: string;
  content: string;
  job_id: string | null;
  created_at: string;
}

export interface SessionDetail extends SessionSummary {
  messages: SessionMessage[];
}

export interface DatasetMeta {
  name: string;
  dataset_name: string | null;
  dataset_version: string | null;
  description: string | null;
  question_count: number | null;
  categories: Record<string, string> | null;
  source: "web" | "local";
  size_bytes: number;
}

export interface ReportSummary {
  report_id: string;
  name: string;
  source: "local" | "job";
  kind: string;
  created_at: string | null;
  size_bytes: number;
}

export interface ReportContent {
  report_id: string;
  name: string;
  info: Record<string, unknown>;
  summary: Record<string, unknown>;
  queries: Record<string, unknown>[] | null;
  total_queries: number | null;
  offset: number | null;
  limit: number | null;
}

export interface SystemStatus {
  status: string;
  version: string;
  python_version: string;
  started_at: string;
  resources: Record<string, unknown>;
  executor: Record<string, unknown>;
  web_config: Record<string, unknown>;
}

export interface SystemConfig {
  nlp_config: Record<string, Record<string, unknown>>;
  paths: Record<string, string | null>;
  web_config: Record<string, unknown>;
  llm_services: Record<
    string,
    { api_key_env: string; configured: boolean; model: string | null }
  >;
}

export interface ModuleNode {
  id: string;
  name: string;
  layer: string;
  description: string;
  interfaces: string[];
  depends_on: string[];
}

export interface ModuleGraph {
  layers: string[];
  nodes: ModuleNode[];
  edges: { source: string; target: string; label: string }[];
}
