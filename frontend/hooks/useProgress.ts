"use client";

import { useQuery } from "@tanstack/react-query";

import { getProgressOverview, getSubjectProgress } from "@/services/progress";

export function useProgressOverview() {
  return useQuery({ queryKey: ["progress", "overview"], queryFn: getProgressOverview });
}

export function useSubjectProgress(subjectId: string) {
  return useQuery({
    queryKey: ["progress", subjectId],
    queryFn: () => getSubjectProgress(subjectId),
    enabled: Boolean(subjectId),
  });
}
