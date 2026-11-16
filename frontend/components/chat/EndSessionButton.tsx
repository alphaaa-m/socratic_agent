"use client";

import { useState } from "react";

import { useEndSession } from "@/hooks/useSessions";
import type { SessionSummary } from "@/types/api";
import { ResolvedBanner } from "@/components/chat/ResolvedBanner";
import { SummaryDialog } from "@/components/chat/SummaryDialog";

export function EndSessionButton({ sessionId, status, resolved, savedSummary }: {
  sessionId: string;
  status: "active" | "completed" | "abandoned";
  resolved: boolean;
  savedSummary: SessionSummary | null;
}) {
  const endSession = useEndSession(sessionId);
  const [confirming, setConfirming] = useState(false);
  const [showSummary, setShowSummary] = useState(false);
  const [summary, setSummary] = useState<SessionSummary | null>(savedSummary);

  async function end() {
    try {
      const result = await endSession.mutateAsync();
      setSummary(result.summary);
      setConfirming(false);
      setShowSummary(true);
    } catch {
      // The query error is shown below and the active session remains available.
    }
  }

  if (status !== "active") {
    return (
      <>
        <button className="secondary-button" type="button" onClick={() => { setSummary(savedSummary); setShowSummary(true); }}>View summary</button>
        <SummaryDialog summary={summary} open={showSummary} onClose={() => setShowSummary(false)} />
      </>
    );
  }

  return (
    <>
      {resolved ? (
        <ResolvedBanner onEnd={end} isEnding={endSession.isPending} />
      ) : (
        <button className="secondary-button" type="button" onClick={() => setConfirming(true)} disabled={endSession.isPending}>
          End session
        </button>
      )}
      {endSession.error && <p className="form-error" role="alert">{endSession.error.message}</p>}
      {confirming && (
        <div className="dialog-backdrop">
          <section className="confirm-dialog" role="alertdialog" aria-modal="true" aria-labelledby="end-session-title" aria-describedby="end-session-description">
            <h2 id="end-session-title">End this session?</h2>
            <p id="end-session-description">Your conversation will become read-only and a summary will be saved.</p>
            <div className="dialog-actions">
              <button className="secondary-button" type="button" onClick={() => setConfirming(false)} disabled={endSession.isPending}>Keep learning</button>
              <button className="primary-button card-action" type="button" onClick={end} disabled={endSession.isPending}>{endSession.isPending ? "Ending…" : "End session"}</button>
            </div>
          </section>
        </div>
      )}
      <SummaryDialog summary={summary} open={showSummary} onClose={() => setShowSummary(false)} />
    </>
  );
}
