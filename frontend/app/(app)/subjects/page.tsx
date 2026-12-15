"use client";

import { useState } from "react";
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
  const router = useRouter();
  const { data: subjects = [], isLoading, error } = useSubjects();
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
      {startSession.error && <p className="form-error" role="alert">{startSession.error.message}</p>}
      {!selectedSubject && isLoading ? <div className="subject-grid skeleton-grid" aria-label="Loading subjects"><div /><div /><div /></div> : null}
      {!selectedSubject && error ? <p className="form-error" role="alert">{error.message}</p> : null}
      {!selectedSubject && !isLoading && !error && <SubjectGrid subjects={subjects} onStart={chooseSubject} isStarting={false} />}
      {!selectedSubject && !isLoading && !error && <CreateSubjectForm />}
      {selectedSubject && <button type="button" className="secondary-button" onClick={() => { setSelectedSubject(null); setSelectedTopicId(""); }}>Change subject</button>}
      {selectedSubject && topics.isLoading ? <div className="topic-grid skeleton-grid" aria-label="Loading topics"><div /><div /><div /></div> : null}
      {selectedSubject && topics.error ? (
        <div>
          <p className="form-error" role="alert">{topics.error.message}</p>
          <button className="secondary-button" type="button" onClick={() => void topics.refetch()}>
            Retry loading topics
          </button>
        </div>
      ) : null}
      {selectedSubject && !topics.isLoading && !topics.error && topics.data?.length === 0 ? (
        <>
          <p className="empty-state">
            No specific study materials have been uploaded for this subject yet. You can still start your learning session using general subject knowledge. Your session will not be restricted to a predefined syllabus.
          </p>
          <button className="primary-button topic-start" type="button" disabled={startSession.isPending} onClick={start}>
            {startSession.isPending ? "Starting session…" : "Continue to Session"}
          </button>
        </>
      ) : null}
      {selectedSubject && !topics.isLoading && !topics.error && topics.data && topics.data.length > 0 ? (
        <>
          <TopicGrid topics={topics.data} selectedTopicId={selectedTopicId} onSelect={setSelectedTopicId} />
          <button className="primary-button topic-start" type="button" disabled={!selectedTopicId || startSession.isPending} onClick={start}>
            {startSession.isPending ? "Starting session…" : "Start session"}
          </button>
        </>
      ) : null}
    </section>
  );
}
