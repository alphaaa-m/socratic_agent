"use client";

import Link from "next/link";
import Image from "next/image";

import { SessionTable } from "@/components/history/SessionTable";
import { useSessions } from "@/hooks/useSessions";
import { useSubjects } from "@/hooks/useSubjects";
import { useCurrentUser } from "@/hooks/useUsers";
import { useProgressOverview } from "@/hooks/useProgress";
import { LevelBadge } from "@/components/progress/LevelBadge";
import { MasteryCard } from "@/components/progress/MasteryCard";

export default function DashboardPage() {
  const { data: user } = useCurrentUser();
  const sessions = useSessions({ limit: 5 });
  const subjects = useSubjects(false);
  const progress = useProgressOverview();
  return (
    <section className="page-section">
      <header className="dashboard-hero">
        <div className="dashboard-hero-copy">
          <p className="eyebrow">Dashboard</p>
          <h1>{user ? `Welcome back, ${user.name}.` : "Welcome back."}</h1>
          <p className="muted">Continue a recent session or choose a new topic.</p>
        </div>
        <div className="dashboard-hero-art" aria-hidden="true">
          <Image src="/visuals/subjects/dashboard-learning.svg" alt="" fill sizes="220px" unoptimized priority />
        </div>
        <Link className="primary-button inline-button" href="/subjects">Start new session</Link>
      </header>
      <div className="dashboard-grid">
        <section className="panel">
          <div className="dashboard-panel-heading">
            <p className="panel-kicker">Your learning</p>
            <h2>Recent sessions</h2>
          </div>
          {sessions.isLoading && <p className="muted">Loading sessions…</p>}
          {sessions.error && <p className="form-error" role="alert">{sessions.error.message}</p>}
          {sessions.data && <SessionTable sessions={sessions.data.items} subjects={subjects.data ?? []} />}
        </section>
        <aside className="panel dashboard-progress">
          <div className="dashboard-panel-heading">
            <p className="panel-kicker">Your progress</p>
            <h2>Level and mastery</h2>
          </div>
          {progress.isLoading && <p className="muted">Loading progress…</p>}
          {progress.error && <p className="form-error" role="alert">{progress.error.message}</p>}
          {progress.data && <>
            <LevelBadge level={progress.data.current_level} score={progress.data.level_score} />
            <p className="muted">{progress.data.total_sessions} sessions started</p>
            {progress.data.subjects.slice(0, 2).map((subject) => <MasteryCard key={subject.subject_id} subject={subject} />)}
            <Link className="text-link" href="/progress">View all progress</Link>
          </>}
        </aside>
      </div>
    </section>
  );
}
