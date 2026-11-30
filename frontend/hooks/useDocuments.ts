"use client";

import { useEffect } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  deleteDocument,
  listDocuments,
  reindexDocument,
  searchDocuments,
  uploadDocument,
} from "@/services/documents";
import type { DocumentResponse } from "@/services/documents";

const DOCUMENTS_KEY = ["documents"] as const;

export function useDocuments(params?: {
  subject_id?: string;
  status?: string;
  limit?: number;
  offset?: number;
}) {
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: [...DOCUMENTS_KEY, params],
    queryFn: () => listDocuments(params),
    refetchInterval: (q) => {
      // Poll every 3 s while any document is pending or processing
      const data = q.state.data;
      if (!data) return false;
      const needsPoll = data.items.some(
        (d: DocumentResponse) =>
          d.status === "pending" || d.status === "processing",
      );
      return needsPoll ? 3000 : false;
    },
  });
  return query;
}

export function useUploadDocument() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: uploadDocument,
    onSuccess: () => qc.invalidateQueries({ queryKey: DOCUMENTS_KEY }),
  });
}

export function useDeleteDocument() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: deleteDocument,
    onSuccess: () => qc.invalidateQueries({ queryKey: DOCUMENTS_KEY }),
  });
}

export function useReindexDocument() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: reindexDocument,
    onSuccess: () => qc.invalidateQueries({ queryKey: DOCUMENTS_KEY }),
  });
}

export function useSearchDocuments() {
  return useMutation({
    mutationFn: ({
      subjectId,
      query,
      topK,
    }: {
      subjectId: string;
      query: string;
      topK?: number;
    }) => searchDocuments(subjectId, query, topK),
  });
}
