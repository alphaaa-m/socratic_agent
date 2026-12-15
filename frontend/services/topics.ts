import { api } from "@/services/http";
import type { Topic } from "@/types/api";

export function listTopics(subjectId: string) {
  return api<Topic[]>(`subjects/${subjectId}/topics`);
}
