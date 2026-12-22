import { render, screen } from "@testing-library/react";
import { axe } from "jest-axe";
import { describe, expect, it, vi } from "vitest";

import LoginPage from "@/app/(auth)/login/page";
import ProgressPage from "@/app/(app)/progress/page";
import ChatPage from "@/app/(app)/sessions/[sessionId]/page";
import SubjectsPage from "@/app/(app)/subjects/page";

const mocks = vi.hoisted(() => ({
  subjectResult: vi.fn(),
  sessionResult: vi.fn(),
  learnerProfile: vi.fn(),
  messages: vi.fn(),
  assessments: vi.fn(),
  sendMessage: vi.fn(),
  hint: vi.fn(),
  endSession: vi.fn(),
  progressOverview: vi.fn(),
  subjectProgress: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }),
  usePathname: () => "/",
}));

vi.mock("@/hooks/useSubjects", () => ({
  useSubjects: () => mocks.subjectResult(),
  useCreateSubject: () => ({ isPending: false, mutate: vi.fn() }),
}));

vi.mock("@/hooks/useTopics", () => ({
  useTopics: () => ({ data: [], isLoading: false, error: null }),
}));

vi.mock("@/hooks/useSessions", () => ({
  useSessions: () => mocks.sessionResult(),
  useSession: () => mocks.sessionResult(),
  useCreateSession: () => ({ isPending: false, mutate: vi.fn((_subjectId: string) => undefined) }),
  useEndSession: () => mocks.endSession(),
}));

vi.mock("@/hooks/useUsers", () => ({
  useCurrentUser: () => ({ data: { role: "student" } }),
  useLearnerProfile: () => mocks.learnerProfile(),
}));

vi.mock("@/hooks/useMessages", () => ({
  useMessages: () => mocks.messages(),
  useAssessments: () => mocks.assessments(),
  useSendMessage: () => mocks.sendMessage(),
  useHint: () => mocks.hint(),
}));

vi.mock("@/hooks/useProgress", () => ({
  useProgressOverview: () => mocks.progressOverview(),
  useSubjectProgress: () => mocks.subjectProgress(),
}));

const subject = {
  id: "math",
  name: "Basic Mathematics",
  description: "Fractions and algebra",
  is_active: true,
  owner_id: null,
  is_default: true,
  created_at: "2026-01-01",
};

function idleMutation() {
  return { mutate: vi.fn(), isPending: false, error: null };
}

function ready() {
  mocks.subjectResult.mockReturnValue({ data: [subject], isLoading: false, error: null });
  mocks.sessionResult.mockReturnValue({
    data: {
      id: "session-1",
      subject_id: "math",
      title: "Fractions",
      status: "active",
      started_at: "2026-01-01",
      ended_at: null,
      agent_state: { difficulty: 2, hint_level: 0, resolved: false },
      summary: null,
    },
    isLoading: false,
    error: null,
  });
  mocks.learnerProfile.mockReturnValue({ data: { current_level: "beginner" }, isLoading: false, error: null });
  mocks.messages.mockReturnValue({
    data: {
      items: [
        {
          id: "agent-1",
          session_id: "session-1",
          sender: "agent",
          message_type: "guidance",
          content: "What do you already know about fractions?",
          created_at: "2026-01-01T00:00:00Z",
        },
      ],
      total: 1,
      limit: 50,
      offset: 0,
    },
    isLoading: false,
    error: null,
  });
  mocks.assessments.mockReturnValue({ data: [], isLoading: false, error: null });
  mocks.sendMessage.mockReturnValue(idleMutation());
  mocks.hint.mockReturnValue(idleMutation());
  mocks.endSession.mockReturnValue({ ...idleMutation(), mutateAsync: vi.fn() });
  mocks.progressOverview.mockReturnValue({
    data: {
      current_level: "beginner",
      level_score: 0.35,
      total_sessions: 3,
      strengths: [{ name: "equivalent fractions", count: 2, last_seen_at: "2026-01-01" }],
      weaknesses: [],
      subjects: [
        {
          subject_id: "math",
          subject_name: "Basic Mathematics",
          mastery_score: 0.5,
          topics_attempted: 2,
          topics_mastered: 1,
          last_activity_at: "2026-01-01",
          recent_scores: [],
        },
      ],
    },
    isLoading: false,
    error: null,
  });
  mocks.subjectProgress.mockReturnValue({
    data: { recent_scores: [] },
    isLoading: false,
    error: null,
  });
}

describe("accessibility checks (jest-axe)", () => {
  it("login page has no detectable violations", async () => {
    const { container } = render(<LoginPage />);

    expect((await axe(container)).violations).toEqual([]);
  });

  it("subjects page has no detectable violations", async () => {
    ready();
    const { container } = render(<SubjectsPage />);

    expect((await axe(container)).violations).toEqual([]);
  });

  it("chat page has no detectable violations", async () => {
    ready();
    const params = Object.assign(Promise.resolve({ sessionId: "session-1" }), {
      status: "fulfilled" as const,
      value: { sessionId: "session-1" },
    });
    const { container } = render(<ChatPage params={params} />);
    expect(screen.getByRole("textbox", { name: "Your response" })).toBeInTheDocument();
    expect(screen.getByText("General Learning")).toBeInTheDocument();

    expect((await axe(container)).violations).toEqual([]);
  });

  it("shows the selected topic in the active session", () => {
    ready();
    const result = mocks.sessionResult();
    mocks.sessionResult.mockReturnValue({
      ...result,
      data: { ...result.data, topic_id: "topic-1", topic_name: "Cell division" },
    });
    const params = Object.assign(Promise.resolve({ sessionId: "session-1" }), {
      status: "fulfilled" as const,
      value: { sessionId: "session-1" },
    });

    render(<ChatPage params={params} />);
    expect(screen.getByText("Topic-Based Learning · Cell division")).toBeInTheDocument();
  });

  it("progress page has no detectable violations", async () => {
    ready();
    const { container } = render(<ProgressPage />);

    expect((await axe(container)).violations).toEqual([]);
  });
});
