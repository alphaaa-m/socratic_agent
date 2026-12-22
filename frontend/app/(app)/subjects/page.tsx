"use client";

import { useState } from "react";
import { Search, Plus } from "lucide-react";
import { useRouter } from "next/navigation";

import { SubjectGrid } from "@/components/subjects/SubjectGrid";
import { CreateSubjectForm } from "@/components/subjects/CreateSubjectForm";
import { useCreateSession } from "@/hooks/useSessions";
import { useSubjects } from "@/hooks/useSubjects";
import type { Subject } from "@/types/api";

export default function SubjectsPage() {
  const [query, setQuery] = useState("");
  const router = useRouter();
  const { data: subjects = [], isLoading, error } = useSubjects();
  const results = subjects.filter(s => (s.name + " " + (s.description ?? "")).toLowerCase().includes(query.trim().toLowerCase()));
  const startSession = useCreateSession();

  function start(subject: Subject) {
    startSession.mutate(subject.id, { onSuccess: (session) => router.push(`/sessions/${session.id}`) });
  }

  return (
    <section className="page-section">
      <header className="page-hero">
        <p className="eyebrow">Choose a subject</p>
        <h1>What would you like to explore?</h1>
        <p className="muted">Start a session and your Socratic tutor will guide the conversation.</p>
      </header>
      <div className="catalog-tools">
        <label><Search size={18} aria-hidden /><input type="search" aria-label="Search subjects" placeholder="Search subjects" value={query} onChange={e=>setQuery(e.target.value)} /></label>
        <a href="#custom-subject"><Plus size={17} aria-hidden />Create subject</a>
      </div>
      {query && !results.length && !isLoading && <p role="status">No matching subjects. <button className="secondary-button" onClick={()=>setQuery("")}>Clear search</button></p>}
      {startSession.error && <p className="form-error" role="alert">{startSession.error.message}</p>}
      {isLoading ? <div className="subject-grid skeleton-grid" aria-label="Loading subjects"><div /><div /><div /></div> : null}
      {error ? <p className="form-error" role="alert">{error.message}</p> : null}
      {!isLoading && !error && (!query || results.length > 0) && <SubjectGrid subjects={results} onStart={start} isStarting={startSession.isPending} />}
      {!isLoading && !error && <div id="custom-subject"><CreateSubjectForm /></div>}
    </section>
  );
}
