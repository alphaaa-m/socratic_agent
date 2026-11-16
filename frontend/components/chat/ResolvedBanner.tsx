export function ResolvedBanner({ onEnd, isEnding = false }: { onEnd?: () => void; isEnding?: boolean }) {
  return (
    <div className="resolved-banner" role="status">
      <span>You reached the answer</span>
      {onEnd && <button type="button" className="resolved-end-button" onClick={onEnd} disabled={isEnding}>{isEnding ? "Ending session…" : "End session and view summary"}</button>}
    </div>
  );
}
