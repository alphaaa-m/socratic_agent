"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Plus, Search } from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";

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
  const reduceMotion = useReducedMotion();
  const topicStateMotion = {
    initial: reduceMotion ? false : { opacity: 0, y: 8 },
    animate: { opacity: 1, y: 0 },
    exit: reduceMotion ? { opacity: 0 } : { opacity: 0, y: -4 },
    transition: { duration: reduceMotion ? 0 : 0.18, ease: "easeOut" as const },
  };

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
      {!selectedSubject && <>
        <div className="catalog-tools">
          <label><Search size={18} aria-hidden /><input type="search" aria-label="Search subjects" placeholder="Search subjects" value={query} onChange={e=>setQuery(e.target.value)} /></label>
          <a href="#custom-subject"><Plus size={17} aria-hidden />Create subject</a>
        </div>
        {query && !results.length && !isLoading && <p role="status">No matching subjects. <button className="secondary-button" onClick={()=>setQuery("")}>Clear search</button></p>}
        {isLoading ? <div className="subject-grid skeleton-grid" aria-label="Loading subjects"><div /><div /><div /></div> : null}
        {error ? <p className="form-error" role="alert">{error.message}</p> : null}
        {!isLoading && !error && (!query || results.length > 0) && <SubjectGrid subjects={results} onStart={chooseSubject} isStarting={false} />}
        {!isLoading && !error && <CreateSubjectForm />}
      </>}
      {selectedSubject && <button type="button" className="secondary-button" onClick={() => { setSelectedSubject(null); setSelectedTopicId(""); }}>Change subject</button>}
      {selectedSubject && <AnimatePresence mode="wait" initial={false}>
        {topics.isLoading ? <motion.div key="topic-loading" {...topicStateMotion}>
          <div className="topic-grid skeleton-grid" aria-label="Loading topics"><div /><div /><div /></div>
        </motion.div> : null}
        {topics.error ? <motion.div key="topic-error" {...topicStateMotion}>
          <p className="form-error" role="alert">{topics.error.message}</p>
          <button className="secondary-button" type="button" onClick={() => void topics.refetch()}>
            Retry loading topics
          </button>
        </motion.div> : null}
        {!topics.isLoading && !topics.error && topics.data?.length === 0 ? <motion.div key="general-learning" {...topicStateMotion}>
          <p className="empty-state">
            No specific study materials have been uploaded for this subject yet. You can still start your learning session using general subject knowledge. Your session will not be restricted to a predefined syllabus.
          </p>
          <button className="primary-button topic-start" type="button" disabled={startSession.isPending} onClick={start}>
            {startSession.isPending ? "Starting session…" : "Continue to Session"}
          </button>
        </motion.div> : null}
        {!topics.isLoading && !topics.error && topics.data && topics.data.length > 0 ? <motion.div key="topic-selection" {...topicStateMotion}>
          <TopicGrid topics={topics.data} selectedTopicId={selectedTopicId} onSelect={setSelectedTopicId} />
          <button className="primary-button topic-start" type="button" disabled={!selectedTopicId || startSession.isPending} onClick={start}>
            {startSession.isPending ? "Starting session…" : "Start session"}
          </button>
        </motion.div> : null}
      </AnimatePresence>}
    </section>
  );
}
