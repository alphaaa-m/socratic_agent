"use client";

import { useState } from "react";

import { DocumentTable } from "@/components/admin/DocumentTable";
import { DocumentUploadForm } from "@/components/admin/DocumentUploadForm";
import { RetrievalTester } from "@/components/admin/RetrievalTester";
import { useCurrentUser } from "@/hooks/useUsers";

export default function DocumentsPage() {
  const [showTester, setShowTester] = useState(false);
  const { data: user, isLoading, error } = useCurrentUser();

  if (isLoading) return <section className="page-section"><p className="muted">Checking access…</p></section>;
  if (error || user?.role !== "admin") {
    return (
      <section className="page-section">
        <h1>Administrator access required</h1>
        <p className="muted">Your account cannot manage knowledge documents.</p>
      </section>
    );
  }

  return (
    <main className="page-section">
      <header className="page-hero admin-page-hero">
        <div>
          <p className="eyebrow">Administration</p>
          <h1>Knowledge Documents</h1>
        </div>
        <button className="secondary-button" type="button" onClick={() => setShowTester(true)} aria-haspopup="dialog">
          Retrieval Tester
        </button>
      </header>

      <DocumentUploadForm />

      {showTester && (
        <div className="dialog-backdrop">
          <section className="summary-dialog" role="dialog" aria-modal="true" aria-labelledby="retrieval-tester-title">
            <header className="dialog-header">
              <div>
                <p className="eyebrow">Administration</p>
                <h2 id="retrieval-tester-title">Retrieval Tester</h2>
              </div>
              <button className="icon-button" type="button" onClick={() => setShowTester(false)} aria-label="Close retrieval tester">
                ×
              </button>
            </header>
            <RetrievalTester />
          </section>
        </div>
      )}

      <div className="progress-block">
        <DocumentTable />
      </div>
    </main>
  );
}
