import { api } from "@/services/http";
import type { Page } from "@/types/api";

export interface DocumentResponse {
  id: string;
  subject_id: string;
  title: string;
  description: string | null;
  file_name: string;
  source: string | null;
  status: "pending" | "processing" | "indexed" | "failed";
  error_message: string | null;
  created_at: string;
}

export interface ChunkResponse {
  id: string;
  document_id: string;
  content: string;
  chunk_index: number;
  created_at: string;
}

export interface RetrievedChunkResponse {
  chunk_id: string;
  document_id: string;
  title: string;
  score: number;
  content: string;
}

export function listDocuments(params?: {
  subject_id?: string;
  status?: string;
  limit?: number;
  offset?: number;
}): Promise<Page<DocumentResponse>> {
  const q = new URLSearchParams();
  if (params?.subject_id) q.set("subject_id", params.subject_id);
  if (params?.status) q.set("status", params.status);
  if (params?.limit) q.set("limit", String(params.limit));
  if (params?.offset) q.set("offset", String(params.offset));
  const qs = q.toString();
  return api<Page<DocumentResponse>>(`documents${qs ? `?${qs}` : ""}`);
}

export function getDocument(documentId: string): Promise<DocumentResponse> {
  return api<DocumentResponse>(`documents/${documentId}`);
}

export function getDocumentChunks(
  documentId: string,
  limit = 20,
  offset = 0,
): Promise<Page<ChunkResponse>> {
  return api<Page<ChunkResponse>>(
    `documents/${documentId}/chunks?limit=${limit}&offset=${offset}`,
  );
}

export async function uploadDocument(form: FormData): Promise<DocumentResponse> {
  const res = await fetch("/api/proxy/documents", {
    method: "POST",
    body: form,
    // DO NOT set Content-Type — browser sets multipart boundary automatically
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = body?.error ?? {};
    throw Object.assign(new Error(err.message ?? "Upload failed"), {
      status: res.status,
      code: err.code ?? "UNKNOWN",
    });
  }
  return body as DocumentResponse;
}

export function deleteDocument(documentId: string): Promise<void> {
  return api<void>(`documents/${documentId}`, { method: "DELETE" });
}

export function reindexDocument(documentId: string): Promise<DocumentResponse> {
  return api<DocumentResponse>(`documents/${documentId}/reindex`, {
    method: "POST",
  });
}

export function searchDocuments(
  subjectId: string,
  query: string,
  topK = 4,
): Promise<RetrievedChunkResponse[]> {
  return api<RetrievedChunkResponse[]>("documents/search", {
    method: "POST",
    body: JSON.stringify({ subject_id: subjectId, query, top_k: topK }),
  });
}
