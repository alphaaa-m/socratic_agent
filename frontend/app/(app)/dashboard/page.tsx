"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, ArrowUpRight, Plus, MessagesSquare, ChartNoAxesCombined, BookOpen } from "lucide-react";

import { useCreateSession, useSessions } from "@/hooks/useSessions";
import { useSubjects } from "@/hooks/useSubjects";
import { useCurrentUser } from "@/hooks/useUsers";
import { useProgressOverview } from "@/hooks/useProgress";
import { LevelBadge } from "@/components/progress/LevelBadge";
import { MasteryCard } from "@/components/progress/MasteryCard";
import { SubjectMark } from "@/components/subjects/SubjectMark";
import { displaySubjectName } from "@/lib/subject-display";

export default function DashboardPage() {
  const router = useRouter();
  const { data: user } = useCurrentUser();
  const sessions = useSessions({ limit: 5 });
  const subjects = useSubjects(false);
  const progress = useProgressOverview();
  const start = useCreateSession();
  const recent = sessions.data?.items ?? [];
  const active = recent.find(s => s.status === "active");
  const options = (subjects.data ?? []).filter(s => s.is_active);
  const summary = progress.data;
  return (
    <section className="page-section overview">
      <header className="dashboard-hero">
        <div className="dashboard-hero-copy">
          <p className="eyebrow">Learning dashboard</p>
          <h1>{user?.name ? <>Welcome back, <em>{user.name}.</em></> : "Welcome back."}</h1>
          <p className="muted">{active ? "Pick up where you left off or explore a new subject." : "What are you curious about today?"}</p>
          <div className="hero-buttons">
            {active && <Link className="primary-button inline-button" href={`/sessions/${active.id}`}>Resume session <ArrowRight size={17} aria-hidden /></Link>}
            <Link className={active ? "new-link" : "primary-button inline-button"} href="/subjects"><Plus size={17} aria-hidden />Start new session</Link>
          </div>
        </div>
      </header>
      {options.length > 0 && <section className="quick">
        <div className="section-line"><h2>Quick start</h2><Link href="/subjects">All subjects <ArrowRight size={16} /></Link></div>
        <div className="quick-grid">
          {options.slice(0, 4).map(s => <button type="button" key={s.id} disabled={start.isPending}
            aria-label={`Start session in ${s.name}`}
            onClick={() => start.mutate({ subjectId: s.id }, {onSuccess: session => router.push(`/sessions/${session.id}`)})}>
            <SubjectMark name={s.name} /><span>{start.isPending && start.variables?.subjectId === s.id ? "Starting…" : displaySubjectName(s.name)}</span><ArrowUpRight size={17} aria-hidden />
          </button>)}
        </div>
      </section>}
      {(start.error || subjects.error) && <p role="alert" className="form-error">{(start.error || subjects.error)?.message}</p>}
      <div className="dashboard-grid">
        <section className="panel recent">
          <div className="section-line"><h2><MessagesSquare />Recent sessions</h2><Link href="/sessions">View all <ArrowRight size={16} /></Link></div>
          {sessions.isLoading && <p role="status">Loading sessions…</p>}
          {sessions.error && <p className="form-error" role="alert">{sessions.error.message}</p>}
          {sessions.data && !recent.length && <div className="first-session">
            <BookOpen size={34} /><h3>Start with a question</h3>
            <p>Choose a subject above. Your conversations will appear here.</p>
            <Link className="text-link" href="/subjects">Explore subjects</Link>
          </div>}
          {recent.map(s => {
            const name = subjects.data?.find(item => item.id === s.subject_id)?.name;
            return <Link key={s.id} className="recent-row" href={`/sessions/${s.id}`}>
              <SubjectMark name={name ?? ""} />
              <span className="recent-info"><strong>{s.title || "New session"}</strong>
                <small>{name ? displaySubjectName(name) : "Session"} · {new Date(s.started_at).toLocaleDateString(undefined, {month:"short", day:"numeric", year:"numeric"})}</small>
              </span>
              <span className={`status-badge ${s.status}`}>{s.status}</span><ArrowUpRight size={17} />
            </Link>;
          })}
        </section>
        <aside className="panel dashboard-progress">
          <div className="section-line"><h2><ChartNoAxesCombined />Your progress</h2></div>
          {progress.isLoading && <p role="status">Loading progress…</p>}
          {progress.error && <p className="form-error" role="alert">{progress.error.message}</p>}
          {summary && <>
            <LevelBadge level={summary.current_level} score={summary.level_score} />
            <div className="session-total">Sessions started <strong>{summary.total_sessions}</strong></div>
            {summary.subjects.slice(0, 2).map(subject => <MasteryCard key={subject.subject_id} subject={subject} />)}
            <Link className="text-link" href="/progress">View all progress <ArrowRight size={16} /></Link>
          </>}
        </aside>
      </div>
    </section>
  );
}
