import { api } from "@/services/http";
import type { LearningSession, Page, SessionDetail, SessionStatus } from "@/types/api";

export type SessionFilters = {
  subjectId?: string;
  status?: SessionStatus;
  limit?: number;
  offset?: number;
};

export function createSession(input: { subjectId: string; topicId?: string | null }) {
  return api<LearningSession>("sessions", {
    method: "POST",
    body: JSON.stringify({ subject_id: input.subjectId, topic_id: input.topicId ?? null }),
  });
}

export function listSessions(filters: SessionFilters = {}) {
  const query = new URLSearchParams();
  if (filters.subjectId) query.set("subject_id", filters.subjectId);
  if (filters.status) query.set("status", filters.status);
  if (filters.limit) query.set("limit", String(filters.limit));
  if (filters.offset) query.set("offset", String(filters.offset));
  const suffix = query.size ? `?${query}` : "";
  return api<Page<LearningSession>>(`sessions${suffix}`);
}

export function getSession(sessionId: string) {
  return api<SessionDetail>(`sessions/${sessionId}`);
}

export function endSession(sessionId: string) {
  return api<SessionDetail>(`sessions/${sessionId}/end`, { method: "POST" });
}

export function getSessionSummary(sessionId: string) {
  return api<{ session_id: string; status: SessionDetail["status"]; summary: SessionDetail["summary"] }>(`sessions/${sessionId}/summary`);
}
