"use client";

import type { Topic } from "@/types/api";

type TopicGridProps = {
  topics: Topic[];
  selectedTopicId: string;
  onSelect: (topicId: string) => void;
};

export function TopicGrid({ topics, selectedTopicId, onSelect }: TopicGridProps) {
  return (
    <div className="topic-grid" aria-label="Available topics">
      {topics.map((topic) => {
        const selected = topic.id === selectedTopicId;
        return (
          <button
            key={topic.id}
            className={`topic-card${selected ? " selected" : ""}`}
            type="button"
            aria-pressed={selected}
            onClick={() => onSelect(topic.id)}
          >
            <span className="eyebrow">Topic</span>
            <strong>{topic.name}</strong>
            {topic.description ? <span className="muted">{topic.description}</span> : null}
          </button>
        );
      })}
    </div>
  );
}
