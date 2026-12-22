import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SessionFilters } from "@/components/history/SessionFilters";
import { Sidebar } from "@/components/layout/Sidebar";
import DashboardPage from "@/app/(app)/dashboard/page";
import SessionsPage from "@/app/(app)/sessions/page";
import SubjectsPage from "@/app/(app)/subjects/page";

const mocks = vi.hoisted(() => ({
  push: vi.fn(),
  startSession: vi.fn(),
  createSubject: vi.fn(),
  currentUser: vi.fn(),
  subjectResult: vi.fn(),
  topicResult: vi.fn(),
  sessionsResult: vi.fn(),
  progressResult: vi.fn(),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ push: mocks.push }),
  usePathname: () => "/subjects",
}));

vi.mock("@/hooks/useSubjects", () => ({
  useSubjects: () => mocks.subjectResult(),
  useCreateSubject: () => ({ isPending: false, mutate: mocks.createSubject }),
}));

vi.mock("@/hooks/useTopics", () => ({ useTopics: () => mocks.topicResult() }));

vi.mock("@/hooks/useSessions", () => ({
  useCreateSession: () => ({ isPending: false, error: null, mutate: mocks.startSession }),
  useSessions: mocks.sessionsResult,
}));

vi.mock("@/hooks/useUsers", () => ({ useCurrentUser: () => mocks.currentUser() }));
vi.mock("@/hooks/useProgress", () => ({ useProgressOverview: () => mocks.progressResult(), useSubjectProgress: () => ({ data: null, isLoading: false, error: null }) }));

describe("Phase 2 student interface", () => {
  beforeEach(() => {
    mocks.push.mockReset();
    mocks.startSession.mockReset();
    mocks.createSubject.mockReset();
    mocks.createSubject.mockImplementation((body: { name: string }, options: { onSuccess: () => void }) => options.onSuccess());
    mocks.startSession.mockImplementation((_input: { subjectId: string; topicId: string | null }, options: { onSuccess: (session: { id: string }) => void }) =>
      options.onSuccess({ id: "session-123" })
    );
    mocks.currentUser.mockReturnValue({ data: { role: "student" } });
    mocks.subjectResult.mockReturnValue({
      data: [{ id: "math", name: "Mathematics", description: "Learn algebra", is_active: true, owner_id: null, is_default: true, created_at: "2026-01-01" }],
      isLoading: false,
      error: null,
    });
    mocks.topicResult.mockReturnValue({
      data: [{ id: "cell-structure", subject_id: "math", name: "Cell structure", description: "Parts and functions of a cell", created_at: "2026-01-01" }],
      isLoading: false,
      error: null,
    });
    mocks.sessionsResult.mockReturnValue({
      data: { items: [], total: 0, limit: 10, offset: 0 },
      isLoading: false,
      error: null,
    });
    mocks.progressResult.mockReturnValue({
      data: { current_level: "beginner", level_score: 0.3, total_sessions: 0, strengths: [], weaknesses: [], subjects: [] },
      isLoading: false,
      error: null,
    });
  });

  it("selects a subject and topic before opening the created session", () => {
    mocks.topicResult.mockReturnValue({
      data: [
        { id: "cell-structure", subject_id: "math", name: "Cell structure", description: "Parts and functions of a cell", created_at: "2026-01-01" },
        { id: "cell-division", subject_id: "math", name: "Cell division", description: "How cells grow and reproduce", created_at: "2026-01-01" },
      ],
      isLoading: false,
      error: null,
    });
    render(<SubjectsPage />);
    expect(screen.getByRole("heading", { name: "Mathematics" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Choose subject" }));
    expect(screen.getByRole("heading", { name: "What would you like to explore in Mathematics?" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start session" })).toBeDisabled();
    const cellStructure = screen.getByRole("button", { name: /Cell structure/ });
    const cellDivision = screen.getByRole("button", { name: /Cell division/ });
    expect(cellStructure).toHaveAttribute("aria-pressed", "false");
    expect(cellDivision).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(cellStructure);
    expect(cellStructure).toHaveAttribute("aria-pressed", "true");
    expect(cellStructure).toHaveClass("selected");
    expect(cellDivision).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByRole("button", { name: "Start session" })).toBeEnabled();
    fireEvent.click(screen.getByRole("button", { name: "Start session" }));
    expect(mocks.startSession).toHaveBeenCalledWith({ subjectId: "math", topicId: "cell-structure" }, expect.any(Object));
    expect(mocks.push).toHaveBeenCalledWith("/sessions/session-123");
    fireEvent.click(screen.getByRole("button", { name: "Change subject" }));
    fireEvent.change(screen.getByLabelText("Subject name"), { target: { value: "Astronomy" } });
    fireEvent.click(screen.getByRole("button", { name: "Add subject" }));
    expect(mocks.createSubject).toHaveBeenCalledWith({ name: "Astronomy", description: null }, expect.any(Object));
  });

  it("handles topic loading, empty, and error states", async () => {
    const { rerender } = render(<SubjectsPage />);
    fireEvent.click(screen.getByRole("button", { name: "Choose subject" }));
    mocks.topicResult.mockReturnValueOnce({ data: [], isLoading: true, error: null });
    rerender(<SubjectsPage />);
    expect(await screen.findByLabelText("Loading topics")).toBeInTheDocument();

    mocks.topicResult.mockReturnValueOnce({ data: [], isLoading: false, error: null });
    rerender(<SubjectsPage />);
    expect(await screen.findByText("No specific study materials have been uploaded for this subject yet. You can still start your learning session using general subject knowledge. Your session will not be restricted to a predefined syllabus.")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Continue to Session" })).toBeEnabled();

    mocks.topicResult.mockReturnValueOnce({ data: [], isLoading: false, error: new Error("Topics failed"), refetch: vi.fn() });
    rerender(<SubjectsPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Topics failed");
  });

  it("starts a general session when the subject has no usable topics", () => {
    mocks.topicResult.mockReturnValue({ data: [], isLoading: false, error: null, refetch: vi.fn() });
    render(<SubjectsPage />);
    fireEvent.click(screen.getByRole("button", { name: "Choose subject" }));

    expect(screen.getByText("No specific study materials have been uploaded for this subject yet. You can still start your learning session using general subject knowledge. Your session will not be restricted to a predefined syllabus.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Continue to Session" }));

    expect(mocks.startSession).toHaveBeenCalledWith(
      { subjectId: "math", topicId: null },
      expect.any(Object),
    );
    expect(mocks.push).toHaveBeenCalledWith("/sessions/session-123");
  });

  it("capitalizes Physics in the subject list and session filter dropdown", () => {
    mocks.subjectResult.mockReturnValue({
      data: [{ id: "physics-id", name: "physics", description: null, is_active: true, owner_id: null, is_default: true, created_at: "2026-01-01" }],
      isLoading: false,
      error: null,
    });
    const { unmount } = render(<SubjectsPage />);
    expect(screen.getByRole("heading", { name: "Physics" })).toBeInTheDocument();
    unmount();

    const { unmount: unmountFilters } = render(
      <SessionFilters
        subjects={[{ id: "physics-id", name: "physics", description: null, is_active: true, owner_id: null, is_default: true, created_at: "2026-01-01" }]}
        subjectId=""
        status=""
        onSubjectChange={vi.fn()}
        onStatusChange={vi.fn()}
      />
    );
    expect(screen.getByRole("option", { name: "Physics" })).toBeInTheDocument();
    unmountFilters();
  });

  it("shows subject loading, empty, and error states", () => {
    mocks.subjectResult.mockReturnValueOnce({ data: [], isLoading: true, error: null });
    const { rerender } = render(<SubjectsPage />);
    expect(screen.getByLabelText("Loading subjects")).toBeInTheDocument();

    mocks.subjectResult.mockReturnValueOnce({ data: [], isLoading: false, error: null });
    rerender(<SubjectsPage />);
    expect(screen.getByText("There are no active subjects yet. Please check back later.")).toBeInTheDocument();

    mocks.subjectResult.mockReturnValueOnce({ data: [], isLoading: false, error: new Error("Subjects failed") });
    rerender(<SubjectsPage />);
    expect(screen.getByRole("alert")).toHaveTextContent("Subjects failed");
  });

  it("reports subject and status filter changes", () => {
    const onSubjectChange = vi.fn();
    const onStatusChange = vi.fn();
    render(
      <SessionFilters
        subjects={[{ id: "math", name: "Mathematics", description: null, is_active: true, owner_id: null, is_default: true, created_at: "2026-01-01" }]}
        subjectId=""
        status=""
        onSubjectChange={onSubjectChange}
        onStatusChange={onStatusChange}
      />
    );
    fireEvent.change(screen.getByLabelText("Subject"), { target: { value: "math" } });
    fireEvent.change(screen.getByLabelText("Status"), { target: { value: "completed" } });
    expect(onSubjectChange).toHaveBeenCalledWith("math");
    expect(onStatusChange).toHaveBeenCalledWith("completed");
  });

  it("only shows administrator links to administrators", () => {
    const { rerender } = render(<Sidebar />);
    expect(screen.queryByRole("link", { name: "Users" })).not.toBeInTheDocument();
    mocks.currentUser.mockReturnValue({ data: { role: "admin" } });
    rerender(<Sidebar />);
    expect(screen.getByRole("link", { name: "Users" })).toHaveAttribute("href", "/admin/users");
  });

  it("updates the session-page offset when pagination advances", () => {
    mocks.sessionsResult.mockReturnValue({
      data: {
        items: [{ id: "one", subject_id: "math", title: "First session", status: "active", started_at: "2026-01-01T00:00:00Z", ended_at: null }],
        total: 11,
        limit: 10,
        offset: 0,
      },
      isLoading: false,
      error: null,
    });
    render(<SessionsPage />);
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(mocks.sessionsResult).toHaveBeenLastCalledWith(expect.objectContaining({ limit: 10, offset: 10 }));
  });

  it("shows recent sessions on the dashboard", () => {
    mocks.currentUser.mockReturnValue({ data: { role: "student", name: "Amina" } });
    mocks.sessionsResult.mockReturnValue({
      data: {
        items: [{ id: "one", subject_id: "math", title: "Recent algebra", status: "active", started_at: "2026-01-01T00:00:00Z", ended_at: null }],
        total: 1,
        limit: 5,
        offset: 0,
      },
      isLoading: false,
      error: null,
    });
    render(<DashboardPage />);
    expect(screen.getByRole("heading", { name: "Welcome back, Amina." })).toBeInTheDocument();
    expect(screen.getByText("Recent algebra")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Resume session" })).toHaveAttribute("href", "/sessions/one");
    fireEvent.click(screen.getByRole("button", { name: "Start session in Mathematics" }));
    expect(mocks.push).toHaveBeenCalledWith("/sessions/session-123");
  });

  it("filters the catalog and restores it on clear", () => {
    render(<SubjectsPage />);
    fireEvent.change(screen.getByLabelText("Search subjects"), { target: { value: "biology" } });
    expect(screen.queryByRole("heading", { name: "Mathematics" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Clear search" }));
    expect(screen.getByRole("heading", { name: "Mathematics" })).toBeInTheDocument();
  });
});
