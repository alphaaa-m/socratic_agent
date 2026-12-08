"use client";

import type { Subject } from "@/types/api";
import Image from "next/image";
import { displaySubjectName } from "@/lib/subject-display";
import { getSubjectArtwork } from "@/lib/subject-art";

type SubjectCardProps = {
  subject: Subject;
  onStart: (subject: Subject) => void;
  isStarting: boolean;
};

export function SubjectCard({ subject, onStart, isStarting }: SubjectCardProps) {
  return (
    <article className="subject-card">
      <div className="subject-card-art" aria-hidden="true">
        <Image
          src={getSubjectArtwork(subject.name)}
          alt=""
          fill
          sizes="(max-width: 760px) 100vw, (max-width: 1100px) 50vw, 340px"
          unoptimized
        />
      </div>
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
