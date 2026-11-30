"use client";

import { useState } from "react";

import { useDocuments, useDeleteDocument, useReindexDocument } from "@/hooks/useDocuments";
import type { DocumentResponse } from "@/services/documents";

const statusColors: Record<DocumentResponse["status"], string> = {
  pending: "#f59e0b",
  processing: "#3b82f6",
  indexed: "#22c55e",
  failed: "#ef4444",
};

export function DocumentTable() {
  const { data, isLoading, error } = useDocuments();
  const deleteMut = useDeleteDocument();
  const reindexMut = useReindexDocument();
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  if (isLoading) return <p>Loading documents…</p>;
  if (error) return <p className="form-error" role="alert">Failed to load documents: {error.message}</p>;
  if (!data || data.items.length === 0) return <p>No documents uploaded yet.</p>;

  const handleDelete = async (id: string) => {
    if (confirmDeleteId !== id) {
      setConfirmDeleteId(id);
      return;
    }
    setActionError(null);
    try {
      await deleteMut.mutateAsync(id);
    } catch (reason) {
      setActionError(reason instanceof Error ? reason.message : "Could not delete the document.");
    } finally {
      setConfirmDeleteId(null);
    }
  };

  const handleReindex = async (id: string) => {
    setActionError(null);
    try {
      await reindexMut.mutateAsync(id);
    } catch (reason) {
      setActionError(reason instanceof Error ? reason.message : "Could not re-index the document.");
    }
  };

  return (
    <div>
      <h2>Documents ({data.total})</h2>
      {actionError && <p className="form-error" role="alert">{actionError}</p>}
      <table style={{ width: "100%", borderCollapse: "collapse" }}>
        <thead>
          <tr>
            <th style={th}>Title</th>
            <th style={th}>File</th>
            <th style={th}>Status</th>
            <th style={th}>Created</th>
            <th style={th}>Actions</th>
          </tr>
        </thead>
        <tbody>
          {data.items.map((doc: DocumentResponse) => (
            <tr key={doc.id}>
              <td style={td}>{doc.title}</td>
              <td style={td}>{doc.file_name}</td>
              <td style={td}>
                <span
                  aria-label={`Status: ${doc.status}`}
                  style={{
                    display: "inline-block",
                    padding: "2px 8px",
                    borderRadius: 4,
                    color: "#fff",
                    backgroundColor: statusColors[doc.status] || "#888",
                    fontSize: 12,
                    fontWeight: 600,
                  }}
                >
                  {doc.status}
                </span>
                {doc.status === "failed" && doc.error_message && (
                  <span style={{ display: "block", color: "red", fontSize: 11, marginTop: 2 }}>
                    {doc.error_message}
                  </span>
                )}
              </td>
              <td style={td}>{new Date(doc.created_at).toLocaleDateString()}</td>
              <td style={td}>
                <button
                  type="button"
                  onClick={() => void handleReindex(doc.id)}
                  disabled={reindexMut.isPending || doc.status === "processing" || doc.status === "pending"}
                  style={{ marginRight: 8 }}
                >
                  Re-index
                </button>
                <button
                  type="button"
                  onClick={() => void handleDelete(doc.id)}
                  disabled={deleteMut.isPending || doc.status === "processing" || doc.status === "pending"}
                  style={{ color: confirmDeleteId === doc.id ? "white" : "red", backgroundColor: confirmDeleteId === doc.id ? "red" : undefined }}
                >
                  {confirmDeleteId === doc.id ? "Confirm Delete" : "Delete"}
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const th: React.CSSProperties = {
  textAlign: "left",
  padding: "8px 12px",
  borderBottom: "2px solid #e5e7eb",
};

const td: React.CSSProperties = {
  padding: "8px 12px",
  borderBottom: "1px solid #e5e7eb",
};
