"use client";

import type { Topic } from "@/types/api";
import { BookOpen, Check } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";

type TopicGridProps = {
  topics: Topic[];
  selectedTopicId: string;
  onSelect: (topicId: string) => void;
};

export function TopicGrid({ topics, selectedTopicId, onSelect }: TopicGridProps) {
  const reduceMotion = useReducedMotion();

  return (
    <div className="topic-grid" aria-label="Available topics">
      {topics.map((topic, index) => {
        const selected = topic.id === selectedTopicId;
        return (
          <motion.button
            key={topic.id}
            className={`topic-card${selected ? " selected" : ""}`}
            type="button"
            aria-pressed={selected}
            onClick={() => onSelect(topic.id)}
            initial={reduceMotion ? false : { opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            whileHover={reduceMotion ? undefined : { y: -3 }}
            whileTap={reduceMotion ? undefined : { scale: 0.99 }}
            transition={{ duration: reduceMotion ? 0 : 0.22, delay: reduceMotion ? 0 : Math.min(index * 0.035, 0.14), ease: "easeOut" }}
          >
            <span className="topic-card-meta">
              <span className="topic-card-icon" aria-hidden="true"><BookOpen size={19} strokeWidth={1.8} /></span>
              <span className="topic-card-kind">Learning topic</span>
              <span className="topic-card-indicator" aria-hidden="true">{selected ? <Check size={14} strokeWidth={2.8} /> : null}</span>
            </span>
            <strong className="topic-card-title">{topic.name}</strong>
            {topic.description ? <span className="topic-card-description">{topic.description}</span> : null}
          </motion.button>
        );
      })}
    </div>
  );
}
