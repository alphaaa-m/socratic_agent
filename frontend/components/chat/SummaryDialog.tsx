"use client";

import type { SessionSummary } from "@/types/api";

const sections: Array<[keyof Pick<SessionSummary, "key_concepts" | "strengths" | "misconceptions_addressed" | "areas_to_review" | "next_steps">, string]> = [
  ["key_concepts", "Key concepts"],
  ["strengths", "Strengths"],
  ["misconceptions_addressed", "Corrected misconceptions"],
  ["areas_to_review", "Areas to review"],
  ["next_steps", "Next steps"],
];

export function SummaryDialog({ summary, open, onClose }: { summary: SessionSummary | null; open: boolean; onClose: () => void }) {
  if (!open || !summary) return null;
  return (
    <div className="dialog-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
      <section className="summary-dialog" role="dialog" aria-modal="true" aria-labelledby="summary-title">
        <header className="dialog-header">
          <div>
            <p className="eyebrow">{summary.outcome} session</p>
            <h2 id="summary-title">Session summary</h2>
          </div>
          <button className="icon-button" type="button" aria-label="Close summary" onClick={onClose}>×</button>
        </header>
        <section className="summary-section">
          <h3>Overview</h3>
          <p>{summary.overview}</p>
        </section>
        {sections.map(([key, title]) => (
          <section className="summary-section" key={key}>
            <h3>{title}</h3>
            {summary[key].length ? (
              <ul>{summary[key].map((item, index) => <li key={`${item}-${index}`}>{item}</li>)}</ul>
            ) : <p className="muted">Nothing to add for this section.</p>}
          </section>
        ))}
        {summary.generated_by === "fallback" && <p className="muted small-text">This summary uses the information saved during your session.</p>}
        <footer className="dialog-actions"><button className="primary-button card-action" type="button" onClick={onClose}>Done</button></footer>
      </section>
    </div>
  );
}
