"use client";

import { useEffect, useRef, useState } from "react";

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
  const returnFocusRef = useRef<HTMLButtonElement | null>(null);
  const skipRestoreFocusRef = useRef(false);

  useEffect(() => {
    if (!confirming) return;

    const dialog = document.querySelector<HTMLElement>("[role='alertdialog'][aria-labelledby='end-session-title']");
    if (!dialog) return;
    const activeDialog = dialog;
    const returnFocusTarget = returnFocusRef.current;

    const getFocusable = () => Array.from(activeDialog.querySelectorAll<HTMLElement>(
      "button:not([disabled]), a[href], input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex='-1'])",
    ));
    const focusable = getFocusable();
    focusable[0]?.focus();

    function keepFocusInDialog(event: KeyboardEvent) {
      if (event.key !== "Tab") return;

      const currentFocusable = getFocusable();
      const first = currentFocusable[0];
      const last = currentFocusable[currentFocusable.length - 1];
      const active = document.activeElement;

      if (!first || !last || !activeDialog.contains(active)) {
        event.preventDefault();
        first?.focus();
      } else if (event.shiftKey && active === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && active === last) {
        event.preventDefault();
        first.focus();
      }
    }

    document.addEventListener("keydown", keepFocusInDialog);
    return () => {
      document.removeEventListener("keydown", keepFocusInDialog);
      if (!skipRestoreFocusRef.current) returnFocusTarget?.focus();
      skipRestoreFocusRef.current = false;
    };
  }, [confirming]);

  async function end() {
    try {
      const result = await endSession.mutateAsync();
      setSummary(result.summary);
      skipRestoreFocusRef.current = true;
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
        <button ref={returnFocusRef} className="secondary-button" type="button" onClick={() => setConfirming(true)} disabled={endSession.isPending}>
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
