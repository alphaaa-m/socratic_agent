"use client";

import type { Subject } from "@/types/api";
import { displaySubjectName } from "@/lib/subject-display";

type SubjectCardProps = {
  subject: Subject;
  onStart: (subject: Subject) => void;
  isStarting: boolean;
};

export function SubjectCard({ subject, onStart, isStarting }: SubjectCardProps) {
  return (
    <article className="subject-card">
      <div>
        <p className="eyebrow">{subject.is_default ? "Default" : "Custom"}</p>
        <h2>{displaySubjectName(subject.name)}</h2>
        <p className="muted">{subject.description || "Choose this subject to begin a guided learning session."}</p>
      </div>
      <button className="primary-button card-action" type="button" disabled={isStarting} onClick={() => onStart(subject)}>
        {isStarting ? "Starting session…" : "Start session"}
      </button>
    </article>
  );
}
