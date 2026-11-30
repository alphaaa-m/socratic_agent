"use client";

import { useState } from "react";

import { useSubjects } from "@/hooks/useSubjects";
import { useSearchDocuments } from "@/hooks/useDocuments";
import type { RetrievedChunkResponse } from "@/services/documents";
import { displaySubjectName } from "@/lib/subject-display";

export function RetrievalTester() {
  const { data: subjects, isLoading: subjectsLoading, error: subjectsError } = useSubjects();
  const search = useSearchDocuments();

  const [subjectId, setSubjectId] = useState("");
  const [query, setQuery] = useState("");
  const [topK, setTopK] = useState(4);
  const [validationError, setValidationError] = useState<string | null>(null);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (!subjectId || !query.trim()) {
      setValidationError("Select a subject and enter a search query.");
      return;
    }
    if (!Number.isInteger(topK) || topK < 1 || topK > 20) {
      setValidationError("Top K must be a whole number between 1 and 20.");
      return;
    }
    setValidationError(null);
    search.reset();
    search.mutate({ subjectId, query: query.trim(), topK });
  };

  return (
    <div style={{ border: "1px solid #e5e7eb", borderRadius: 8, padding: 16 }}>
      <h3 style={{ margin: "0 0 12px" }}>Retrieval Tester</h3>

      <form onSubmit={handleSearch} style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "flex-end" }}>
        <label>
          Subject
          <select value={subjectId} onChange={(e) => setSubjectId(e.target.value)} required disabled={subjectsLoading || !!subjectsError}>
            <option value="">Select…</option>
            {subjects?.map((s) => (
              <option key={s.id} value={s.id}>
                {displaySubjectName(s.name)}
              </option>
            ))}
          </select>
        </label>

        <label style={{ flex: 1 }}>
          Query
          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search query…"
            required
            minLength={1}
            maxLength={1000}
          />
        </label>

        <label>
          Top K
          <input
            type="number"
            value={topK}
            onChange={(e) => setTopK(Number(e.target.value))}
            min={1}
            max={20}
            step={1}
            required
            style={{ width: 60 }}
          />
        </label>

        <button type="submit" disabled={search.isPending}>
          {search.isPending ? "Searching…" : "Search"}
        </button>
      </form>

      {subjectsLoading && <p className="muted">Loading subjects…</p>}
      {subjectsError && <p className="form-error" role="alert">{subjectsError.message}</p>}
      {validationError && <p className="form-error" role="alert">{validationError}</p>}
      {search.isError && (
        <p style={{ color: "red", marginTop: 8 }}>
          Search failed: {search.error instanceof Error ? search.error.message : "Unknown error"}
        </p>
      )}

      {search.isSuccess && (
        <div style={{ marginTop: 12 }}>
          {search.data.length === 0 ? (
            <p style={{ color: "#666" }}>No results found.</p>
          ) : (
            <div>
              <p style={{ fontWeight: 600 }}>{search.data.length} result(s):</p>
              {search.data.map((chunk: RetrievedChunkResponse, idx: number) => (
                <div
                  key={chunk.chunk_id}
                  style={{
                    border: "1px solid #d1d5db",
                    borderRadius: 6,
                    padding: 12,
                    marginTop: 8,
                    backgroundColor: "#f9fafb",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                    <strong>
                      [{idx + 1}] {chunk.title}
                    </strong>
                    <span style={{ color: "#6b7280", fontSize: 13 }}>
                      Score: {chunk.score.toFixed(3)}
                    </span>
                  </div>
                  <p style={{ margin: 0, fontSize: 13, whiteSpace: "pre-wrap" }}>
                    {chunk.content.slice(0, 400)}
                    {chunk.content.length > 400 && "…"}
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
