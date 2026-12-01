import { apiRequest, buildQuery } from "./client";
import type { SessionDetail, SessionSummary } from "./types";

export function fetchSessions(offset = 0, limit = 50) {
  return apiRequest<{
    items: SessionSummary[];
    total: number;
    offset: number;
    limit: number;
  }>(`/rag/sessions${buildQuery({ offset, limit })}`);
}

export function createSession(title = "新会话") {
  return apiRequest<SessionDetail>("/rag/sessions", {
    method: "POST",
    body: JSON.stringify({ title }),
  });
}

export function fetchSession(sessionId: string) {
  return apiRequest<SessionDetail>(`/rag/sessions/${sessionId}`);
}

export function deleteSession(sessionId: string) {
  return apiRequest<{ session_id: string; deleted: boolean }>(
    `/rag/sessions/${sessionId}`,
    { method: "DELETE" },
  );
}
