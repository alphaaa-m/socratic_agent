"use client";

import { useRef, useState } from "react";

import { useSubjects } from "@/hooks/useSubjects";
import { useUploadDocument } from "@/hooks/useDocuments";
import { displaySubjectName } from "@/lib/subject-display";

const ALLOWED_EXTENSIONS = [".pdf", ".txt", ".md"];
const ALLOWED_MIME_TYPES: Record<string, string[]> = {
  pdf: ["application/pdf"],
  txt: ["text/plain"],
  md: ["text/markdown", "text/x-markdown", "text/plain"],
};
// Allow space for multipart metadata in the Vercel function request.
const MAX_FILE_SIZE_MB = process.env.NODE_ENV === "production" ? 4 : 10;

export function DocumentUploadForm() {
  const { data: subjects, isLoading: subjectsLoading, error: subjectsError } = useSubjects();
  const upload = useUploadDocument();
  const fileRef = useRef<HTMLInputElement>(null);

  const [subjectId, setSubjectId] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [source, setSource] = useState("");
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    const file = fileRef.current?.files?.[0];
    if (!file) {
      setError("Please select a file.");
      return;
    }

    // Client-side validation
    const ext = file.name.split(".").pop()?.toLowerCase();
    if (!ext || !ALLOWED_EXTENSIONS.includes(`.${ext}`)) {
      setError(`Allowed file types: ${ALLOWED_EXTENSIONS.join(", ")}`);
      return;
    }
    if (file.type && !ALLOWED_MIME_TYPES[ext]?.includes(file.type.toLowerCase())) {
      setError("The selected file's MIME type does not match its extension.");
      return;
    }
    if (file.size > MAX_FILE_SIZE_MB * 1024 * 1024) {
      setError(`File must be ${MAX_FILE_SIZE_MB} MB or smaller.`);
      return;
    }
    if (!subjectId) {
      setError("Please select a subject.");
      return;
    }
    if (!title.trim()) {
      setError("Title is required.");
      return;
    }

    const form = new FormData();
    form.append("file", file);
    form.append("subject_id", subjectId);
    form.append("title", title.trim());
    if (description.trim()) form.append("description", description.trim());
    if (source.trim()) form.append("source", source.trim());

    try {
      await upload.mutateAsync(form);
      // Reset form
      setTitle("");
      setDescription("");
      setSource("");
      if (fileRef.current) fileRef.current.value = "";
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Upload failed.";
      setError(msg);
    }
  };

  return (
    <form className="admin-form" onSubmit={handleSubmit}>
      <h2 style={{ margin: 0 }}>Upload Document</h2>
      {subjectsLoading && <p className="muted">Loading subjects…</p>}
      {subjectsError && <p className="form-error" role="alert">{subjectsError.message}</p>}

      <label>
        Subject
        <select value={subjectId} onChange={(e) => setSubjectId(e.target.value)} required disabled={subjectsLoading || !!subjectsError}>
          <option value="">Select subject…</option>
          {subjects?.map((s) => (
            <option key={s.id} value={s.id}>
              {displaySubjectName(s.name)}
            </option>
          ))}
        </select>
      </label>

      <label>
        Title
        <input
          type="text"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="Document title"
          required
          maxLength={255}
        />
      </label>

      <label>
        File (.pdf, .txt, .md) · Up to {MAX_FILE_SIZE_MB} MB
        <input
          ref={fileRef}
          type="file"
          accept=".pdf,.txt,.md"
          required
        />
      </label>

      <small>
        Use material you can share with this subject’s learners. Hosted indexing sends
        text to Google, and the tutor may send relevant passages to its AI provider.
      </small>

      <label>
        Description (optional)
        <textarea
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Optional description…"
          rows={2}
          maxLength={2000}
        />
      </label>

      <label>
        Source (optional)
        <input
          type="text"
          value={source}
          onChange={(e) => setSource(e.target.value)}
          placeholder="e.g. textbook name, URL"
          maxLength={500}
        />
      </label>

      <button className="primary-button inline-button" type="submit" disabled={upload.isPending || subjectsLoading || !!subjectsError}>
        {upload.isPending ? "Uploading…" : "Upload"}
      </button>

      {error && <p className="form-error" role="alert">{error}</p>}
      {upload.isSuccess && <p className="success-message" role="status">Document uploaded successfully.</p>}
    </form>
  );
}
