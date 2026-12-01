import { apiRequest, buildQuery } from "./client";
import type {
  ChunkListResponse,
  DocumentListResponse,
  DocumentSummary,
} from "./types";

export function uploadDocument(
  file: File,
  options: { headerTexts?: string[]; idempotencyKey?: string } = {},
) {
  const form = new FormData();
  form.append("file", file);

  if (options.headerTexts?.length) {
    form.append("header_texts", JSON.stringify(options.headerTexts));
  }

  return apiRequest<{ job_id: string; task_type: string }>(
    "/documents",
    {
      method: "POST",
      body: form,
      idempotencyKey: options.idempotencyKey,
    },
  );
}

export function uploadDocumentsBatch(
  files: File[],
  options: { idempotencyKey?: string } = {},
) {
  const form = new FormData();

  for (const file of files) {
    form.append("files", file);
  }

  return apiRequest<{ job_id: string; task_type: string }>(
    "/documents/batch",
    {
      method: "POST",
      body: form,
      idempotencyKey: options.idempotencyKey,
    },
  );
}

export function checkDuplicate(file: File) {
  const form = new FormData();
  form.append("file", file);

  return apiRequest<{
    sha256: string;
    duplicate: boolean;
    existing_document: DocumentSummary | null;
  }>("/documents/check-duplicate", {
    method: "POST",
    body: form,
  });
}

export function importDirectory(path: string) {
  return apiRequest<{ job_id: string; task_type: string }>(
    "/documents/import-directory",
    {
      method: "POST",
      body: JSON.stringify({ path }),
    },
  );
}

export function syncRegistry() {
  return apiRequest<{ job_id: string }>("/documents/sync-registry", {
    method: "POST",
  });
}

export function fetchDocuments(
  query: { limit?: number; offset?: number; status?: string } = {},
) {
  return apiRequest<DocumentListResponse>(
    `/documents${buildQuery({
      limit: query.limit ?? 20,
      offset: query.offset ?? 0,
      status: query.status,
    })}`,
  );
}

export function fetchDocument(documentId: string) {
  return apiRequest<DocumentSummary>(`/documents/${documentId}`);
}

export function fetchChunks(
  documentId: string,
  offset = 0,
  limit = 50,
) {
  return apiRequest<ChunkListResponse>(
    `/documents/${documentId}/chunks${buildQuery({ offset, limit })}`,
  );
}

export function fetchArtifactSummary(
  documentId: string,
  artifactName: string,
) {
  return apiRequest<{
    document_id: string;
    artifact_name: string;
    summary: Record<string, unknown>;
  }>(`/documents/${documentId}/artifacts/${artifactName}/summary`);
}

export function deleteDocument(documentId: string) {
  return apiRequest<{
    document_id: string;
    deleted: boolean;
    message: string;
  }>(`/documents/${documentId}`, {
    method: "DELETE",
  });
}
