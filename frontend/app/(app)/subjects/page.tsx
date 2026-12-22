"use client";

import { useRouter } from "next/navigation";

import { SubjectGrid } from "@/components/subjects/SubjectGrid";
import { TopicGrid } from "@/components/subjects/TopicGrid";
import { CreateSubjectForm } from "@/components/subjects/CreateSubjectForm";
import { useCreateSession } from "@/hooks/useSessions";
import { useSubjects } from "@/hooks/useSubjects";
import { useTopics } from "@/hooks/useTopics";
import { displaySubjectName } from "@/lib/subject-display";
import type { Subject } from "@/types/api";

export default function SubjectsPage() {
  const [query, setQuery] = useState("");
  const router = useRouter();
  const { data: subjects = [], isLoading, error } = useSubjects();
  const results = subjects.filter(s => (s.name + " " + (s.description ?? "")).toLowerCase().includes(query.trim().toLowerCase()));
  const startSession = useCreateSession();
  const [selectedSubject, setSelectedSubject] = useState<Subject | null>(null);
  const [selectedTopicId, setSelectedTopicId] = useState("");
  const topics = useTopics(selectedSubject?.id ?? "");

  function chooseSubject(subject: Subject) {
    setSelectedSubject(subject);
    setSelectedTopicId("");
  }

  function start() {
    if (!selectedSubject || topics.isLoading || topics.error || !topics.data) return;
    const hasAvailableTopics = topics.data.length > 0;
    if (hasAvailableTopics && !selectedTopicId) return;
    startSession.mutate(
      { subjectId: selectedSubject.id, topicId: hasAvailableTopics ? selectedTopicId : null },
      { onSuccess: (session) => router.push(`/sessions/${session.id}`) },
    );
  }

  return (
    <section className="page-section">
      <header className="page-hero">
        <p className="eyebrow">{selectedSubject ? "Choose how to learn" : "Choose a subject"}</p>
        <h1>{selectedSubject ? `What would you like to explore in ${displaySubjectName(selectedSubject.name)}?` : "What would you like to explore?"}</h1>
        <p className="muted">{selectedSubject ? "Choose a topic from indexed study materials, or continue with general subject knowledge when none are available." : "Choose a subject to begin a guided learning session."}</p>
      </header>
      <div className="catalog-tools">
        <label><Search size={18} aria-hidden /><input type="search" aria-label="Search subjects" placeholder="Search subjects" value={query} onChange={e=>setQuery(e.target.value)} /></label>
        <a href="#custom-subject"><Plus size={17} aria-hidden />Create subject</a>
      </div>
      {query && !results.length && !isLoading && <p role="status">No matching subjects. <button className="secondary-button" onClick={()=>setQuery("")}>Clear search</button></p>}
      {startSession.error && <p className="form-error" role="alert">{startSession.error.message}</p>}
      {isLoading ? <div className="subject-grid skeleton-grid" aria-label="Loading subjects"><div /><div /><div /></div> : null}
      {error ? <p className="form-error" role="alert">{error.message}</p> : null}
      {!isLoading && !error && <SubjectGrid subjects={subjects} onStart={start} isStarting={startSession.isPending} />}
      {!isLoading && !error && <CreateSubjectForm />}
    </section>
  );
}
