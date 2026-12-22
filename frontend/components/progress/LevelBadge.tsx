import type { Level } from "@/types/api";

export function LevelBadge({ level, score }: { level: Level; score: number }) {
  return (
    <div className="level-badge" aria-label={`Current level: ${level}`}>
      <svg className="level-dial" viewBox="0 0 84 84" aria-hidden="true">
        <circle cx="42" cy="42" r="35" fill="none" stroke="#dce8d9" strokeWidth="7"/>
        <circle cx="42" cy="42" r="35" fill="none" stroke="#308268" strokeWidth="7" strokeLinecap="round" pathLength="100" strokeDasharray={`${Math.min(100,Math.max(0,score*100))} 100`} transform="rotate(-90 42 42)"/>
        <text x="42" y="47" textAnchor="middle" fill="#173c34" fontSize="16" fontWeight="700">{Math.round(score*100)}%</text>
      </svg>
      <span className="eyebrow">Current level</span>
      <strong>{level}</strong>
      <span>{Math.round(score * 100)}% level score</span>
    </div>
  );
}
