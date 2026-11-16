"use client";

import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

export function TrendChart({ scores }: { scores: number[] }) {
  if (!scores.length) return <p className="empty-state">Complete a session to start your score trend.</p>;
  const data = scores.map((score, index) => ({ session: `Session ${index + 1}`, score: Math.round(score * 1000) / 10 }));
  return (
    <div className="trend-chart" role="img" aria-label={`Score trend over ${scores.length} completed sessions`}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 12, right: 18, left: 0, bottom: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#dce5e4" />
          <XAxis dataKey="session" tick={{ fill: "#60747b", fontSize: 12 }} />
          <YAxis domain={[0, 100]} unit="%" tick={{ fill: "#60747b", fontSize: 12 }} />
          <Tooltip formatter={(value) => [`${value}%`, "Score"]} />
          <Line type="monotone" dataKey="score" stroke="#176b5b" strokeWidth={3} dot={{ r: 4 }} activeDot={{ r: 6 }} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
