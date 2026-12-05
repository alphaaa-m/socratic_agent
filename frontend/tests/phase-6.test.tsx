import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { EndSessionButton } from "@/components/chat/EndSessionButton";
import { SummaryDialog } from "@/components/chat/SummaryDialog";
import ProgressPage from "@/app/(app)/progress/page";
import SettingsPage from "@/app/(app)/settings/page";
import type { ProgressOverview, SessionDetail, SessionSummary, User } from "@/types/api";

const mocks = vi.hoisted(() => ({
  replace: vi.fn(),
  refresh: vi.fn(),
  overview: vi.fn(),
  subjectProgress: vi.fn(),
  currentUser: vi.fn(),
  updateMyName: vi.fn(),
  changeMyPassword: vi.fn(),
  deleteMyAccount: vi.fn(),
}));

vi.mock("next/navigation", () => ({ useRouter: () => ({ replace: mocks.replace, refresh: mocks.refresh }) }));
vi.mock("@/hooks/useProgress", () => ({
  useProgressOverview: () => mocks.overview(),
  useSubjectProgress: (subjectId: string) => mocks.subjectProgress(subjectId),
}));
vi.mock("@/hooks/useUsers", () => ({ useCurrentUser: () => mocks.currentUser() }));
vi.mock("@/services/users", () => ({
  updateMyName: mocks.updateMyName,
  changeMyPassword: mocks.changeMyPassword,
  deleteMyAccount: mocks.deleteMyAccount,
}));

const summary: SessionSummary = {
  outcome: "partial",
  overview: "You explored the question. You practiced fractions. Keep working on the next steps.",
  key_concepts: ["fractions"],
  strengths: ["You explained your reasoning."],
  misconceptions_addressed: ["equal denominators"],
  areas_to_review: ["common denominators"],
  next_steps: ["Try another problem."],
  generated_by: "llm",
};

const subject = {
  subject_id: "math-1",
  subject_name: "Mathematics",
  mastery_score: 0.7,
  topics_attempted: 4,
  topics_mastered: 2,
  last_activity_at: null,
  recent_scores: [],
};

const overview: ProgressOverview = {
  current_level: "intermediate",
  level_score: 0.64,
  total_sessions: 4,
  strengths: [{ name: "fractions", count: 2, last_seen_at: "2026-01-01" }],
  weaknesses: [],
  subjects: [subject],
};

const user: User = {
  id: "user-1", name: "Amina Khan", email: "amina@example.com", role: "student", is_active: true, created_at: "2026-01-01",
};

function makeClient() {
  return new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
}

function wrap(client: QueryClient) {
  return function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
  };
}

describe("Phase 6 session summary and progress UI", () => {
  afterEach(() => cleanup());
  beforeEach(() => {
    vi.restoreAllMocks();
    mocks.replace.mockReset();
    mocks.refresh.mockReset();
    mocks.overview.mockReturnValue({ data: overview, isLoading: false, error: null });
    mocks.subjectProgress.mockReturnValue({ data: { ...subject, recent_scores: [0.55, 0.72] }, isLoading: false, error: null });
    mocks.currentUser.mockReturnValue({ data: user, isLoading: false, error: null });
    mocks.updateMyName.mockResolvedValue({ ...user, name: "Amina" });
    mocks.changeMyPassword.mockResolvedValue(undefined);
    mocks.deleteMyAccount.mockResolvedValue(undefined);
  });

  it("shows every required summary section", () => {
    render(<SummaryDialog summary={summary} open onClose={() => undefined} />);
    const dialog = screen.getByRole("dialog", { name: "Session summary" });
    for (const heading of ["Overview", "Key concepts", "Strengths", "Corrected misconceptions", "Areas to review", "Next steps"]) {
      expect(within(dialog).getByRole("heading", { name: heading })).toBeInTheDocument();
    }
    expect(within(dialog).getByText("common denominators")).toBeInTheDocument();
  });

  it("asks for confirmation before ending and opens the saved summary", async () => {
    const detail: SessionDetail = {
      id: "session-1", subject_id: "math-1", title: "Fractions", status: "abandoned",
      started_at: "2026-01-01", ended_at: "2026-01-02", agent_state: {}, summary,
    };
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(detail), { status: 200, headers: { "Content-Type": "application/json" } })));
    render(<EndSessionButton sessionId="session-1" status="active" resolved={false} savedSummary={null} />, { wrapper: wrap(makeClient()) });

    fireEvent.click(screen.getByRole("button", { name: "End session" }));
    expect(screen.getByRole("alertdialog", { name: "End this session?" })).toBeInTheDocument();
    fireEvent.click(within(screen.getByRole("alertdialog")).getByRole("button", { name: "End session" }));
    expect(await screen.findByRole("dialog", { name: "Session summary" })).toBeInTheDocument();
    expect(fetch).toHaveBeenCalledWith("/api/proxy/sessions/session-1/end", expect.objectContaining({ method: "POST" }));
  });

  it("keeps keyboard focus inside the end-session confirmation and restores it on cancel", () => {
    render(<EndSessionButton sessionId="session-1" status="active" resolved={false} savedSummary={null} />, { wrapper: wrap(makeClient()) });

    const trigger = screen.getByRole("button", { name: "End session" });
    fireEvent.click(trigger);
    const dialog = screen.getByRole("alertdialog", { name: "End this session?" });
    const keepLearning = within(dialog).getByRole("button", { name: "Keep learning" });
    const confirmEnd = within(dialog).getByRole("button", { name: "End session" });

    expect(document.activeElement).toBe(keepLearning);
    fireEvent.keyDown(keepLearning, { key: "Tab", shiftKey: true });
    expect(document.activeElement).toBe(confirmEnd);
    fireEvent.keyDown(confirmEnd, { key: "Tab" });
    expect(document.activeElement).toBe(keepLearning);

    fireEvent.click(keepLearning);
    expect(document.activeElement).toBe(trigger);
  });

  it("shows mastery, subject tabs, strengths, and a trend on the progress page", async () => {
    render(<ProgressPage />);
    expect(screen.getByRole("heading", { name: "Progress" })).toBeInTheDocument();
    expect(screen.getByText("intermediate")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Mathematics mastery" })).toHaveAttribute("aria-valuenow", "70");
    expect(screen.getByRole("tab", { name: "Mathematics" })).toHaveAttribute("aria-selected", "true");
    await waitFor(() => expect(mocks.subjectProgress).toHaveBeenCalledWith("math-1"));
    expect(screen.getByLabelText("Score trend over 2 completed sessions")).toBeInTheDocument();
    expect(screen.getByText("fractions")).toBeInTheDocument();
  });
});

describe("Phase 6 account settings", () => {
  afterEach(() => cleanup());
  beforeEach(() => {
    mocks.currentUser.mockReturnValue({ data: user, isLoading: false, error: null });
    mocks.updateMyName.mockResolvedValue({ ...user, name: "Amina" });
    mocks.changeMyPassword.mockResolvedValue(undefined);
    mocks.deleteMyAccount.mockResolvedValue(undefined);
  });

  it("saves a name and password change", async () => {
    render(<SettingsPage />, { wrapper: wrap(makeClient()) });
    fireEvent.change(screen.getByLabelText("New name"), { target: { value: "Amina" } });
    fireEvent.click(screen.getByRole("button", { name: "Save name" }));
    await waitFor(() => expect(mocks.updateMyName).toHaveBeenCalledWith("Amina"));
    fireEvent.change(screen.getByLabelText("Current password"), { target: { value: "OldPassword1" } });
    fireEvent.change(screen.getByLabelText("New password"), { target: { value: "NewPassword2" } });
    fireEvent.click(screen.getByRole("button", { name: "Change password" }));
    await waitFor(() => expect(mocks.changeMyPassword).toHaveBeenCalledWith("OldPassword1", "NewPassword2"));
  });

  it("requires typing DELETE before removing the account and redirecting", async () => {
    render(<SettingsPage />, { wrapper: wrap(makeClient()) });
    fireEvent.click(screen.getByRole("button", { name: "Delete account" }));
    const dialog = screen.getByRole("alertdialog", { name: "Delete your account?" });
    const confirm = within(dialog).getByRole("button", { name: "Permanently delete account" });
    expect(confirm).toBeDisabled();
    fireEvent.change(within(dialog).getByLabelText("Type DELETE to confirm"), { target: { value: "DELETE" } });
    expect(confirm).toBeEnabled();
    fireEvent.click(confirm);
    await waitFor(() => expect(mocks.deleteMyAccount).toHaveBeenCalledOnce());
    expect(mocks.replace).toHaveBeenCalledWith("/login");
    expect(mocks.refresh).toHaveBeenCalledOnce();
  });
});
