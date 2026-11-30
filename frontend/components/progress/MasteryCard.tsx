import type { SubjectProgress } from "@/types/api";
import { displaySubjectName } from "@/lib/subject-display";

export function MasteryCard({ subject }: { subject: SubjectProgress }) {
  const percent = Math.max(0, Math.min(100, subject.mastery_score * 100));
  return (
    <article className="mastery-card">
      <div className="mastery-card-heading">
        <h3>{displaySubjectName(subject.subject_name)}</h3>
        <strong>{Math.round(percent)}%</strong>
      </div>
      <div className="mastery-track" role="progressbar" aria-label={`${displaySubjectName(subject.subject_name)} mastery`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(percent)}>
        <span style={{ width: `${percent}%` }} />
      </div>
      <p>{subject.topics_mastered} mastered of {subject.topics_attempted} sessions attempted</p>
    </article>
  );
}
