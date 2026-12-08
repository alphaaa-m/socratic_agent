"use client";

import { useEffect, useMemo, useState } from "react";

import { LevelBadge } from "@/components/progress/LevelBadge";
import { MasteryCard } from "@/components/progress/MasteryCard";
import { TrendChart } from "@/components/progress/TrendChart";
import { WeaknessList } from "@/components/progress/WeaknessList";
import { useProgressOverview, useSubjectProgress } from "@/hooks/useProgress";
import { displaySubjectName } from "@/lib/subject-display";

export default function ProgressPage() {
  const overview = useProgressOverview();
  const [selectedSubject, setSelectedSubject] = useState("");
  const subjects = useMemo(() => overview.data?.subjects ?? [], [overview.data?.subjects]);
  useEffect(() => {
    if (!selectedSubject && subjects.length) setSelectedSubject(subjects[0].subject_id);
    if (selectedSubject && !subjects.some((subject) => subject.subject_id === selectedSubject)) setSelectedSubject(subjects[0]?.subject_id ?? "");
  }, [selectedSubject, subjects]);
  const trend = useSubjectProgress(selectedSubject);

  if (overview.isLoading) return <section className="page-section"><p className="muted">Loading progress…</p></section>;
  if (overview.error || !overview.data) return <section className="page-section"><h1>Progress unavailable</h1><p className="form-error" role="alert">{overview.error?.message ?? "Could not load progress."}</p></section>;

  return (
    <section className="page-section">
      <header className="page-hero">
        <p className="eyebrow">Your learning</p>
        <h1>Progress</h1>
        <p className="muted">Track your level, subject mastery, and the topics you are building on.</p>
      </header>
      <div className="progress-topline">
        <LevelBadge level={overview.data.current_level} score={overview.data.level_score} />
        <div className="panel progress-session-count"><span className="eyebrow">Sessions started</span><strong>{overview.data.total_sessions}</strong></div>
      </div>

      <section className="progress-block">
        <h2>Mastery by subject</h2>
        {subjects.length ? <div className="mastery-grid">{subjects.map((subject) => <MasteryCard key={subject.subject_id} subject={subject} />)}</div> : <p className="empty-state">Start a session to see your subject mastery here.</p>}
      </section>

      <section className="progress-block panel">
        <h2>Score trend</h2>
        {subjects.length ? (
          <>
            <div className="subject-tabs" role="tablist" aria-label="Progress by subject">
              {subjects.map((subject) => <button key={subject.subject_id} type="button" role="tab" aria-selected={selectedSubject === subject.subject_id} className={selectedSubject === subject.subject_id ? "active" : ""} onClick={() => setSelectedSubject(subject.subject_id)}>{displaySubjectName(subject.subject_name)}</button>)}
            </div>
            {trend.isLoading ? <p className="muted">Loading score trend…</p> : trend.error ? <p className="form-error" role="alert">{trend.error.message}</p> : <TrendChart scores={trend.data?.recent_scores ?? []} />}
          </>
        ) : <p className="muted">Score trends appear after completed sessions.</p>}
      </section>

      <div className="progress-lists">
        <WeaknessList title="Strengths" items={overview.data.strengths} emptyText="Your strengths will appear as you demonstrate concepts." />
        <WeaknessList title="Areas to review" items={overview.data.weaknesses} emptyText="No recurring misconceptions recorded yet." />
      </div>
    </section>
  );
}
