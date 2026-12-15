"use client";

import { useQuery } from "@tanstack/react-query";

import { listTopics } from "@/services/topics";

export function useTopics(subjectId: string) {
  return useQuery({
    queryKey: ["topics", subjectId],
    queryFn: () => listTopics(subjectId),
    enabled: Boolean(subjectId),
  });
}
