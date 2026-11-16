import type { Level } from "@/types/api";

export function LevelBadge({ level, score }: { level: Level; score: number }) {
  return (
    <div className="level-badge" aria-label={`Current level: ${level}`}>
      <span className="eyebrow">Current level</span>
      <strong>{level}</strong>
      <span>{Math.round(score * 100)}% level score</span>
    </div>
  );
}
