export type Level = "beginner" | "intermediate" | "advanced";
export type SessionStatus = "active" | "completed" | "abandoned";
export type MessageType = "question" | "response" | "guidance" | "hint" | "summary" | "system";

export interface Message {
  id: string;
  session_id: string;
  sender: "student" | "agent" | "system";
  message_type: MessageType;
  content: string;
  created_at: string;
}

export interface Assessment {
  id: string;
  session_id: string;
  message_id: string;
  correctness_score: number;
  reasoning_score: number;
  confidence_score: number;
  difficulty_level: number;
  misconception: string | null;
  feedback: string | null;
  resolves_goal: boolean;
  created_at: string;
}

export interface SessionState {
  status: SessionStatus;
  difficulty: number;
  hint_level: number;
  resolved: boolean;
  learner_level: Level;
  rag_status: "off" | "ok" | "empty" | "error";
}

export interface SendMessageResponse {
  student_message: Message;
  agent_message: Message;
  assessment: Assessment | null;
  session_state: SessionState;
}

export interface HintResponse {
  agent_message: Message;
  session_state: SessionState;
}

export interface Subject {
  id: string;
  name: string;
  description: string | null;
  is_active: boolean;
  owner_id: string | null;
  is_default: boolean;
  created_at: string;
}

export interface SubjectCreateRequest {
  name: string;
  description?: string | null;
}

export interface SubjectUpdateRequest {
  name?: string;
  description?: string | null;
  is_active?: boolean;
}

export interface LearningSession {
  id: string;
  subject_id: string;
  topic_id?: string | null;
  topic_name?: string | null;
  title: string;
  status: SessionStatus;
  started_at: string;
  ended_at: string | null;
}

export interface Topic {
  id: string;
  subject_id: string;
  name: string;
  description: string | null;
  created_at: string;
}

export interface SessionSummary {
  outcome: "resolved" | "partial" | "unresolved";
  overview: string;
  key_concepts: string[];
  strengths: string[];
  misconceptions_addressed: string[];
  areas_to_review: string[];
  next_steps: string[];
  generated_by: "llm" | "fallback";
}

export interface SessionDetail extends LearningSession {
  agent_state: Record<string, unknown>;
  summary: SessionSummary | null;
}

export interface SubjectProgress {
  subject_id: string;
  subject_name: string;
  mastery_score: number;
  topics_attempted: number;
  topics_mastered: number;
  last_activity_at: string | null;
  recent_scores: number[];
}

export interface ProgressOverview {
  current_level: Level;
  level_score: number;
  total_sessions: number;
  strengths: ProgressTag[];
  weaknesses: ProgressTag[];
  subjects: SubjectProgress[];
}

export interface ProgressTag {
  name: string;
  count: number;
  last_seen_at: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface User {
  id: string;
  name: string;
  email: string;
  role: "student" | "admin";
  is_active: boolean;
  created_at: string;
}

export interface LearnerProfile {
  user_id: string;
  current_level: Level;
  level_score: number;
  assessment_count: number;
  learning_preferences: Record<string, unknown>;
  strengths: unknown[];
  weaknesses: unknown[];
  total_sessions: number;
}

export interface AdminUserUpdateRequest {
  role?: User["role"];
  is_active?: boolean;
}
