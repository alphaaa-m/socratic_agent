import { api } from "@/services/http";
import type { ProgressOverview, SubjectProgress } from "@/types/api";

export function getProgressOverview() {
  return api<ProgressOverview>("progress");
}

export function getSubjectProgress(subjectId: string) {
  return api<SubjectProgress>(`progress/${subjectId}`);
}
